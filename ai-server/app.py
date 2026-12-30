"""The AI server of HanziDay: a Flask API on the local computer.

The Flutter app on the phone calls it over the home Wi-Fi, at the computer's
local IP address (http://192.168.x.x:5000):

    GET  /                -> service name and the available models
    GET  /api/models      -> the object recognition models that are loaded
    POST /api/recognize   -> photo (multipart field "image") -> Chinese words
                             optional: ?model=efficientdet_lite2
    POST /api/pronunciation -> recording (multipart field "audio") + the word
                             (form field "word") -> score and tone feedback
                             optional: save=1, said="3 4", note="..." keeps
                             the attempt in recordings/ for testing
    GET  /api/word?word=老师 -> pinyin and the tones to say (after tone sandhi)
    GET  /api/speak?word=苹果 -> a native voice saying the word (WAV)
                             optional: tones=21 -> said with those tones
    GET  /demo            -> a web page to try the pronunciation check
    GET  /session         -> guided recording session (50 cards) for a test set
    GET  /api/session?speaker=Teacher -> the cards and which are recorded

Run it with:  python app.py   (or .\\run.ps1)
"""

import logging
import os
import time
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from lessons.lesson import LessonBook
from pronunciation.attempts import (
    discard_takes,
    load_attempts,
    parse_said,
    save_attempt,
)
from pronunciation.audio import BadAudio, load_audio, to_wav
from pronunciation.azure import AzureAssessor, AzureError
from pronunciation.grader import NoSpeech, grade
from pronunciation.session import Task, load_tasks, sapi_phonemes
from pronunciation.syllables import syllables_for
from recognition.base import Recognizer
from recognition.images import BadImage, load_image
from recognition.models import DEFAULT_MODEL, MODELS
from recognition.vocabulary import Vocabulary

MAX_UPLOAD_MB = 15
MAX_GUESSES = 3  # the best guess plus two "other guesses", like the app design
MAX_WORD_LENGTH = 8  # characters; the app practises words and short phrases
MAX_SENTENCE_LENGTH = 24  # for listening to an example sentence
FROM_ENV = object()  # create_app default: read the Azure key from .env
DEMO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo")
# The project version, written by semantic-release (see release.config.js).
VERSION_FILE = Path(DEMO_DIR).parent.parent / "VERSION"
RECORDINGS_DIR = Path(
    os.environ.get("RECORDINGS_DIR", Path(DEMO_DIR).parent / "recordings")
)

logging.basicConfig(
    level=logging.INFO, format="[%(asctime)s] %(levelname)s %(name)s: %(message)s"
)
logger = logging.getLogger("hanziday-ai")


def clean_speaker(text: str | None) -> str:
    """The speaker's name as typed on the session page, tidied and short."""
    return " ".join((text or "").split())[:40]


def project_version() -> str:
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:  # e.g. only ai-server/ was copied somewhere
        return "unknown"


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
    recordings_dir: Path = RECORDINGS_DIR,
    tasks: list[Task] | None = None,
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
    tasks = tasks if tasks is not None else load_tasks()
    tasks_by_id = {task.id: task for task in tasks}
    lessons = LessonBook.load()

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
                "version": project_version(),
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
        guesses = [
            {**guess, "category": lessons.category(guess["han"])}
            for guess in vocabulary.guesses(detections, MAX_GUESSES)
        ]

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

    def practice_word(text: str | None, limit: int = MAX_WORD_LENGTH):
        """The syllables of a word to practise, or an error response."""
        text = (text or "").strip()
        if not text:
            return None, error("Send the Chinese word in the field 'word'.", 400)
        if len(text) > limit:
            return None, error(f"Send at most {limit} characters at a time.", 400)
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
        save = request.form.get("save", "") in ("1", "true", "on")
        try:
            said = parse_said(request.form.get("said"), len(syllables))
        except ValueError as exception:
            return error(str(exception), 400)
        speaker = clean_speaker(request.form.get("speaker"))
        task = None
        if request.form.get("task"):  # a card of the recording session
            task = tasks_by_id.get(request.form["task"])
            if task is None:
                return error(f"Unknown session card '{request.form['task']}'.", 400)
            if task.word != word:
                return error("The word does not match the session card.", 400)
            said, save = task.said, True  # the card says what was said
            speaker = speaker or "unknown"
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
        if save:
            extra = {"speaker": speaker} if speaker else {}
            if task:
                discard_takes(recordings_dir, speaker, task.id)  # only the last take
                extra |= {
                    "task": task.id,
                    "section": task.section,
                    "speed": task.speed,
                    "boundary": task.boundary,
                }
            result["saved"] = save_attempt(
                recordings_dir,
                word,
                to_wav(samples),
                assessment,
                result,
                said or [s.surface_tone for s in syllables],
                request.form.get("note", ""),
                extra,
            )
            logger.info("saved attempt %s", result["saved"])
        return jsonify(result)

    @app.get("/api/word")
    def word_info():
        syllables, problem = practice_word(request.args.get("word"))
        if problem:
            return problem
        return jsonify(
            {
                "word": "".join(s.han for s in syllables),
                "syllables": [
                    {
                        "han": s.han,
                        "pinyin": s.pinyin,
                        "tone": s.tone,
                        "surface_tone": s.surface_tone,
                    }
                    for s in syllables
                ],
            }
        )

    @app.get("/api/lesson")
    def lesson():
        """Everything the app needs to teach a photographed word."""
        syllables, problem = practice_word(request.args.get("word"))
        if problem:
            return problem
        return jsonify(lessons.lesson("".join(s.han for s in syllables)))

    @app.get("/api/speak")
    def speak():
        syllables, problem = practice_word(
            request.args.get("word"), MAX_SENTENCE_LENGTH
        )
        if problem:
            return problem
        word = "".join(s.han for s in syllables)
        try:  # optional tones, e.g. tones=34 to hear a deliberate mistake
            tones = parse_said(request.args.get("tones"), len(syllables))
        except ValueError as exception:
            return error(str(exception), 400)
        if assessor is None:
            return no_azure()
        key = f"{word}:{''.join(map(str, tones))}" if tones else word
        if key not in spoken:
            try:
                if tones:
                    spoken[key] = assessor.speak(word, sapi_phonemes(word, tones))
                else:
                    spoken[key] = assessor.speak(word)
            except AzureError as exception:
                return error(str(exception), 502)
        return Response(spoken[key], mimetype="audio/wav")

    @app.get("/demo")
    def demo():
        return send_from_directory(DEMO_DIR, "pronunciation.html")

    @app.get("/demo/<name>")
    def demo_file(name):
        if name not in ("recorder.js",):  # only the shared script, nothing else
            return error("Not found.", 404)
        return send_from_directory(DEMO_DIR, name, mimetype="text/javascript")

    @app.get("/session")
    def session_page():
        return send_from_directory(DEMO_DIR, "session.html")

    @app.get("/api/session")
    def session_cards():
        speaker = clean_speaker(request.args.get("speaker"))
        recorded = {}  # card id -> folder of the speaker's latest take
        cards_by_speaker = {}  # every speaker -> the cards they recorded
        for attempt in load_attempts(recordings_dir):
            card, name = attempt.meta.get("task"), attempt.meta.get("speaker")
            if not card or card not in tasks_by_id or not name:
                continue
            cards_by_speaker.setdefault(name, set()).add(card)
            if name == speaker:
                recorded[card] = attempt.folder.name
        return jsonify(
            {
                "speaker": speaker,
                "tasks": [task.to_json() for task in tasks],
                "recorded": recorded,
                "speakers": [
                    {"name": name, "recorded": len(cards)}
                    for name, cards in sorted(cards_by_speaker.items())
                ],
            }
        )

    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    # 0.0.0.0 = reachable from the phone on the same network, not only localhost.
    create_app().run(host="0.0.0.0", port=port, threaded=True)
