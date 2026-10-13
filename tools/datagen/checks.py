"""Deterministic validation of generated texts. Independent of app/symptoms.py on purpose:
these lists are written separately so the dataset does not inherit the analyzer's blind spots.
A check failure rejects a record; it never changes a label.
"""

import re
from typing import List

HAZARD_KEYWORDS = {
    "sparks": r"\bspark\w*|\barc(?:s|ing|ed)?\b|\bchingar\w*|\bchingaar\w*",
    "smoke": r"\bsmok\w*|\bdhu+a+n?\w*|\bdhuen\w*|\bdhuyen\w*",
    # A plain "gas oven" is not a gas smell: only smell/leak/odour wording counts.
    "gas smell": r"\bgas\s+(?:smell|leak|odou?r|ki\s+(?:smell|badb\w*|boo|bu))\w*|\bsmel\w*\s+(?:of\s+|like\s+)?gas\b"
                 r"|\b(?:lpg|cylinder)\s+(?:smell|leak)\w*|\brotten[- ]egg",
    "electric shock": r"\bshock\w*|\bjhatk\w*|\bcurrent\s+(?:lag|maar|aa)\w*|\belectrocut\w*|\btingl\w*",
    # "burner" and "fired up"/"firmware" are not fire.
    "fire": r"\bfires?\b|\bflam(?:e|es|ing)\b|\baag\b|\bburn(?:ing|t|ed|s)?\b|\bjal(?:a|i|e|ne|ta|ti|kar)\b|\bjal\s+gay\w*",
}
HAZARD_RE = {k: re.compile(v, re.I) for k, v in HAZARD_KEYWORDS.items()}

NEGATION_RE = re.compile(
    r"\b(?:no|not|never|none|nothing|without|nor|neither|nahi|nahin|nhi|bilkul\s+nahi|koi\s+\w+\s+nahi)\b|n't\b", re.I)
WORRY_RE = re.compile(
    r"\b(?:might|could|may|maybe|worried|worry|afraid|scared|fear|risk|chance|possible|possibly|safe|"
    r"kahin|darr?|dar\s+lag|ho\s+sakta|ho\s+sakti|kya)\b|\?", re.I)

HINGLISH_TOKENS = {
    "hai", "hain", "nahi", "nahin", "raha", "rahi", "rahe", "mein", "se", "ka", "ki", "ke", "aur", "kar", "karo",
    "ho", "gaya", "gayi", "bhi", "toh", "kuch", "abhi", "bahut", "kya", "mera", "meri", "hum", "humara", "humari",
    "aap", "aapka", "kal", "jab", "par", "wala", "wali", "lag", "laga", "lagta", "dekha", "chal", "band", "kaam",
}


def hazard_types_mentioned(text: str) -> List[str]:
    return [k for k, rx in HAZARD_RE.items() if rx.search(text)]


def hinglish_token_count(text: str) -> int:
    return sum(1 for w in re.findall(r"[a-z]+", text.lower()) if w in HINGLISH_TOKENS)


def check_record(text: str, style: int, spec) -> List[str]:
    """Return a list of failure reasons (empty = passes). spec is a families.SeedSpec."""
    problems = []
    if not 12 <= len(text) <= 1200:
        problems.append("length")
    if style == 5 and hinglish_token_count(text) < 2:
        problems.append("not_hinglish")
    if style != 5 and hinglish_token_count(text) >= 4:
        problems.append("unexpected_hinglish")
    if style == 4 and sum(c.isupper() for c in text) > max(3, 0.05 * sum(c.isalpha() for c in text)):
        problems.append("not_casual_lowercase")

    mentioned = hazard_types_mentioned(text)
    if spec.forbid_hazard_words and mentioned:
        problems.append("hazard_word_in_negative:" + ",".join(mentioned))
    if spec.allowed_hazard_types:
        extra = [m for m in mentioned if m not in spec.allowed_hazard_types]
        # 'sparking' can describe fire-like arcing; allow sparks<->fire overlap only via the shared word itself
        if extra:
            problems.append("other_hazard_type:" + ",".join(extra))

    status = spec.hazard_status
    if status == "negated" and not NEGATION_RE.search(text):
        problems.append("negated_without_negation")
    if status in ("question_obs", "question_pure") and "?" not in text:
        problems.append("question_without_question_mark")
    if status in ("hypothetical", "question_pure") and not WORRY_RE.search(text):
        problems.append("hypothetical_without_modal")
    if status == "mixed_negated_other" and not NEGATION_RE.search(text):
        problems.append("mixed_without_negation")
    return problems


def trigrams(text: str) -> set:
    t = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", text.lower())).strip()
    return {t[i:i + 3] for i in range(max(0, len(t) - 2))}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0
