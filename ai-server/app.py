"""The AI server of HanziDay: a Flask API on the local computer.

The Flutter app on the phone calls it over the home Wi-Fi, at the computer's
local IP address (http://192.168.x.x:5000):

    GET  /                -> service name and the available models
    GET  /api/models      -> the object recognition models that are loaded
    POST /api/recognize   -> photo (multipart field "image") -> Chinese words
                             optional: ?model=efficientdet_lite2
    POST /api/pronunciation -> recording (multipart field "audio") + the word
                             (form field "word") -> score and tone feedback
    GET  /api/speak?word=苹果 -> a native voice saying the word (WAV)
    GET  /demo            -> a web page to try the pronunciation check

Run it with:  python app.py   (or .\\run.ps1)
"""

import logging
import os
import time

from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from pronunciation.audio import BadAudio, load_audio, to_wav
from pronunciation.azure import AzureAssessor, AzureError
from pronunciation.grader import NoSpeech, grade
from pronunciation.syllables import syllables_for
from recognition.base import Recognizer
from recognition.images import BadImage, load_image
from recognition.models import DEFAULT_MODEL, MODELS
from recognition.vocabulary import Vocabulary

MAX_UPLOAD_MB = 15
MAX_GUESSES = 3  # the best guess plus two "other guesses", like the app design
MAX_WORD_LENGTH = 8  # characters; the app practises words and short phrases
FROM_ENV = object()  # create_app default: read the Azure key from .env
DEMO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo")

logging.basicConfig(
    level=logging.INFO, format="[%(asctime)s] %(levelname)s %(name)s: %(message)s"
)
logger = logging.getLogger("hanziday-ai")


def load_recognizers() -> dict[str, Recognizer]:
    """Load every MediaPipe model that has been downloaded."""
    from recognition.mediapipe_detector import MediaPipeDetector

    recognizers = {}
    for info in MODELS.values():
        if info.path.exists():
            recognizers[info.name] = MediaPipeDetector(
                info.name, info.description, info.path
            )
            logger.info("Loaded %s", info.name)
    if not recognizers:
        raise SystemExit("No models found. Run: python download_models.py")
    return recognizers


def create_app(
    recognizers: dict[str, Recognizer] | None = None,
    vocabulary: Vocabulary | None = None,
    default_model: str | None = None,
    assessor: AzureAssessor | None | object = FROM_ENV,
) -> Flask:
    recognizers = recognizers if recognizers is not None else load_recognizers()
    vocabulary = vocabulary or Vocabulary.load()
    default_model = default_model or os.environ.get("DEFAULT_MODEL", DEFAULT_MODEL)
    if default_model not in recognizers:
        default_model = next(iter(recognizers))
    if assessor is FROM_ENV:
        assessor = AzureAssessor.from_env()
    if assessor is None:
        logger.warning("No SPEECH_KEY in .env: the pronunciation check is off")
    spoken: dict[str, bytes] = {}  # /api/speak answers, kept to save Azure calls

    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024
    app.json.ensure_ascii = False  # send Chinese characters as they are

    def error(message: str, status: int):
        return jsonify({"error": message}), status

    @app.errorhandler(HTTPException)
    def json_error(exception):
        return error(exception.description, exception.code)

    @app.get("/")
    def service_info():
        return jsonify(
            {
                "service": "hanziday-ai",
                "default_model": default_model,
                "models": list(recognizers),
                "words": len(vocabulary.words),
                "pronunciation": assessor is not None,
            }
        )

    @app.get("/api/models")
    def list_models():
        return jsonify(
            [
                {**r.info(), "default": name == default_model}
                for name, r in recognizers.items()
            ]
        )

    @app.post("/api/recognize")
    def recognize():
        name = request.args.get("model", default_model)
        recognizer = recognizers.get(name)
        if recognizer is None:
            return error(f"Unknown model '{name}'. See /api/models.", 404)

        upload = request.files.get("image")
        if upload is None:
            return error("Send the photo in the multipart field 'image'.", 400)
        try:
            image = load_image(upload.read())
        except BadImage as exception:
            return error(str(exception), 400)

        start = time.perf_counter()
        detections = recognizer.detect(image)
        milliseconds = (time.perf_counter() - start) * 1000
        guesses = vocabulary.guesses(detections, MAX_GUESSES)

        logger.info(
            "recognize from %s with %s: %s (%.0f ms)",
            request.remote_addr,
            name,
            ", ".join(f"{g['label']} {g['score']:.2f}" for g in guesses) or "nothing",
            milliseconds,
        )
        return jsonify(
            {
                "model": name,
                "milliseconds": round(milliseconds, 1),
                "image": {"width": image.width, "height": image.height},
                "guesses": guesses,
            }
        )

    def practice_word(text: str | None):
        """The syllables of a word to practise, or an error response."""
        text = (text or "").strip()
        if not text:
            return None, error("Send the Chinese word in the field 'word'.", 400)
        if len(text) > MAX_WORD_LENGTH:
            return None, error(
                f"Send at most {MAX_WORD_LENGTH} characters at a time.", 400
            )
        try:
            return syllables_for(text), None
        except ValueError as exception:
            return None, error(str(exception), 400)

    def no_azure():
        return error(
            "The pronunciation check is off: add SPEECH_KEY to ai-server/.env.", 503
        )

    @app.post("/api/pronunciation")
    def pronunciation():
        syllables, problem = practice_word(request.form.get("word"))
        if problem:
            return problem
        word = "".join(s.han for s in syllables)
        if assessor is None:
            return no_azure()
        upload = request.files.get("audio")
        if upload is None:
            return error("Send the recording in the multipart field 'audio'.", 400)
        try:
            samples = load_audio(upload.read())
        except BadAudio as exception:
            return error(str(exception), 400)

        start = time.perf_counter()
        try:
            assessment = assessor.assess(to_wav(samples), word)
        except AzureError as exception:
            logger.error("Azure failed: %s", exception)
            return error(str(exception), 502)
        azure_ms = (time.perf_counter() - start) * 1000

        start = time.perf_counter()
        try:
            result = grade(word, samples, assessment)
        except NoSpeech as exception:
            return error(str(exception), 422)
        analysis_ms = (time.perf_counter() - start) * 1000

        logger.info(
            "pronunciation of %s from %s: %d (%s) azure %.0f ms, tones %.0f ms",
            word,
            request.remote_addr,
            result["overall_score"],
            ", ".join(f"{s['pinyin']} {s['score']}" for s in result["syllables"]),
            azure_ms,
            analysis_ms,
        )
        result["milliseconds"] = {
            "azure": round(azure_ms, 1),
            "tones": round(analysis_ms, 1),
        }
        return jsonify(result)

    @app.get("/api/speak")
    def speak():
        syllables, problem = practice_word(request.args.get("word"))
        if problem:
            return problem
        word = "".join(s.han for s in syllables)
        if assessor is None:
            return no_azure()
        if word not in spoken:
            try:
                spoken[word] = assessor.speak(word)
            except AzureError as exception:
                return error(str(exception), 502)
        return Response(spoken[word], mimetype="audio/wav")

    @app.get("/demo")
    def demo():
        return send_from_directory(DEMO_DIR, "pronunciation.html")

    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    # 0.0.0.0 = reachable from the phone on the same network, not only localhost.
    create_app().run(host="0.0.0.0", port=port, threaded=True)
