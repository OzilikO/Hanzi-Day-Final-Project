"""Download the ready-made models into the models/ folder.

python download_models.py                     -> the MediaPipe models (48 MB)
python download_models.py speech              -> the speech models (6.5 GB)
python download_models.py handwriting         -> reads handwriting (85 MB)
python download_models.py detr_resnet50 ...   -> only these
python download_models.py all                 -> everything
"""

import sys
import urllib.request
from pathlib import Path

from pronunciation.speech_models import SPEECH_MODELS
from recognition.models import MEDIAPIPE, MODELS
from writing.reader import ReaderInfo

SPEECH = {model.name: model for model in SPEECH_MODELS}
ALL = MODELS | SPEECH | {ReaderInfo.name: ReaderInfo()}


def download(url: str, path: Path) -> None:
    if path.exists():
        print(f"{path.name}: already downloaded")
        return
    print(f"{path.name}: downloading from {url}")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    urllib.request.urlretrieve(url, partial)
    partial.replace(path)  # only a complete file gets the real name
    print(f"{path.name}: {path.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    names = sys.argv[1:] or [n for n, i in MODELS.items() if i.framework == MEDIAPIPE]
    if names == ["all"]:
        names = list(ALL)
    elif names == ["speech"]:
        names = list(SPEECH)
    unknown = [n for n in names if n not in ALL]
    if unknown:
        sys.exit(f"Unknown model(s): {', '.join(unknown)}. Choose from {list(ALL)}")
    for name in names:
        for url, path in ALL[name].files.items():
            download(url, path)
