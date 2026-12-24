"""Download the MediaPipe object detection models into the models/ folder.

python download_models.py            -> all models
python download_models.py efficientdet_lite0
"""

import sys
import urllib.request

from recognition.models import MODELS, MODELS_DIR


def download(name: str) -> None:
    info = MODELS[name]
    if info.path.exists():
        print(f"{info.file}: already downloaded")
        return
    print(f"{info.file}: downloading from {info.url}")
    partial = info.path.with_suffix(".part")
    urllib.request.urlretrieve(info.url, partial)
    partial.replace(info.path)  # only a complete file gets the real name
    print(f"{info.file}: {info.path.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    MODELS_DIR.mkdir(exist_ok=True)
    names = sys.argv[1:] or list(MODELS)
    unknown = [n for n in names if n not in MODELS]
    if unknown:
        sys.exit(f"Unknown model(s): {', '.join(unknown)}. Choose from {list(MODELS)}")
    for name in names:
        download(name)
