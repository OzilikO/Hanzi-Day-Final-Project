"""Grade every saved attempt again with the current code and measure the tone check.

    .venv\\Scripts\\python.exe evaluate_recordings.py              (all attempts)
    .venv\\Scripts\\python.exe evaluate_recordings.py --details    (every syllable)

Azure is not called: each attempt has Azure's saved answer. So after changing
the tone check (e.g. how syllables are cut), run this again and compare.

For every syllable the label "said" (the tone really spoken) is compared with
the result:

- tone recognised: the closest tone shape is the tone that was said
- correct syllables: said right -> should not fail and get no tone complaint
- mistakes: said with another tone on purpose -> should fail
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

from pronunciation.attempts import DEFAULT_DIR, load_attempts
from pronunciation.audio import load_audio
from pronunciation.grader import grade
from pronunciation.syllables import NEUTRAL


def evaluate(folder: Path, details: bool) -> Counter:
    counts = Counter()
    for attempt in load_attempts(folder):
        result = grade(attempt.word, load_audio(attempt.wav), attempt.assessment)
        marks = []
        for syllable, said in zip(result["syllables"], attempt.said, strict=True):
            expected = syllable["surface_tone"]
            if expected == NEUTRAL or said == NEUTRAL:
                marks.append(f"{syllable['pinyin']}: neutral, not tone-checked")
                continue
            counts["syllables"] += 1
            counts["recognised"] += syllable["closest_tone"] == said
            if said == expected:
                counts["correct"] += 1
                counts["correct_passed"] += syllable["status"] != "fail"
                counts["correct_no_complaint"] += syllable["issue"] is None
            else:
                counts["mistakes"] += 1
                counts["mistakes_caught"] += syllable["status"] == "fail"
            marks.append(
                f"{syllable['pinyin']}: said {said}, closest {syllable['closest_tone']}"
                f", {syllable['status']} {syllable['score']}"
                + (f" - {syllable['issue']}" if syllable["issue"] else "")
            )
        counts["attempts"] += 1
        print(f"{attempt.folder.name}  overall {result['overall_score']}")
        if details:
            for mark in marks:
                print("   ", mark)
            if attempt.note:
                print("    note:", attempt.note)
    return counts


def percent(part: int, whole: int) -> str:
    return f"{part}/{whole} ({100 * part / whole:.0f}%)" if whole else "-"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    if not args.dir.exists():
        sys.exit(f"No saved attempts in {args.dir}. Tick 'Save' on the demo page.")

    c = evaluate(args.dir, args.details)
    print()
    print(f"Attempts: {c['attempts']}, tone-checked syllables: {c['syllables']}")
    print("Tone recognised (closest = said):", percent(c["recognised"], c["syllables"]))
    print(
        "Said right, not failed:          ", percent(c["correct_passed"], c["correct"])
    )
    print(
        "Said right, no tone complaint:   ",
        percent(c["correct_no_complaint"], c["correct"]),
    )
    print(
        "Wrong tone said, failed:         ",
        percent(c["mistakes_caught"], c["mistakes"]),
    )


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Chinese in the Windows console
    main()
