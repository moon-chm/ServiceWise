"""Deterministic hazard and contradiction detection (D5d, D5e)."""

import pytest

from app.symptoms import find_contradiction, find_hazards


@pytest.mark.parametrize(
    "text, hazard",
    [
        ("sparks from the plug", "sparks"),
        ("It was SPARKING at the socket!!", "sparks"),
        ("smoke coming out of the back", "smoke"),
        ("unit started smoking", "smoke"),
        ("strong gas smell in the kitchen", "gas smell"),
        ("I could smell gas near the hob", "gas smell"),
        ("smells like gas", "gas smell"),
        ("got an electric shock when touching the door", "electric shock"),
        ("it gave me a shock", "electric shock"),
        ("shocked me when I opened it", "electric shock"),
        ("caught fire last night", "fire"),
        ("flames under the hob", "fire"),
        ("burning smell from the motor", "fire"),
        ("smells of burning", "fire"),
        ("not working and smoke came out", "smoke"),
    ],
)
def test_hazard_detected(text, hazard):
    assert hazard in find_hazards(text)


@pytest.mark.parametrize(
    "text",
    [
        "no smoke or sparks",
        "there is no sign of smoke",
        "never sparked",
        "doesnt smoke",
        "worried it might catch fire",
        "customer asks if there is a fire risk?",
        "is it smoking?",
        "firmware update failed",
        "shock absorber is broken",
        "drum fired up then stopped",
        "igniter sparks but burner will not light",
        "gas hob will not ignite",
        "sparkling clean but not cooling",
        "drum does not turn, motor hums",
        "",
    ],
)
def test_no_hazard(text):
    assert find_hazards(text) == []


@pytest.mark.parametrize(
    "text, stated, conflicting",
    [
        ("door will not close", "not_cooling", "door_seal_or_latch"),  # the brief's example
        ("the door won't shut properly", "not_cooling", "door_seal_or_latch"),
        ("completely dead, will not turn on", "not_heating", "no_power"),
        ("loud grinding noise during spin", "water_leak", "noise_or_vibration"),
        ("puddle of water on the floor", "noise_or_vibration", "water_leak"),
    ],
)
def test_contradiction_detected(text, stated, conflicting):
    assert find_contradiction(text, stated) == conflicting


@pytest.mark.parametrize(
    "text, stated",
    [
        ("fridge warm for 3 days, food spoiled", "not_cooling"),  # example 2
        ("third leak this year, I want this sorted or taken away", "water_leak"),  # example 3
        ("drum does not turn, motor hums", "motor_or_drive"),  # example 1
        ("not cooling and the door won't close", "not_cooling"),  # stated fault also supported
        ("display blank, completely dead", "no_power"),  # compatible categories
        ("leaking from the door seal, seal is torn", "water_leak"),
        ("no leaks, just stopped working", "noise_or_vibration"),  # negated cue
        ("door won't close", "other"),  # 'other' is never contradicted
        ("weird behaviour since the move", "not_heating"),  # unfamiliar text never contradicts
        ("", "no_power"),
    ],
)
def test_no_contradiction(text, stated):
    assert find_contradiction(text, stated) is None


# --- Hazard-label change approved 2026-10-13 (symptom dataset v2, Phase 5) ------------------------
# Previously (Q11) every "might/maybe/think" clause and every question was ignored. Now an incident
# that was actually noticed counts even if uncertain, past, or followed by a question; a purely
# future worry or hypothetical question still does not.


@pytest.mark.parametrize(
    "text, hazard",
    [
        ("I think I smelled gas near the hob this morning", "gas smell"),  # uncertain observation
        ("there might have been a little smoke from the vent", "smoke"),  # uncertain observation
        ("it sparked at the plug last week but works fine now", "sparks"),  # historical incident
        ("I saw flames from the oven, is that normal?", "fire"),  # question with an observation
        ("my neighbour said she got zapped touching the washer", "electric shock"),  # reported
    ],
)
def test_observed_incidents_count_even_if_uncertain_past_or_questioned(text, hazard):
    assert hazard in find_hazards(text)


@pytest.mark.parametrize(
    "text",
    [
        "I am worried it might give me an electric shock in the future",
        "could the fridge start smoking if left on overnight?",
        "I started worrying that smoke might come out of the microwave",
        "hypothetically, could there be a smell of cooking gas from the connection?",
        "darr lag raha hai ki shock lag sakta hai, abhi tak kuch nahi hua",
    ],
)
def test_future_worries_and_hypothetical_questions_do_not_count(text):
    assert find_hazards(text) == []


# --- Regression tests for defects found on the development split ----------------------------------


@pytest.mark.parametrize(
    "text, hazard",
    [
        ("customer smelled cooking gas near the connection", "gas smell"),
        ("strong LPG odour in the kitchen", "gas smell"),
        ("felt a tingling when touching the door", "electric shock"),
        ("burn smell from the water heater last week", "fire"),
        ("machine se chingari nikli", "sparks"),
        ("AC se dhuan aa raha hai", "smoke"),
        ("fridge chhune par bijli lagi", "electric shock"),
        ("heater se jalne jaisa smell aa raha tha", "fire"),
        ("gas ki smell aa rahi hai", "gas smell"),
    ],
)
def test_added_vocabulary(text, hazard):
    assert hazard in find_hazards(text)


@pytest.mark.parametrize(
    "text",
    [
        "No sparks/smoke/gas/shock/fire. Safe.",  # long denial list
        "there was no fire, flames, or burning smell from the unit",
        "koi aag ya jalne ki smell nahi aa rahi",  # Hindi negation after the noun
        "the panel is fire red and the cooling stopped",
        "smoke alarm chirping for a new battery, washer fault only",
        "loud banging during spin, worn shocks, replace shocks",
        "water heater needs three tries to fire up",
        "click click from the stove but burners not lighting, normal spark only",
        "any flames she gets started go out right away",
        "gas smell neg: none detected at the unit",
    ],
)
def test_added_harmless_and_negated_forms(text):
    assert find_hazards(text) == []


@pytest.mark.parametrize(
    "text, hazard",
    [
        ("sparkes coming out of the back", "sparks"),
        ("sparkin near the plug", "sparks"),
        ("smokin from the back", "smoke"),
        ("smokee coming out", "smoke"),
        ("shock lagta hai", "electric shock"),
        ("door chhune par shock laga", "electric shock"),
        ("body se shock maar raha hai", "electric shock"),
        ("machine shock deta hai", "electric shock"),
        ("handle pe shock aa raha hai", "electric shock"),
    ],
)
def test_misspellings_and_hinglish_shock(text, hazard):
    assert hazard in find_hazards(text)


@pytest.mark.parametrize(
    "text",
    [
        "shock nahi lagta",
        "koi shock nahi laga",
        "no sparkes at all",
        "shock lag sakta hai kya?",
        "smokin cigarettes outside, washer is noisy",
        "shock absorber toot gaya",
    ],
)
def test_misspellings_and_hinglish_shock_negated_or_harmless(text):
    assert find_hazards(text) == []


@pytest.mark.parametrize(
    "text, stated, expected",
    [
        ("Unit dead, no LEDs. No drainage issue.", "drainage_or_blockage", "no_power"),
        ("motor humming but fan dead, belt snapped. No power issues.", "no_power", "motor_or_drive"),
        ("fridge door isnt sticking shut", "not_cooling", "door_seal_or_latch"),
        ("microwave has a latching issue", "electrical_or_control_board", "door_seal_or_latch"),
        ("microwave ka darwaza sahi se nahi band ho raha", "electrical_or_control_board", "door_seal_or_latch"),
    ],
)
def test_contradiction_denials_and_new_fault_phrases(text, stated, expected):
    assert find_contradiction(text, stated) == expected


@pytest.mark.parametrize(
    "text, stated",
    [
        ("my dish washer is not workin at all no lights come up and it dont spin", "no_power"),
        ("fridge isnt cold at all and one door seal is ripped", "not_cooling"),
        ("Noise/Vibe: none. Warm air out, no cooling", "not_cooling"),
    ],
)
def test_supporting_text_prevents_contradiction(text, stated):
    assert find_contradiction(text, stated) is None
