"""Deterministic symptom-text analysis for D5 (safety hazards and contradictions).

Design (Phase 1 Q11/Q12, Phase 2, and the hazard-label change approved on 2026-10-13):
- Text is normalised and split into clauses at punctuation and at a few conjunctions.
- A hazard counts when the text reports an incident that was actually noticed: happening now,
  reported by someone, a real past incident, an uncertain but actual observation ("I think I
  smelled gas"), or an observation followed by a question ("there was smoke, is that normal?").
- A hazard does not count when it is negated ("no smoke", "koi dhuan nahi", "no fire, flames or
  smoke"), when the clause is only a future worry or a hypothetical question with nothing
  observed ("worried it might catch fire", "could it give a shock?"), or when the words are used
  harmlessly ("fire red", "smoke alarm", "shock absorber", a hob flame that will not stay lit,
  a cooktop igniter's normal spark).
- A contradiction needs the text to describe a fault from a category that is incompatible with
  the stated fault_category AND to contain nothing that supports the stated category.
  Unfamiliar wording never produces a contradiction.
English with a small, scoped set of Hinglish (Latin-script Hindi) terms.
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Optional, Tuple

# --- Shared text handling ---------------------------------------------------------------------

_NEGATION = re.compile(
    r"\b(?:no|not|never|without|none|nor|neither|nothing|free\s+of|no\s+signs?\s+of|bina|nahi|nahin|nhi|neg)\b|n't\b"
    r"|\b(?:doesnt|dont|didnt|wont|cant|isnt|wasnt|arent)\b"
)
_NEGATION_WINDOW_WORDS = 5
_LIST_NEGATOR = re.compile(r"^(?:no|not|nor|never|without|none|nothing|neg|0|zero|koi|bina)\W*$|n't$")
# Hindi puts the negation after the noun: "koi dhuan nahi tha", "spark nahi hua".
_POST_NEGATION_HI = re.compile(r"\b(?:nahi|nahin|nhi|na)\b")
_POST_NEGATION_WINDOW_WORDS = 6
# English non-occurrence stated after the term: "smoke never comes out", "sparks never appeared",
# "burning smell has not been noticed", "the gas smell is gone". Deliberately limited to verbs of
# appearing / being noticed, so "smoke that would not stop" still counts as a hazard.
_POST_NEGATION_EN = re.compile(
    r"^\W*(?:[\w']+\W+){0,3}?(?:never|not|(?:does|do|did|is|are|was|were|has|have|had)n'?t)\s+(?:been\s+)?(?:\w+\s+)?"
    r"(?:come|comes|came|appear\w*|seen|noticed|smelled|smelt|felt|observed|detected|found|happen\w*|occur\w*|present|there)\b"
    r"|^\W*(?:[\w']+\W+){0,2}?(?:is|are|was|has|have)\s+(?:now\s+)?gone\b"
    r"|^\W*(?:[\w']+\W+){0,2}?(?:went\s+away|disappeared|no\s+longer)\b"
)
# Negation stated after a hazard term ("checked for gas leaks, none found").
_TRAILING_NEGATION = re.compile(
    r"\b(?:none|not|nothing|no\s+\w+)\s+(?:found|needed|detected|present|seen|observed|required)\b"
    r"|\bruled\s+out\b"
)

# Clause boundaries: punctuation, newlines and conjunctions that start a new statement.
_CLAUSE_SPLIT = re.compile(
    r"[.;,!?\n]+|\b(?:and|but|then|also|so|now|while|though|although|however|lekin|par\s+ab)\b"
)


@dataclass(frozen=True)
class Clause:
    text: str
    is_question: bool


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").lower()
    text = text.replace("’", "'").replace("‘", "'").replace("/", " or ")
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


def _is_negated(clause: str, start: int, end: Optional[int] = None) -> bool:
    before = clause[:start].split()
    if _NEGATION.search(" ".join(before[-_NEGATION_WINDOW_WORDS:])):
        return True
    # Walk back over a list of hazard nouns: "no sparks or smoke or gas or shock or fire".
    i = len(before) - 1
    while i >= 0 and before[i].strip("'\":()") in _LIST_WORDS:
        i -= 1
    if i >= 0 and i < len(before) - _NEGATION_WINDOW_WORDS and _LIST_NEGATOR.search(before[i]):
        return True
    if end is not None:
        after = clause[end:].split()[:_POST_NEGATION_WINDOW_WORDS]
        if _POST_NEGATION_HI.search(" ".join(after)):
            return True
        if _POST_NEGATION_EN.match(clause[end:]):
            return True
    return False


_SELF_NEGATED_START = re.compile(r"(?:no|not|won'?t|wont|will\s+not|does|doesnt|dont|don'?t|can'?t|cannot|isn'?t|isnt|never|fail|stopped|nothing)\b")
_NONE_AFTER = re.compile(r"^\W*(?:or\s+\w+\W*)?:?\s*(?:none|nil|absent)\b")


def _present_matches(pattern: re.Pattern, clause: str, trailing_context: Optional[str] = None,
                     skip=None) -> bool:
    """True if the pattern occurs un-negated (and, if given, not rejected by `skip`)."""
    for m in pattern.finditer(clause):
        if _SELF_NEGATED_START.match(m.group(0)):
            # The phrase carries its own negation ("no lights", "won't latch"); only a later
            # Hindi negation or "none" can cancel it.
            if _NONE_AFTER.match(clause[m.end():]):
                continue
        elif _is_negated(clause, m.start(), m.end()) or _NONE_AFTER.match(clause[m.end():]):
            continue
        if trailing_context is not None and _TRAILING_NEGATION.search(clause[m.end():] + " " + trailing_context):
            continue
        if skip is not None and skip(clause, m):
            continue
        return True
    return False


# --- Hazards --------------------------------------------------------------------------------

_SHOCK_TARGET = r"(?:me|him|her|us|them|someone|the\s+\w+)"
HAZARD_PATTERNS: Dict[str, re.Pattern] = {
    "sparks": re.compile(
        # includes common misspellings: "sparkes", "sparkin", "sparkz"
        r"\bspark(?:s|es|z|ing|in|ed)?\b|\bsparky\b|\barc(?:s|ing|ed)?\b|\bchingar\w*|\bchingaar\w*"
    ),
    "smoke": re.compile(
        # includes common misspellings: "smokin", "smokee"
        r"\bsmok(?:e|es|ee|ing|in|ed|ey|y)\b|\bdhu+a+n\b|\bdhuaa?n\b|\bdhuen\b|\bdhuyen\b|\bdhuaan\b"
    ),
    "gas smell": re.compile(
        r"\b(?:gas|lpg|propane|cylinder)\s+(?:smell|odou?r|stench|whiff|leak(?:s|ing|age)?)\w*"
        r"|\b(?:smel\w*|odou?r|stench|whiff)\s+(?:of\s+|like\s+)?(?:\w+\s+){0,2}?(?:gas|lpg|propane)\b"
        r"|\bleak(?:s|ing|ed)?\s+(?:\w+\s+)?(?:gas|lpg)\b|\brotten[- ]egg\s+(?:smell|odou?r)"
        r"|\bgas\s+ki\s+(?:smell|badb\w*|boo|bu|gandh)\b|\bgas\s+(?:leak|nikal)\w*"
    ),
    "electric shock": re.compile(
        r"\belectric(?:al)?\s+(?:shocks?|jolt|current)\b"
        r"|\b(?:got|get|gets|getting|gave|give|gives|giving|felt|feel|feels|feeling|received|had|experienced|suffered|took)\s+"
        r"(?:" + _SHOCK_TARGET + r"\s+)?(?:a\s+|an\s+|the\s+)?(?:\w+\s+)?shocks?\b"
        r"|\b(?:got|get|gets|getting|was|were|been|being|is|am|are)\s+shocked\b"
        r"(?!\s+(?:by|at|with|to\s+see)\s+(?:\w+\s+){0,3}?(?:price|bill|quote|cost|charge|amount|news|estimate|invoice|fee|rate|total)s?\b)"
        r"|\bshocked\s+(?:" + _SHOCK_TARGET + r"|when|while|whenever|on\s+touch\w*|(?:on|upon)\s+contact)\b"
        r"|\bshocks?\s+(?:from|off|on|when|while|whenever|incident|event)\b"
        r"|\bshock\w*\b(?=[^.]{0,40}?\b(?:touch\w*|contact)\b)"
        r"|\b(?:touch\w*|contact)\s*(?:=|->|→|:|-)\s*(?:a\s+)?shock\w*"
        r"|\belectrocut\w*"
        r"|\b(?:felt|feel|feels|feeling|got|get|gets|getting|had)\s+(?:[\w']+\s+){0,3}?tingl\w*"
        r"|\btingl\w*\s+(?:sensation|feeling|in\s+(?:my|his|her|their|the)\s+\w+)"
        r"|\btingl\w*\s+(?:feel|felt|mehsoos)\s*(?:hu[ai]|ho\w*|kiya)?\b"
        r"|\btingl\w*\b(?=[^.]{0,40}?\b(?:touch\w*|contact)\b)"
        r"|\b(?:felt|feel|feeling|got|getting|gave|giving)\s+(?:a\s+)?(?:\w+\s+)?(?:current|jolt)\b"
        r"|\bjhatk\w*|\bcurrent\s+(?:lag|maar|aa)\w*"
        r"|\bshock\s+(?:lag|maar|mar(?:ta|ti|a|e))\w*|\bshock\s+(?:aa|de)(?:ta|ti|ya|yi|\s+rah\w*)\b|\bkarant\b|\bbijli\s+ka\s+(?:jhatka|shock)|\bbijli\s+lag\w*|\bzap\w*"
    ),
    "fire": re.compile(
        r"\bfire\b|\bflames?\b|\bflaming\b|\bon\s+fire\b|\bsmoulder\w*|\bsmolder\w*"
        r"|\bflams?\b|\b(?:burn|burning|burnt|scorch\w*|melting)\s+(?:\w+\s+)?(?:smell|odou?r)\b"
        r"|\bsmel\w*\s+(?:of\s+|like\s+)?(?:\w+\s+){0,3}?(?:burn\w*|scorch\w*)\b"
        r"|\baag\b|\baanch\b|\bjal\s+(?:gay|raha|rahi|uth)\w*|\bjaln\w*\s+(?:jaisa\s+|jaisi\s+|ki\s+)?(?:smell|badb\w*|boo|bu)"
    ),
}

# One combined pattern, used only to skip clauses that contain no hazard word at all.
_ANY_HAZARD = re.compile("|".join(f"(?:{p.pattern})" for p in HAZARD_PATTERNS.values()))

# Harmless uses of hazard words, removed before hazard matching.
_LOOKALIKES = re.compile(
    r"\bfire[- ]?(?:engine[- ]?)?red\b|\bfire[- ]?(?:safety|extinguisher|resistant|rated|proof|door|exit)\w*"
    r"|\bsmoke\s+(?:alarm|detector)s?\b|\bshock[- ]?(?:absorber|proof|resistant)\w*"
    r"|\b(?:worn|old|rear|front|replace|faulty)\s+shocks\b|\bshocks\s+(?:getting\s+|are\s+|were\s+)?worn\b"
    r"|\bfire[sd]?\s+up\b|\bto\s+fire\b|\bfire\s+hot\w*"
    r"|\bnon[- ]?smok\w*|\b(?:cigarette|tobacco|cigar)\s+smoke\b"
    r"|\bsmok(?:ing|in|ed|es)?\s+(?:a\s+)?(?:cigarettes?|cigs?|bidi|beedi|cigars?|outside|on\s+the\s+balcony)\b"
)
# A gas cooktop igniter's normal spark, unless a plug/socket/wire is involved.
_IGNITER = re.compile(r"\bignit\w*|\bigniter\b|\bclick\w*")
_ELECTRICAL_PART = re.compile(r"\b(?:plug|socket|cable|wire|wiring|cord|board|switch|outlet|mains)\b")
# A burner flame that will not light or stay lit is a fault, not a fire.
_FLAME_FAULT = re.compile(
    r"\b(?:won'?t|wont|will\s+not|not|doesn'?t|does\s+not|fail\w*\s+to|nahi)\s+(?:light|ignite|stay\s+lit|jal)\w*"
    r"|\b(?:go|goes|went|going|dies|died|die)\s+out\b|\bblue\s+flame\b|\bget\w*\s+(?:a\s+)?flame\b|\bpilot\b"
    r"|\b(?:didn'?t|did\s+not|doesn'?t|won'?t|not)\s+catch\b"
    r"|\bbuj\w*"
)

_BURNER = re.compile(r"\b(?:burner|chulha|stove|hob)\b")

# Only-a-worry markers, and markers that something was actually noticed.
_FUTURE_WORRY = re.compile(
    r"\b(?:might|may|could|will|would|maybe|perhaps)\b(?!\s+(?:have|smell|see|hear|feel|notice))"
    r"|\b(?:worried|worry|worries|afraid|scared|fear|fears|concern\w*|risk|whether|wondering|wonder)\b"
    r"|\bin\s+case\b|\bwhat\s+if\b|\bif\b|\bpossib\w*|\bpotential\w*|\bin\s+(?:the\s+)?future\b|\blater\b"
    r"|\bsakt\w*|\bdar\w*\b|\bkahin\b|\bchinta\b|\baage\b|\bnervous\b|\banxious\b|\bagar\b|\bhypothetical\w*"
)
_OBSERVED = re.compile(
    r"\b(?:saw|seen|seeing|noticed|noticing|observed|smelled|smelt|smellt|smelling|felt|heard|detected"
    r"|found|got|received|experienced|happened|occurred|came|coming|emitting|emitted|appeared"
    r"|seemed|looked\s+like|there\s+was|there\s+were|i\s+think\s+i)\b"
    r"|\b(?:might|may|could|must)\s+have\b"
    r"|\b(?:dekh|dikh)\w*|\bmehsoos\b|\blag\s+gay\w*|\blaga\b|\blagi\b|\baa\s+rah\w*|\baaya\b|\baayi\b"
    r"|\bnikl\w*|\bnikal\s+rah\w*|\bhua\b|\bhui\b|\btha\b|\bthi\b"
    # present-tense events ("smoke comes out if I run it", "it sparks if I plug it in")
    r"|\b(?:comes|pours|shoots|appears)\b"
    r"|\b(?:it|this|unit|machine|appliance|plug|socket|cable|wire|cord|board)\s+(?:sparks|smokes|smells|trips)\b"
)
# Recurring reports ("whenever I start it", "every time") describe something that happens.
_HABITUAL = re.compile(
    r"\b(?:every\s+time|everytime|whenever|each\s+time|always|keeps|repeatedly|usually|often)\b"
    r"|\bbaar[- ]baar\b|\bjab\s+bhi\b|\bhar\s+baar\b"
)
# Explicit possibility / worry: a recurring phrase does not turn these into observations.
_STRONG_WORRY = re.compile(
    r"\b(?:might|could|may|maybe|perhaps|possib\w*|potential\w*|worried|worry|worries|afraid|scared|fear|fears"
    r"|concern\w*|risk|what\s+if|in\s+(?:the\s+)?future|sakt\w*|dar\w*|chinta|kahin)\b"
)
# A clause that is only a list item continuing a negated list ("no fire, flames, or smoke").
_LIST_WORDS = frozenset(
    "or and nor any signs sign of unusual strange burning smell smells odour odor odours odors smoke sparks spark "
    "fire flames flame gas shock shocks electric electrical leak leaks arcing a the other hazard hazards heat "
    "sparking smoking".split()
)


_MODAL_BEFORE = re.compile(r"\b(?:might|could|may|will|would|can|sakt\w*|start|starts|begin)\b(?:\s+\w+){0,2}\s*$")
_HYPOTHETICAL_WORD = re.compile(r"\bhypothetical\w*|\bwhat\s+if\b")
# In a question, only a completed observation counts ("I saw smoke, is that normal?").
_OBSERVED_PAST = re.compile(
    r"\b(?:saw|seen|noticed|observed|smelled|smelt|felt|heard|detected|found|got|happened|occurred|came"
    r"|there\s+was|there\s+were|i\s+think\s+i)\b|\b(?:dekh|dikh)\w*|\bmehsoos\b|\blag\s+gay\w*|\bhua\b|\bhui\b"
)


def _observed(pattern: re.Pattern, clause: str) -> bool:
    """An un-negated observation that is not itself only a possibility ("might start emitting")."""
    for m in pattern.finditer(clause):
        if _is_negated(clause, m.start(), m.end()) or _MODAL_BEFORE.search(clause[:m.start()]):
            continue
        return True
    return False


def _only_worry(clause: str) -> bool:
    """A clause that only worries about the future: a worry marker and nothing observed."""
    if _HYPOTHETICAL_WORD.search(clause):
        return True
    if not _FUTURE_WORRY.search(clause):
        return False
    if _HABITUAL.search(clause) and not _STRONG_WORRY.search(clause):
        return False  # "smoke will come out whenever I start it" is a recurring report
    return not _observed(_OBSERVED, clause)


def _skips(text: str) -> Dict[str, object]:
    """Per-hazard filters for harmless uses, computed once per text (not once per clause)."""
    skips = {"fire": lambda clause, m: (m.group(0).startswith(("flame", "jal")) and bool(_FLAME_FAULT.search(clause)))
             or (m.group(0).startswith("jal") and bool(_BURNER.search(clause)))}
    if _IGNITER.search(text):
        skips["sparks"] = lambda clause, m: not _ELECTRICAL_PART.search(clause)
    return skips


# Text beyond this many characters is not analysed (keeps every request well under one second).
MAX_ANALYSED_CHARS = 200_000


def find_hazards(text: str) -> List[str]:
    found = []
    norm = _LOOKALIKES.sub(" harmless ", normalise((text or "")[:MAX_ANALYSED_CHARS]))
    clauses = split_clauses(norm)
    skips = _skips(norm)
    prev_negated_hazard = False  # the previous clause denied a hazard ("no fire")
    for i, clause in enumerate(clauses):
        tokens = clause.text.split()
        list_item = bool(tokens) and all(t.strip("'\"") in _LIST_WORDS for t in tokens)
        # Continues a denied list: "no fire, flames, or burning smell from the unit".
        continues_list = prev_negated_hazard and (list_item or tokens[:1] in (["or"], ["nor"]))
        if not continues_list and not _ANY_HAZARD.search(clause.text):
            prev_negated_hazard = False  # no hazard word: nothing to analyse in this clause
            continue
        prev_negated_hazard = continues_list or _denies_hazard(clause.text)
        if continues_list:
            continue
        if clause.is_question and not _observed(_OBSERVED_PAST, clause.text):
            continue  # a purely hypothetical question
        if _only_worry(clause.text):
            continue
        following = clauses[i + 1].text if i + 1 < len(clauses) else ""
        trailing = following if _TRAILING_NEGATION.match(following) else ""
        for name, pattern in HAZARD_PATTERNS.items():
            if name in found:
                continue
            if _present_matches(pattern, clause.text, trailing, skip=skips.get(name)):
                found.append(name)
    return found


def _denies_hazard(clause: str) -> bool:
    """True if the clause mentions a hazard term only in negated form."""
    hits = [m for p in HAZARD_PATTERNS.values() for m in p.finditer(clause)]
    return bool(hits) and all(_is_negated(clause, m.start(), m.end()) for m in hits)


# --- Contradictions -------------------------------------------------------------------------

_NEG_VERB = (r"(?:won'?t|will\s+not|wont|does(?:n'?t|\s+not)|doesnt|dont|don'?t|can'?t|cannot|not|isn'?t|is\s+not"
             r"|never|fail(?:s|ed)?\s+to|stopped)")

# Phrases that clearly describe a fault of each category. Kept specific on purpose.
FAULT_CUES: Dict[str, re.Pattern] = {
    "no_power": re.compile(
        r"\bno\s+power\b(?!\s+(?:loss|issue|problem|fault)s?)|\b(?:completely|totally|stone|just|is|unit|machine)\s+dead\b|\bdead\s+unit\b"
        r"|\b" + _NEG_VERB + r"\s+(?:turn|switch|power|start)(?:ing)?\s+(?:on|up)\b|\bnothing\s+happens\b"
        r"|\bno\s+(?:lights?|led|leds|indicator)\b|\bunresponsive\b|\b(?:won'?t|not)\s+power\s+up\b"
        r"|\bbilkul\s+(?:dead|band|mar\w*)\b|\bon\s+nahi\s+ho\w*|\blight\s+(?:bhi\s+)?nahi\s+jal\w*"
    ),
    "not_heating": re.compile(
        r"\bnot\s+heating\b|\b" + _NEG_VERB + r"\s+(?:heat|warm)(?:ing)?(?:\s+up)?\b|\bno\s+(?:hot\s+water|heat\w*)\b"
        r"|\b(?:water|oven|food|tap)\b[^.]{0,25}?\b(?:cold|lukewarm|ice\s+cold|freezing|cool)\b"
        r"|\bcold\s+water\s+only\b|\bnot\s+(?:getting\s+)?(?:hot|warm)\b|\bheat(?:ing)?\s+element\b"
        r"|\bnot\s+(?:producing|generating|giving)\s+(?:any\s+)?heat\b"
        r"|\bgaram\s+nahi\b|\bthand[ae]\s+(?:hi\s+)?(?:reh|rah)\w*"
    ),
    "not_cooling": re.compile(
        r"\bnot\s+cooling\b|\b" + _NEG_VERB + r"\s+cool(?:ing)?\b|\bnot\s+(?:getting\s+)?cold\b"
        r"|\b(?:hot|warm)\s+air\b|\b(?:fridge|freezer|refrigerator|compartments?|comps?)\b[^.]{0,20}?\bwarm\b"
        r"|\bno\s+cool\b|\b(?:isn'?t|isnt|not)\s+(?:keeping\s+(?:\w+\s+)?)?cold\b|\bcool\s+nahi\b|\bcold\s+air\s+fail\w*"
        r"|\b(?:ice|food)\s+(?:is\s+)?(?:melting|thawing|defrosting|spoil\w*)\b|\bno\s+cold\s+air\b"
        r"|\bthand\w*\s+nahi\b|\bgaram\s+hawa\b"
    ),
    "water_leak": re.compile(
        r"\bleak(?:s|ing|ed|y)?\b|\bpuddles?\b|\bpool(?:s|ing|ed)?\b|\bseep\w*|\bdrip\w*"
        r"|\bwater\b[^.]{0,40}?\b(?:floor|rug|carpet|ground)\b|\bpaani\s+(?:tapak|leak|nikal)\w*"
    ),
    "drainage_or_blockage": re.compile(
        r"\b" + _NEG_VERB + r"\s+drain(?:ing)?\b|\bno\s+drain(?:ing)?\b(?!\s+(?:issue|problem))|\bstanding\s+water\b|\bblock(?:ed|age)\b|\bclog\w*"
        r"|\bwater\s+(?:stays|remains|sitting|standing|stuck)\b|\bdrain\s+(?:line\s+|pipe\s+)?(?:is\s+)?(?:blocked|clogged)\b"
        r"|\bpaani\s+nahi\s+nikal\w*|\bpaani\s+(?:jam|khada)\w*"
    ),
    "noise_or_vibration": re.compile(
        r"\bnois(?:e|es|y)\b|\bloud\b|\brattl\w*|\bvibrat\w*|\bgrind\w*|\bsqueal\w*|\bbanging\b|\bknocking\b"
        r"|\bshak(?:e|es|ing)\b|\bthartharah\w*|\bawaaz\b|\bshor\b"
    ),
    "door_seal_or_latch": re.compile(
        r"\bdoor\b[^.]{0,30}?\b(?:" + _NEG_VERB + r"|isnt|is\s+not)\s+(?:close|shut|latch|lock|seal|stay\s+(?:closed|shut)|stick\w*\s+shut|click)\w*"
        r"|\blatch(?:ing)?\s+(?:issue|problem|fault)s?\b"
        r"|\bdoor\s+(?:is\s+)?(?:stuck|broken|jammed)\b|\bunlatch\w*"
        r"|\blatch\w*\s+(?:is\s+)?(?:broken|faulty|loose|stuck|fail\w*)\b"
        r"|\b(?:seal|gasket|sealing)\b[^.]{0,20}?\b(?:torn|ripped|broken|damaged|split|perished|loose|cracked|toot\w*)\b"
        r"|\b(?:torn|ripped|damaged|broken)\s+(?:door\s+|rubber\s+|frame\s+)?(?:seal|gasket)\b"
        r"|\b(?:darwaz\w*|door)\b[^.]{0,30}?\b(?:nahi|na)\s+(?:band|lock|lag)\w*|\b(?:darwaz\w*|door)\b[^.]{0,30}?\bband\s+nahi\b"
    ),
    "control_panel_or_display": re.compile(
        r"\bdisplay\b[^.]{0,20}?\b(?:blank|flicker\w*|garbled|dead|faulty|error|nothing)\b"
        r"|\bbuttons?\b[^.]{0,20}?\b(?:unresponsive|not\s+working|" + _NEG_VERB + r"\s+(?:work|respond))\b"
        r"|\btouch\s*(?:pad|panel|screen)\s+(?:is\s+)?(?:unresponsive|not\s+working)\b|\berror\s+code\b"
    ),
    "electrical_or_control_board": re.compile(
        r"\b(?:control|circuit|main|pcb)\s+board\b|\bpcb\b|\btrip\w*\s+(?:the\s+)?(?:home\s+)?(?:circuit\s+)?(?:breaker|fuse|rcd|mcb)\b"
        r"|\bwiring\s+(?:fault|damaged|burnt)\b|\bbreaker\b"
    ),
    "motor_or_drive": re.compile(
        r"\bmotor\b|\b(?:drum|fan)\b[^.]{0,25}?\b" + _NEG_VERB + r"\s+(?:turn|spin|rotate|move)\w*"
        r"|\bdrum\s+(?:is\s+)?stuck\b|\bnot\s+spinning\b|\b" + _NEG_VERB + r"\s+spin\b"
        r"|\b(?:drive\s+)?belt\b[^.]{0,15}?\b(?:broke|broken|snap\w*|slip\w*|toot\w*)\b|\bcompressor\b"
        r"|\bghoom\s+nahi\b|\bhums\b|\bhumm(?:s|ing)\b|\bhumming\b"
        r"|\b(?:a|the|low|loud|faint|constant|motor|electrical)\s+hum\b|\bhum(?:ming)?\s+(?:sound|noise)\b"
    ),
}

# One combined pattern, used only to skip clauses that contain no fault phrase at all.
_ANY_CUE = re.compile("|".join(f"(?:{p.pattern})" for p in FAULT_CUES.values()))

# Categories that commonly co-occur; text about one supports the other, never contradicts it.
_COMPATIBLE_GROUPS: Tuple[FrozenSet[str], ...] = (
    frozenset({"no_power", "electrical_or_control_board", "control_panel_or_display"}),
    frozenset({"water_leak", "drainage_or_blockage"}),
    frozenset({"water_leak", "door_seal_or_latch"}),
    frozenset({"motor_or_drive", "noise_or_vibration"}),
    frozenset({"not_cooling", "motor_or_drive"}),  # compressor / fan
    frozenset({"not_heating", "electrical_or_control_board"}),
    frozenset({"not_cooling", "electrical_or_control_board"}),
)
# Stated categories that are too broad to be contradicted.
_NEVER_CONTRADICTED = frozenset({"other", "installation_or_setup"})


def compatible(a: str, b: str) -> bool:
    return a == b or any(a in g and b in g for g in _COMPATIBLE_GROUPS)


def fault_cues(text: str) -> List[str]:
    """Fault categories described (not negated) anywhere in the text."""
    found = []
    for clause in split_clauses(normalise((text or "")[:MAX_ANALYSED_CHARS])):
        if not _ANY_CUE.search(clause.text):
            continue
        for category, pattern in FAULT_CUES.items():
            if category not in found and _present_matches(pattern, clause.text):
                found.append(category)
    return found


def find_contradiction(text: str, fault_category: str) -> Optional[str]:
    """Return the conflicting category the text describes, or None."""
    if fault_category in _NEVER_CONTRADICTED:
        return None
    cues = fault_cues(text)
    if any(compatible(fault_category, c) for c in cues):
        return None
    conflicting = [c for c in cues if not compatible(fault_category, c)]
    return conflicting[0] if conflicting else None


@dataclass(frozen=True)
class SymptomSignals:
    hazards: Tuple[str, ...]
    contradiction: Optional[str]


def analyze(text: str, fault_category: str) -> SymptomSignals:
    return SymptomSignals(tuple(find_hazards(text)), find_contradiction(text, fault_category))
