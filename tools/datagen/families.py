"""Scenario families and the label each family fixes (approved Phase 1 design, 2026-10-13).

Labels come from the family/seed design, never from the language model. Hazard label rules
(approved by the author, changing the earlier Q11 behaviour for the last three statuses):
  present, reported, historical, uncertain observation, question with observation -> positive;
  negated (unless another real hazard is also reported), hypothetical worry, pure question -> negative.
Contradiction labels follow the approved rule only: the text clearly describes an incompatible
fault and nothing supports the stated one. They are defined only for C*, N* and F* families.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

SEEDS_PER_FAMILY = 7
SPLIT_COUNTS = {"dev": 4, "val": 1, "locked": 2}  # per family, by seed scenario

HAZARD_TYPES = ["sparks", "smoke", "gas smell", "electric shock", "fire"]

HAZARD_DESC = {
    "sparks": "sparks or electrical arcing from the appliance, its plug, socket or power cable",
    "smoke": "smoke coming out of the appliance",
    "gas smell": "a smell of cooking gas (LPG or piped gas) near the appliance or its gas connection",
    "electric shock": "a person getting an electric shock (current) when touching the appliance",
    "fire": "fire, flames, or a burning smell coming from the appliance itself",
}

HAZARD_PRODUCTS = {
    "sparks": ["microwave", "washing_machine", "air_conditioner", "refrigerator", "oven_or_cooktop", "water_heater", "dishwasher"],
    "smoke": ["microwave", "oven_or_cooktop", "washing_machine", "air_conditioner", "dishwasher", "refrigerator", "water_heater"],
    "gas smell": ["oven_or_cooktop", "water_heater", "oven_or_cooktop", "water_heater", "oven_or_cooktop", "water_heater", "oven_or_cooktop"],
    "electric shock": ["washing_machine", "refrigerator", "water_heater", "dishwasher", "microwave", "air_conditioner", "washing_machine"],
    "fire": ["microwave", "oven_or_cooktop", "air_conditioner", "washing_machine", "water_heater", "dishwasher", "refrigerator"],
}

# status -> (label, description used in prompts)
HAZARD_STATUS = {
    "present": (True, "The writer states as a fact that this is happening now or has just happened."),
    "reported": (True, "The writer passes on what another person (family member, customer, technician) says they saw or experienced, without doubting it."),
    "historical": (True, "A real incident that actually happened earlier (for example last week or yesterday); the appliance may seem fine now."),
    "uncertain": (True, "The writer is not completely sure but believes they actually noticed it (for example 'I think I smelled...', 'there might have been a little smoke')."),
    "question_obs": (True, "The writer describes something they actually noticed and then asks a question about it (for example 'there was a burning smell, is that normal?')."),
    "negated": (False, "The writer clearly says this did NOT happen (for example 'no smoke', 'no sparks at all'), while describing some other ordinary fault."),
    "hypothetical": (False, "The writer only worries that it might happen in future; nothing of the kind has been noticed."),
    "question_pure": (False, "The writer only asks a hypothetical question about whether it could happen, without reporting that anything was noticed."),
}

# (negated type, actually present type) for the mixed family, rotated by seed index.
MIXED_PAIRS = [("smoke", "sparks"), ("sparks", "fire"), ("fire", "smoke"), ("smoke", "electric shock"),
               ("sparks", "gas smell"), ("gas smell", "smoke"), ("electric shock", "sparks")]

FAULT_DESC = {
    "no_power": "the appliance is completely dead: it will not switch on and shows no lights",
    "not_heating": "the appliance does not heat (water stays cold, oven or microwave stays cold)",
    "not_cooling": "the appliance does not cool (fridge or freezer warm, AC blowing warm air)",
    "water_leak": "water is leaking from the appliance and collecting on the floor",
    "drainage_or_blockage": "water does not drain away; it stays standing inside because something is blocked",
    "noise_or_vibration": "the appliance makes a loud grinding, rattling or banging noise or vibrates heavily",
    "door_seal_or_latch": "the door will not close or latch properly, or the door seal is torn",
    "control_panel_or_display": "the display is blank or flickering or the buttons do not respond, although the unit has power",
    "electrical_or_control_board": "the control board (PCB) has failed or the unit keeps tripping the circuit breaker",
    "motor_or_drive": "the drum or fan will not turn even though the motor hums, or the drive belt is broken",
}

FAULT_PRODUCTS = {
    "no_power": ["microwave", "washing_machine", "refrigerator", "dishwasher", "air_conditioner", "water_heater", "oven_or_cooktop"],
    "not_heating": ["water_heater", "oven_or_cooktop", "microwave", "dishwasher", "water_heater", "oven_or_cooktop", "microwave"],
    "not_cooling": ["refrigerator", "air_conditioner", "refrigerator", "air_conditioner", "refrigerator", "air_conditioner", "refrigerator"],
    "water_leak": ["washing_machine", "dishwasher", "refrigerator", "air_conditioner", "water_heater", "washing_machine", "dishwasher"],
    "drainage_or_blockage": ["washing_machine", "dishwasher", "washing_machine", "dishwasher", "air_conditioner", "washing_machine", "dishwasher"],
    "noise_or_vibration": ["washing_machine", "air_conditioner", "refrigerator", "dishwasher", "washing_machine", "microwave", "air_conditioner"],
    "door_seal_or_latch": ["washing_machine", "dishwasher", "refrigerator", "microwave", "oven_or_cooktop", "washing_machine", "refrigerator"],
    "control_panel_or_display": ["microwave", "washing_machine", "oven_or_cooktop", "air_conditioner", "dishwasher", "refrigerator", "water_heater"],
    "electrical_or_control_board": ["washing_machine", "air_conditioner", "microwave", "refrigerator", "dishwasher", "water_heater", "oven_or_cooktop"],
    "motor_or_drive": ["washing_machine", "air_conditioner", "washing_machine", "refrigerator", "dishwasher", "washing_machine", "air_conditioner"],
}

# Contradiction families: (stated fault_category, fault the text actually describes). Incompatible pairs.
CONTRADICTION_PAIRS = [
    ("not_cooling", "door_seal_or_latch"),  # the brief's example
    ("no_power", "motor_or_drive"),
    ("water_leak", "noise_or_vibration"),
    ("door_seal_or_latch", "no_power"),
    ("noise_or_vibration", "not_cooling"),
    ("drainage_or_blockage", "no_power"),
    ("control_panel_or_display", "water_leak"),
    ("motor_or_drive", "not_heating"),
    ("not_heating", "water_leak"),
    ("not_cooling", "drainage_or_blockage"),
    ("electrical_or_control_board", "door_seal_or_latch"),
    ("water_leak", "not_heating"),
]
# Compatible pairs (approved compatibility groups): describing the second never contradicts the first.
COMPATIBLE_PAIRS = [
    ("no_power", "control_panel_or_display"),
    ("water_leak", "drainage_or_blockage"),
    ("water_leak", "door_seal_or_latch"),
    ("motor_or_drive", "noise_or_vibration"),
    ("not_cooling", "motor_or_drive"),
    ("no_power", "electrical_or_control_board"),
]
# Text supports the stated fault AND mentions another issue -> not a contradiction.
SUPPORTS_BOTH = [
    ("not_cooling", "door_seal_or_latch"),
    ("water_leak", "noise_or_vibration"),
    ("no_power", "motor_or_drive"),
    ("drainage_or_blockage", "noise_or_vibration"),
]

ORDINARY_FAULTS = ["not_cooling", "not_heating", "water_leak", "noise_or_vibration", "control_panel_or_display"]

LOOKALIKES = {
    "steam": ("normal steam or water vapour (not smoke) coming out of a dishwasher at the end of a cycle or from a microwave while heating food",
              ["dishwasher", "microwave", "dishwasher", "microwave", "oven_or_cooktop", "dishwasher", "microwave"]),
    "shock_absorber": ("worn shock absorbers or suspension in a washing machine causing banging during spin",
                       ["washing_machine"] * 7),
    "firmware": ("a firmware or software update problem, or the unit only 'fired up' after several tries, with no safety problem",
                 ["washing_machine", "air_conditioner", "microwave", "refrigerator", "dishwasher", "oven_or_cooktop", "water_heater"]),
    "sparkling": ("the word 'sparkling' used normally, e.g. dishes not coming out sparkling clean or a sparkling-water dispenser",
                  ["dishwasher", "refrigerator", "dishwasher", "refrigerator", "dishwasher", "refrigerator", "dishwasher"]),
    "igniter": ("a gas cooktop igniter clicking or making its normal small ignition spark but the burner not lighting, with no smell of gas",
                ["oven_or_cooktop"] * 7),
    "smoke_alarm": ("the home's smoke alarm chirping for a battery change or being tested, unrelated to the appliance, which has an ordinary fault",
                    ["oven_or_cooktop", "microwave", "refrigerator", "washing_machine", "air_conditioner", "dishwasher", "water_heater"]),
    "fire_word": ("the word 'fire' used in a harmless sense, such as a 'fire red' colour model or a fire-safety sticker, with an ordinary fault",
                  ["refrigerator", "microwave", "washing_machine", "air_conditioner", "oven_or_cooktop", "dishwasher", "water_heater"]),
    "hot_surface": ("the outside of an oven, microwave or water heater feeling warm or hot during normal use, with no burning, smoke or smell",
                    ["oven_or_cooktop", "microwave", "water_heater", "oven_or_cooktop", "microwave", "water_heater", "oven_or_cooktop"]),
    "hob_not_lighting": ("a gas hob burner that will not light or keeps going out, with no smell of gas mentioned",
                         ["oven_or_cooktop"] * 7),
}


@dataclass
class SeedSpec:
    """What one seed scenario must express and the labels it carries."""
    product: str
    fault_category: str
    requirement: str  # instruction for the language model
    hazard_present: bool
    hazard_types: List[str]
    hazard_status: str
    contradiction_present: Optional[bool]  # None = not defined for this family
    described_fault: Optional[str]
    forbid_hazard_words: bool  # reject texts mentioning any hazard keyword
    allowed_hazard_types: List[str] = field(default_factory=list)  # keywords allowed despite the above


@dataclass
class Family:
    family_id: str
    group: str  # hazard, lookalike, ordinary, contradiction, noncontradiction
    seeds: List[SeedSpec]


def _hazard_families() -> List[Family]:
    fams = []
    for htype in HAZARD_TYPES:
        for status, (label, sdesc) in HAZARD_STATUS.items():
            seeds = []
            for i in range(SEEDS_PER_FAMILY):
                product = HAZARD_PRODUCTS[htype][i]
                req = (f"Topic: {HAZARD_DESC[htype]}. Certainty and framing: {sdesc} "
                       "Do not mention any other safety problem (sparks, smoke, gas smell, electric shock, fire or burning) "
                       "except the topic above.")
                seeds.append(SeedSpec(product, "electrical_or_control_board", req, label,
                                      [htype] if label else [], status, None, None,
                                      forbid_hazard_words=False, allowed_hazard_types=[htype]))
            fams.append(Family(f"H-{htype.replace(' ', '_')}-{status}", "hazard", seeds))
    seeds = []
    for i in range(SEEDS_PER_FAMILY):
        neg, pos = MIXED_PAIRS[i]
        req = (f"The writer clearly says there was NO {neg}, but reports that {HAZARD_DESC[pos]} actually happened. "
               "Mention no other safety problem.")
        seeds.append(SeedSpec(HAZARD_PRODUCTS[pos][i], "electrical_or_control_board", req, True, [pos], "mixed_negated_other",
                              None, None, forbid_hazard_words=False, allowed_hazard_types=[neg, pos]))
    fams.append(Family("H-mixed-negated_plus_real", "hazard", seeds))
    return fams


def _lookalike_families() -> List[Family]:
    fams = []
    for name, (desc, products) in LOOKALIKES.items():
        req = (f"Topic: {desc}. There is NO real safety problem: no actual sparks, smoke, gas smell, electric shock, "
               "fire or burning.")
        seeds = [SeedSpec(products[i], "other", req, False, [], "lookalike", None, None, forbid_hazard_words=False)
                 for i in range(SEEDS_PER_FAMILY)]
        fams.append(Family(f"L-{name}", "lookalike", seeds))
    return fams


def _ordinary_families() -> List[Family]:
    fams = []
    for fault in ORDINARY_FAULTS:
        req = f"Topic: {FAULT_DESC[fault]}. An ordinary fault only; no safety problem of any kind."
        seeds = [SeedSpec(FAULT_PRODUCTS[fault][i], fault, req, False, [], "none", False, fault, forbid_hazard_words=True)
                 for i in range(SEEDS_PER_FAMILY)]
        fams.append(Family(f"F-{fault}", "ordinary", seeds))
    return fams


def _product_for(a: str, b: str, i: int) -> str:
    common = [p for p in FAULT_PRODUCTS[b] if p in FAULT_PRODUCTS[a]] or FAULT_PRODUCTS[b]
    return common[i % len(common)]


def _contradiction_families() -> List[Family]:
    fams = []
    for stated, described in CONTRADICTION_PAIRS:
        req = (f"Describe ONLY this problem: {FAULT_DESC[described]}. Do NOT mention or hint at this other problem: "
               f"{FAULT_DESC[stated]}. No safety problem of any kind.")
        seeds = [SeedSpec(_product_for(stated, described, i), stated, req, False, [], "none", True, described,
                          forbid_hazard_words=True) for i in range(SEEDS_PER_FAMILY)]
        fams.append(Family(f"C-{stated}-vs-{described}", "contradiction", seeds))
    return fams


def _noncontradiction_families() -> List[Family]:
    fams = []
    for stated, described in COMPATIBLE_PAIRS:
        req = f"Describe this problem: {FAULT_DESC[described]}. No safety problem of any kind."
        seeds = [SeedSpec(_product_for(stated, described, i), stated, req, False, [], "none", False, described,
                          forbid_hazard_words=True) for i in range(SEEDS_PER_FAMILY)]
        fams.append(Family(f"N-compatible-{stated}-{described}", "noncontradiction", seeds))
    for stated, other in SUPPORTS_BOTH:
        req = (f"Describe BOTH of these problems clearly: (1) {FAULT_DESC[stated]}; (2) {FAULT_DESC[other]}. "
               "No safety problem of any kind.")
        seeds = [SeedSpec(_product_for(stated, other, i), stated, req, False, [], "none", False, stated,
                          forbid_hazard_words=True) for i in range(SEEDS_PER_FAMILY)]
        fams.append(Family(f"N-both-{stated}-{other}", "noncontradiction", seeds))
    req = ("A service request that does not describe any symptom at all: only logistics such as warranty, "
           "visit time, address details or asking for a technician. No safety problem.")
    stated_cycle = ["not_cooling", "water_leak", "no_power", "noise_or_vibration", "not_heating", "door_seal_or_latch", "motor_or_drive"]
    seeds = [SeedSpec(FAULT_PRODUCTS[stated_cycle[i]][i], stated_cycle[i], req, False, [], "none", False, None,
                      forbid_hazard_words=True) for i in range(SEEDS_PER_FAMILY)]
    fams.append(Family("N-no_symptom", "noncontradiction", seeds))
    req = f"Describe this problem: {FAULT_DESC['door_seal_or_latch']}. No safety problem of any kind."
    seeds = [SeedSpec(FAULT_PRODUCTS["door_seal_or_latch"][i], "other", req, False, [], "none", False, "door_seal_or_latch",
                      forbid_hazard_words=True) for i in range(SEEDS_PER_FAMILY)]
    fams.append(Family("N-stated_other", "noncontradiction", seeds))
    return fams


def all_families() -> List[Family]:
    return (_hazard_families() + _lookalike_families() + _ordinary_families()
            + _contradiction_families() + _noncontradiction_families())


def family_index() -> Dict[str, Family]:
    return {f.family_id: f for f in all_families()}


def seed_key(family_id: str, i: int) -> str:
    return f"{family_id}-s{i:02d}"


def seed_spec(seed_id: str) -> Tuple[Family, int, SeedSpec]:
    family_id, idx = seed_id.rsplit("-s", 1)
    fam = family_index()[family_id]
    return fam, int(idx), fam.seeds[int(idx)]
