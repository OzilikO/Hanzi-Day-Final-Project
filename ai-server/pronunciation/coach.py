"""Turns what the models heard into advice (fixed rules, no model).

Three tiers for the tone, by the probability of the right tone:

- "clear" (90-100%): the tone is confirmed.
- "close" (the right tone won, but below 90%): it is right, and the tip
  says which other tone it drifts to.
- "other" (another tone won): the tip explains the difference between the
  tone that was heard and the right one.
"""

from .phonetics import FINALS, INITIALS, Sounds

CLEAR = 0.90

SHAPES = {
    1: "high and flat",
    2: "rising, like asking “what?”",
    3: "low, dipping down",
    4: "falling fast, like a firm “no!”",
    5: "short and light",
}

# (right tone, tone that was heard) -> how to get from one to the other
TONE_TIPS = {
    (1, 2): "Your voice went up. Start high and stay there.",
    (1, 3): "Your voice went low. Keep it high and flat, like singing one note.",
    (1, 4): "Your voice fell. Hold the high note until the end.",
    (1, 5): "It was too short. Hold it high and long.",
    (2, 1): "It stayed flat. Start in the middle and let your voice rise.",
    (2, 3): "It dipped first. Start rising at once.",
    (2, 4): "Your voice fell. Go up instead, like asking “what?”.",
    (2, 5): "It was too short. Take time to rise.",
    (3, 1): "It stayed high. Drop your voice low.",
    (3, 2): "It only rose. Go down low first.",
    (3, 4): "It fell from high. Start lower and stay low.",
    (3, 5): "It was too short. Stay low a little longer.",
    (4, 1): "It stayed flat. Start high and drop quickly.",
    (4, 2): "Your voice went up. Start high and fall.",
    (4, 3): "It stayed low. Start high, then drop.",
    (4, 5): "It was too weak. Start high and fall firmly.",
    (5, 1): "It was too strong. Say it short and light, without a tone.",
    (5, 2): "It rose. Say it short and light, without a tone.",
    (5, 3): "It dipped. Say it short and light, without a tone.",
    (5, 4): "It fell too firmly. Say it short and light, without a tone.",
}

# For a right tone that is not yet clear: (tone, tone it drifts to)
DRIFT_TIPS = {
    (1, 2): "Keep the end flat, so it doesn’t rise.",
    (1, 3): "Start a little higher.",
    (1, 4): "Keep the end up, so it doesn’t fall.",
    (2, 1): "Rise a bit more.",
    (2, 3): "Start rising a bit sooner.",
    (2, 4): "Let the end go up.",
    (3, 1): "Go a bit lower.",
    (3, 2): "Stay low longer before you rise.",
    (3, 4): "Start lower, so it doesn’t sound like a fall.",
    (4, 1): "Fall a bit deeper.",
    (4, 2): "Start higher, then fall.",
    (4, 3): "Start higher, so the fall is clear.",
}

PUFF = (
    "Hold your hand before your mouth: {strong} needs a puff of air, {weak} has none."
)
CURL = "For {curled} curl the tip of your tongue back; for {flat} keep it behind the teeth."
SMILE = "For {smile} smile and keep your tongue flat and forward; for {curled} curl it back."


def _pairs(tip: str, first: str, second: str, pairs: list[tuple[str, str]]) -> dict:
    """The same tip for both directions of each pair."""
    tips = {}
    for a, b in pairs:
        text = tip.format(**{first: a, second: b})
        tips[a, b] = tips[b, a] = text
    return tips


CONSONANT_TIPS = {
    **_pairs(
        PUFF,
        "strong",
        "weak",
        [("p", "b"), ("t", "d"), ("k", "g"), ("q", "j"), ("ch", "zh"), ("c", "z")],
    ),
    **_pairs(CURL, "curled", "flat", [("zh", "z"), ("ch", "c"), ("sh", "s")]),
    **_pairs(SMILE, "smile", "curled", [("j", "zh"), ("q", "ch"), ("x", "sh")]),
    **_pairs(
        "{one} and {two} differ in the nose: n lets the air out through it, l does not.",
        "one",
        "two",
        [("n", "l")],
    ),
}


def _name(tone: int) -> str:
    return "the light tone" if tone == 5 else f"tone {tone}"


def tone_tier(probability: float, right: bool) -> str:
    if not right:
        return "other"
    return "clear" if probability >= CLEAR else "close"


def tone_advice(target: int, tones: dict[int, float]) -> str | None:
    """What to do about the tone; None when it was clear."""
    heard = max(tones, key=tones.get)
    tier = tone_tier(tones[target], heard == target)
    if tier == "clear":
        return None
    if tier == "other":
        return f"It sounded like {_name(heard)}. {TONE_TIPS[target, heard]}"
    runner_up = max((t for t in tones if t != target), key=tones.get)
    drift = DRIFT_TIPS.get((target, runner_up), f"Make it clearly {SHAPES[target]}.")
    return f"{_name(target).capitalize()} is right. {drift}"


def consonant_advice(target: str, heard: str) -> str | None:
    """`target` and `heard` in Bopomofo; None when there is no rule for them."""
    pair = INITIALS.get(target), INITIALS.get(heard)
    tip = CONSONANT_TIPS.get(pair)
    return f"{pair[0]} sounded like {pair[1]}. {tip}" if tip else None


def vowel_advice(sounds: Sounds, heard: str | None) -> str | None:
    """Only u and ü are judged: 路 lù and 绿 lǜ.

    The phonetic model writes i for ü after l and n, also for a native voice.
    So ü counts as wrong only when a u was heard, and u when an i or ü was."""
    if heard is None or sounds.initial not in ("ㄌ", "ㄋ"):
        return None
    target, other = FINALS[sounds.final], FINALS.get(heard)
    if target == "ü" and other == "u":
        return "ü sounded like u. Say “ee” and round your lips."
    if target == "u" and other in ("i", "ü"):
        return "u sounded like ü. Pull your tongue back and round your lips."
    return None
