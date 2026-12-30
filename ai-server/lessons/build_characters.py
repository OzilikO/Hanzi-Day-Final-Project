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
        }
        for char in sorted(wanted)
    }
    CHARACTERS_FILE.write_text(
        json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    print(f"{len(result)} characters, {CHARACTERS_FILE.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
