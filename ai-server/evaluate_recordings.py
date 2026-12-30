"""Grade every saved attempt again and measure the tone check.

    .venv\\Scripts\\python.exe evaluate_recordings.py              (both methods)
    .venv\\Scripts\\python.exe evaluate_recordings.py --method models   (or: rules)
    .venv\\Scripts\\python.exe evaluate_recordings.py --details    (every syllable)

It compares the pitch rules (our first version) with the ready-made speech
models. The recordings are used only for this measurement, never for training.
Azure is not called: each attempt has Azure's saved answer.

For every syllable the label "said" (the tone really spoken) is compared with
the result:

- tone recognised: the closest tone shape is the tone that was said
- correct syllables: said right -> should not fail and get no tone complaint
- mistakes: said with another tone on purpose -> should fail

The results are also split by the recording session's sections, by the
boundary type of two-syllable words ("gap" / "no gap") and by speaker.
"""

import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

from pronunciation import ensemble, grader
from pronunciation.attempts import DEFAULT_DIR, load_attempts
from pronunciation.audio import load_audio
from pronunciation.ensemble import Listener
from pronunciation.syllables import NEUTRAL

GROUPS = ("section", "boundary", "speaker")  # meta.json fields to split by


def count(counts: Counter, syllable: dict, said: int, expected: int) -> None:
    counts["syllables"] += 1
    counts["recognised"] += syllable["closest_tone"] == said
    if said == expected:
        counts["correct"] += 1
        counts["correct_passed"] += syllable["status"] != "fail"
        counts["correct_no_complaint"] += syllable["issue"] is None
    else:
        counts["mistakes"] += 1
        counts["mistakes_caught"] += syllable["status"] == "fail"


def evaluate(
    folder: Path,
    details: bool,
    groups: dict | None = None,
    listener: Listener | None = None,
) -> Counter:
    """Overall counts by the speech models, or by the pitch rules without them.
    `groups` (if given) is filled with counts per group:
    groups["section"]["Two syllables"] -> Counter."""
    counts = Counter()
    for attempt in load_attempts(folder):
        samples, assessment = load_audio(attempt.wav), attempt.assessment
        if listener:
            heard = listener.listen(samples)
            result = ensemble.grade(attempt.word, samples, heard, assessment)
        elif assessment:
            result = grader.grade(attempt.word, samples, assessment)
        else:  # the pitch rules need Azure's times
            continue
        marks = []
        for syllable, said in zip(result["syllables"], attempt.said, strict=True):
            expected = syllable["surface_tone"]
            if expected == NEUTRAL or said == NEUTRAL:
                marks.append(f"{syllable['pinyin']}: neutral, not tone-checked")
                continue
            count(counts, syllable, said, expected)
            if groups is not None:
                for field in GROUPS:
                    name = attempt.meta.get(field) or "-"
                    count(
                        groups.setdefault(field, {}).setdefault(name, Counter()),
                        syllable,
                        said,
                        expected,
                    )
            marks.append(
                f"{syllable['pinyin']}: said {said}, closest {syllable['closest_tone']}"
                f", {syllable['status']} {syllable['score']}"
                + (f" - {syllable['issue']}" if syllable["issue"] else "")
            )
        counts["attempts"] += 1
        if details:
            print(f"{attempt.folder.name}  overall {result['overall_score']}")
            for mark in marks:
                print("   ", mark)
            if attempt.note:
                print("    note:", attempt.note)
    return counts


def percent(part: int, whole: int) -> str:
    return f"{part}/{whole} ({100 * part / whole:.0f}%)" if whole else "-"


def print_groups(groups: dict) -> None:
    for field in GROUPS:
        table = groups.get(field, {})
        if set(table) <= {"-"}:
            continue  # nothing from the recording session
        print(f"\nBy {field}:")
        print(
            f"  {'':30} {'tone recognised':>16} {'right: passed':>15} {'mistake: failed':>16}"
        )
        for name, c in table.items():
            print(
                f"  {name[:30]:30}"
                f" {percent(c['recognised'], c['syllables']):>16}"
                f" {percent(c['correct_passed'], c['correct']):>15}"
                f" {percent(c['mistakes_caught'], c['mistakes']):>16}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--details", action="store_true")
    parser.add_argument("--method", choices=("rules", "models", "both"), default="both")
    args = parser.parse_args()
    if not args.dir.exists():
        sys.exit(f"No saved attempts in {args.dir}. Tick 'Save' on the demo page.")

    methods = {}
    if args.method in ("rules", "both"):
        methods[grader.METHOD] = None
    if args.method in ("models", "both"):
        methods[ensemble.METHOD] = Listener.load()
        if methods[ensemble.METHOD] is None:
            sys.exit("Run first: python download_models.py speech")
    for name, listener in methods.items():
        print(f"\n=== {name} ===")
        groups = defaultdict(dict)
        print_counts(evaluate(args.dir, args.details, groups, listener))
        print_groups(groups)


def print_counts(c: Counter) -> None:
    print(f"Attempts: {c['attempts']}, tone-checked syllables: {c['syllables']}")
    for text, part, whole in (
        ("Tone recognised (closest = said)", "recognised", "syllables"),
        ("Said right, not failed", "correct_passed", "correct"),
        ("Said right, no tone complaint", "correct_no_complaint", "correct"),
        ("Wrong tone said, failed", "mistakes_caught", "mistakes"),
    ):
        print(f"{text + ':':34}{percent(c[part], c[whole])}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Chinese in the Windows console
    main()
