"""Frozen copy of app/symptoms.py as it was before the symptom-v2 rule changes (Phase 5).

Used only to compare baseline and improved analyzers on the same records. Verified to reproduce
tests/data/symptoms_v2/results/baseline_dev_val.json exactly before use. Never imported by app/.
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Optional, Tuple

# --- Hazards --------------------------------------------------------------------------------

_SHOCK_TARGET = r"(?:me|him|her|us|them|someone|the\s+\w+)"
HAZARD_PATTERNS: Dict[str, re.Pattern] = {
    "sparks": re.compile(r"\bspark(?:s|ing|ed)?\b|\bsparky\b|\barc(?:s|ing|ed)?\b"),
    "smoke": re.compile(r"\bsmok(?:e|es|ing|ed|ey|y)\b"),
    "gas smell": re.compile(
        r"\bgas\s+(?:smell|odou?r|leak(?:s|ing|age)?)\b"
        r"|\b(?:smell(?:s|ing|ed)?|odou?r|stench|whiff)\s+(?:of\s+|like\s+)?gas\b"
        r"|\bleak(?:s|ing)?\s+gas\b"
    ),
    "electric shock": re.compile(
        r"\belectric(?:al)?\s+shocks?\b"
        r"|\b(?:got|get|gets|getting|gave|give|gives|giving)\s+(?:" + _SHOCK_TARGET + r"\s+)?"
        r"(?:an?\s+)?(?:\w+\s+)?shocks?\b(?!\s+absorb)"
        r"|\b(?:got\s+|get\s+|getting\s+|was\s+|been\s+)?shocked\s+(?:" + _SHOCK_TARGET + r"|by|from|when|while)\b"
        r"|\belectrocut\w*"
    ),
    "fire": re.compile(
        r"\bfire\b|\bflames?\b|\bflaming\b"
        r"|\b(?:burning|burnt)\s+(?:\w+\s+)?(?:smell|odou?r)\b"
        r"|\bsmell(?:s|ing|ed)?\s+(?:of\s+|like\s+)?(?:\w+\s+){0,3}?(?:burning|burnt)\b"
    ),
}

_IGNITER = re.compile(r"\bignit\w*")

_NEGATION = re.compile(
    r"\b(?:no|not|never|without|none|nor|neither|nothing|free\s+of|no\s+signs?\s+of)\b|n't\b|\b(?:doesnt|dont|didnt|wont|cant|isnt|wasnt|arent)\b"
)
_NEGATION_WINDOW_WORDS = 5
_TRAILING_NEGATION = re.compile(
    r"\b(?:none|not|nothing|no\s+\w+)\s+(?:found|needed|detected|present|seen|observed|required)\b"
    r"|\bruled\s+out\b"
)

_HYPOTHETICAL = re.compile(
    r"\b(?:might|may|maybe|worried|worry|worries|afraid|fear|fears|risk|in\s+case|if|whether"
    r"|potential(?:ly)?|possible|possibly|concerned)\b"
    r"|\bcould\b(?!\s+(?:smell|see|hear|feel|notice))"
)

_CLAUSE_SPLIT = re.compile(
    r"[.;,!?\n]+|\b(?:and|but|then|also|so|now|while|though|although|however)\b"
)


@dataclass(frozen=True)
class Clause:
    text: str
    is_question: bool


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").lower()
    text = text.replace("’", "'").replace("‘", "'")
    return re.sub(r"[ \t\r\f\v]+", " ", text)


def split_clauses(text: str) -> List[Clause]:
    clauses = []
    pos = 0
    for m in _CLAUSE_SPLIT.finditer(text):
        chunk = text[pos : m.start()].strip()
        if chunk:
            clauses.append(Clause(chunk, "?" in m.group(0)))
        pos = m.end()
    tail = text[pos:].strip()
    if tail:
        clauses.append(Clause(tail, False))
    return clauses


def _is_negated(clause: str, start: int) -> bool:
    before = clause[:start].split()[-_NEGATION_WINDOW_WORDS:]
    return bool(_NEGATION.search(" ".join(before)))


def _present_matches(pattern: re.Pattern, clause: str, trailing_context: Optional[str] = None) -> bool:
    for m in pattern.finditer(clause):
        if _is_negated(clause, m.start()):
            continue
        if trailing_context is not None and _TRAILING_NEGATION.search(clause[m.end():] + " " + trailing_context):
            continue
        return True
    return False


def find_hazards(text: str) -> List[str]:
    found = []
    clauses = split_clauses(normalise(text))
    for i, clause in enumerate(clauses):
        if clause.is_question or _HYPOTHETICAL.search(clause.text):
            continue
        following = clauses[i + 1].text if i + 1 < len(clauses) else ""
        trailing = following if _TRAILING_NEGATION.match(following) else ""
        for name, pattern in HAZARD_PATTERNS.items():
            if name in found:
                continue
            if name == "sparks" and _IGNITER.search(clause.text):
                continue
            if _present_matches(pattern, clause.text, trailing):
                found.append(name)
    return found


# --- Contradictions -------------------------------------------------------------------------

_NEG_VERB = r"(?:won'?t|will\s+not|wont|does(?:n'?t|\s+not)|doesnt|can'?t|cannot|not|isn'?t|is\s+not|never)"

FAULT_CUES: Dict[str, re.Pattern] = {
    "no_power": re.compile(
        r"\bno\s+power\b|\b(?:completely|totally|stone)\s+dead\b|\bwon'?t\s+(?:turn|switch|power)\s+on\b"
        r"|\b" + _NEG_VERB + r"\s+(?:turn|switch|power)(?:ing)?\s+on\b|\bnothing\s+happens\b"
        r"|\bno\s+lights?\b|\bdead\s+unit\b"
    ),
    "not_heating": re.compile(
        r"\bnot\s+heating\b|\b" + _NEG_VERB + r"\s+(?:heat|warm)(?:ing)?(?:\s+up)?\b|\bno\s+hot\s+water\b"
        r"|\b(?:water|oven|food)\s+(?:is\s+|stays\s+|remains\s+)?(?:cold|lukewarm)\b|\bcold\s+water\s+only\b"
        r"|\bnot\s+(?:getting\s+)?hot\b"
    ),
    "not_cooling": re.compile(
        r"\bnot\s+cooling\b|\b" + _NEG_VERB + r"\s+cool(?:ing)?\b|\bnot\s+(?:getting\s+)?cold\b"
        r"|\bblowing\s+(?:hot|warm)\s+air\b|\b(?:fridge|freezer|refrigerator)\s+(?:is\s+)?warm\b"
        r"|\b(?:ice|food)\s+(?:is\s+)?(?:melting|thawing|defrosting)\b|\bno\s+cold\s+air\b"
    ),
    "water_leak": re.compile(
        r"\bleak(?:s|ing|ed|y)?\b|\bpuddles?\b|\bpool(?:s|ing|ed)?\s+(?:of\s+)?water\b|\bwater\s+pool(?:s|ing|ed)?\b|\bwater\s+(?:on|all\s+over)\s+(?:the\s+)?floor\b|\bdripping\b"
    ),
    "drainage_or_blockage": re.compile(
        r"\b" + _NEG_VERB + r"\s+drain(?:ing)?\b|\bstanding\s+water\b|\bblock(?:ed|age)\b|\bclogged\b"
        r"|\bdrain\s+(?:is\s+)?(?:blocked|clogged)\b"
    ),
    "noise_or_vibration": re.compile(
        r"\bnois(?:e|y)\b|\bloud\b|\brattl\w*|\bvibrat\w*|\bgrinding\b|\bsqueal\w*|\bbanging\b|\bknocking\b"
    ),
    "door_seal_or_latch": re.compile(
        r"\bdoor\s+(?:" + _NEG_VERB + r"\s+(?:close|shut|latch|lock|seal)|(?:is\s+)?(?:stuck|broken|jammed))"
        r"|\blatch\s+(?:is\s+)?(?:broken|faulty|loose|stuck)\b"
        r"|\b(?:door\s+)?(?:seal|gasket)\s+(?:is\s+)?(?:torn|broken|damaged|split|perished|loose|cracked)\b"
    ),
    "control_panel_or_display": re.compile(
        r"\bdisplay\s+(?:is\s+)?(?:blank|flicker\w*|garbled|dead|faulty|showing\s+error)\b"
        r"|\bbuttons?\s+(?:are\s+|is\s+)?(?:unresponsive|not\s+working|" + _NEG_VERB + r"\s+(?:work|respond))\b"
        r"|\btouch\s*(?:pad|panel|screen)\s+(?:is\s+)?(?:unresponsive|not\s+working)\b|\berror\s+code\b"
    ),
    "electrical_or_control_board": re.compile(
        r"\b(?:control|circuit|main|pcb)\s+board\b|\bpcb\b|\btrips?\s+(?:the\s+)?(?:breaker|fuse|rcd|mcb)\b"
        r"|\btripping\s+(?:the\s+)?(?:breaker|fuse|rcd|mcb)\b|\bwiring\s+(?:fault|damaged|burnt)\b"
    ),
    "motor_or_drive": re.compile(
        r"\bmotor\b|\bdrum\s+(?:" + _NEG_VERB + r"\s+(?:turn|spin|rotate)|(?:is\s+)?stuck)\b"
        r"|\bnot\s+spinning\b|\b" + _NEG_VERB + r"\s+spin\b|\bdrive\s+belt\b|\bbelt\s+(?:is\s+)?(?:broken|snapped|slipping)\b"
        r"|\bfan\s+(?:" + _NEG_VERB + r"\s+(?:turn|spin)|not\s+spinning)\b|\bcompressor\b"
    ),
}

_COMPATIBLE_GROUPS: Tuple[FrozenSet[str], ...] = (
    frozenset({"no_power", "electrical_or_control_board", "control_panel_or_display"}),
    frozenset({"water_leak", "drainage_or_blockage"}),
    frozenset({"water_leak", "door_seal_or_latch"}),
    frozenset({"motor_or_drive", "noise_or_vibration"}),
    frozenset({"not_cooling", "motor_or_drive"}),
    frozenset({"not_heating", "electrical_or_control_board"}),
    frozenset({"not_cooling", "electrical_or_control_board"}),
)
_NEVER_CONTRADICTED = frozenset({"other", "installation_or_setup"})


def compatible(a: str, b: str) -> bool:
    return a == b or any(a in g and b in g for g in _COMPATIBLE_GROUPS)


def fault_cues(text: str) -> List[str]:
    found = []
    for clause in split_clauses(normalise(text)):
        for category, pattern in FAULT_CUES.items():
            if category not in found and _present_matches(pattern, clause.text):
                found.append(category)
    return found


def find_contradiction(text: str, fault_category: str) -> Optional[str]:
    if fault_category in _NEVER_CONTRADICTED:
        return None
    cues = fault_cues(text)
    if any(compatible(fault_category, c) for c in cues):
        return None
    conflicting = [c for c in cues if not compatible(fault_category, c)]
    return conflicting[0] if conflicting else None
