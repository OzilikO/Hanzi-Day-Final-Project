"""The photos for comparing the object recognition models.

They come from the validation part of COCO 2017, which none of the models was
trained on. Every photo has one main object: the largest one, covering at least
a tenth of the photo, like a learner's photo of a thing. Each of the 80 words
gets up to 5 photos, so rare objects count as much as common ones.

benchmark_photos.json is the fixed list, so everybody measures the same photos.
It was made once from COCO's labels (CC BY 4.0, https://cocodataset.org) with

    python -m recognition.benchmark <instances_val2017.json>
"""

import json
import random
import sys
import time
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

LIST_FILE = Path(__file__).with_name("benchmark_photos.json")
PHOTOS_DIR = Path(__file__).resolve().parent.parent / "models" / "coco-photos"
PHOTO_URL = "http://images.cocodataset.org/val2017/{}"
PER_WORD = 5
MIN_AREA = 0.10  # part of the photo that the main object covers


@dataclass(frozen=True)
class Photo:
    file: str
    main: str  # the label of the main object
    labels: frozenset[str]  # everything that is labelled in the photo

    @property
    def path(self) -> Path:
        return PHOTOS_DIR / self.file


def load_photos() -> list[Photo]:
    entries = json.loads(LIST_FILE.read_text(encoding="utf-8"))
    return [Photo(e["file"], e["main"], frozenset(e["labels"])) for e in entries]


def download(photos: list[Photo]) -> None:
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)

    def fetch(photo: Photo) -> None:
        partial = photo.path.with_suffix(".part")
        for attempt in range(1, 5):
            try:
                urllib.request.urlretrieve(PHOTO_URL.format(photo.file), partial)
                break
            except OSError:  # the network was away for a moment
                if attempt == 4:
                    raise
                time.sleep(5 * attempt)
        partial.replace(photo.path)

    missing = [p for p in photos if not p.path.exists()]
    if missing:
        print(f"Downloading {len(missing)} photos (about 160 kB each)...")
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(fetch, missing))


def choose(coco: dict, seed: int = 471) -> list[dict]:
    names = {c["id"]: c["name"] for c in coco["categories"]}
    objects = defaultdict(list)
    for annotation in coco["annotations"]:
        objects[annotation["image_id"]].append(annotation)

    by_main = defaultdict(list)
    for image in coco["images"]:
        found = objects[image["id"]]
        # "iscrowd" marks a group (a crowd of people) instead of one object.
        single = [o for o in found if not o["iscrowd"]]
        if not single:
            continue
        largest = max(single, key=lambda o: o["area"])
        if largest["area"] < MIN_AREA * image["width"] * image["height"]:
            continue
        main = names[largest["category_id"]]
        by_main[main].append(
            {
                "file": image["file_name"],
                "main": main,
                "labels": sorted({names[o["category_id"]] for o in found}),
            }
        )

    chosen = []
    for main in sorted(by_main):
        photos = sorted(by_main[main], key=lambda p: p["file"])
        chosen += random.Random(f"{seed}-{main}").sample(
            photos, min(PER_WORD, len(photos))
        )
    return chosen


if __name__ == "__main__":
    photos = choose(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    lines = ",\n".join(json.dumps(p) for p in photos)
    LIST_FILE.write_text(f"[\n{lines}\n]\n", encoding="utf-8")
    print(f"{len(photos)} photos of {len({p['main'] for p in photos})} objects")
