"""Makes lessons/characters.json: the characters of our words from the open
Make Me a Hanzi data (https://github.com/skishore/makemeahanzi).

Needed only after adding a word. Download dictionary.txt and graphics.txt first:
    python -m lessons.build_characters <folder with the two files>
"""

import json
import sys
from pathlib import Path

from lessons.lesson import CHARACTERS_FILE, load_examples


def read(path: Path, wanted: set[str]) -> dict[str, dict]:
    """Each line of the source files is the JSON of one character."""
    found = {}
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            entry = json.loads(line)
            if entry["character"] in wanted:
                found[entry["character"]] = entry
    return found


# The signs that say how a character is put together, and where the parts are.
PLACES = {
    "⿰": ("left", "right"),
    "⿱": ("top", "bottom"),
    "⿲": ("left", "middle", "right"),
    "⿳": ("top", "middle", "bottom"),
    **dict.fromkeys("⿴⿵⿶⿷⿸⿹⿺", ("outer", "inner")),
    "⿻": ("", ""),  # the parts lie on each other
}


def read_parts(signs: list[str]) -> str:
    """Takes one part from the front: its character, "" when it has none. The
    parts inside it are not needed."""
    sign = signs.pop(0)
    if sign not in PLACES:
        return "" if sign == "？" else sign
    for _ in PLACES[sign]:
        read_parts(signs)
    return ""


def groups(entry: dict) -> list[dict]:
    """The two or three big parts of a character and the numbers of their strokes.
    Empty when it is one piece or the data does not know which stroke is where."""
    sign, *rest = entry["decomposition"]
    places = PLACES.get(sign, ("",))
    if not all(places):
        return []
    parts = [{"han": read_parts(rest), "place": p, "strokes": []} for p in places]
    for stroke, path in enumerate(entry["matches"]):
        if not path:
            return []
        parts[path[0]]["strokes"].append(stroke)
    return parts if all(part["strokes"] for part in parts) else []


def main(folder: Path) -> None:
    wanted = {char for word in load_examples() for char in word}
    dictionary = read(folder / "dictionary.txt", wanted)
    graphics = read(folder / "graphics.txt", wanted)
    if missing := wanted - (dictionary.keys() & graphics.keys()):
        sys.exit(f"Not in the data: {' '.join(sorted(missing))}")
    result = {
        char: {
            "meaning": dictionary[char].get("definition", ""),
            "radical": dictionary[char]["radical"],
            "parts": dictionary[char]["decomposition"],
            "origin": dictionary[char].get("etymology", {}).get("hint", ""),
            "strokes": graphics[char]["strokes"],
            "medians": graphics[char]["medians"],
            "groups": groups(dictionary[char]),
        }
        for char in sorted(wanted)
    }
    CHARACTERS_FILE.write_text(
        json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    print(f"{len(result)} characters, {CHARACTERS_FILE.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
