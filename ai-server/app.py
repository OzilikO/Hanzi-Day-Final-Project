"""The AI server of HanziDay: a Flask API on the local computer.

The Flutter app on the phone calls it over the home Wi-Fi, at the computer's
local IP address (http://192.168.x.x:5000):

    GET  /                -> service name and the available models
    GET  /api/models      -> the object recognition models that are loaded
    POST /api/recognize   -> photo (multipart field "image") -> Chinese words
                             optional: ?model=efficientdet_lite2

Run it with:  python app.py   (or .\\run.ps1)
"""

import logging
import os
import time

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from recognition.base import Recognizer
from recognition.images import BadImage, load_image
from recognition.models import DEFAULT_MODEL, MODELS
from recognition.vocabulary import Vocabulary

MAX_UPLOAD_MB = 15
MAX_GUESSES = 3  # the best guess plus two "other guesses", like the app design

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
) -> Flask:
    recognizers = recognizers if recognizers is not None else load_recognizers()
    vocabulary = vocabulary or Vocabulary.load()
    default_model = default_model or os.environ.get("DEFAULT_MODEL", DEFAULT_MODEL)
    if default_model not in recognizers:
        default_model = next(iter(recognizers))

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

    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    # 0.0.0.0 = reachable from the phone on the same network, not only localhost.
    create_app().run(host="0.0.0.0", port=port, threaded=True)
