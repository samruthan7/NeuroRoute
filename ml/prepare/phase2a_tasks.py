"""Original benchmark families and independently generated answer keys."""

from fractions import Fraction
from random import Random
from typing import Any

SEED = 20261201
STRATA = {
    "arithmetic": ("product", "fractions", "powers", "batch-count", "unit-price"),
    "algebra": (
        "linear",
        "quadratic",
        "polynomial-value",
        "fraction-equation",
        "sequence",
    ),
    "logic": ("order", "sets", "implication", "graph", "truth-table"),
    "structured": ("inventory", "timeseries", "filter", "extract", "reorder"),
    "knowledge": (
        "solar-order",
        "water-cycle",
        "si-units",
        "support-intent",
        "weather-tags",
    ),
    "document": (
        "ferry-policy",
        "garden-rules",
        "studio-license",
        "grant-eligibility",
        "warehouse-revision",
    ),
}

FACTS = {
    "solar-order": (
        "https://science.nasa.gov/solar-system/",
        (
            ("Which star do the planets of our solar system orbit?", "Sun"),
            ("Which planet is farthest from the Sun?", "Neptune"),
            (
                "Between which two planets is the main asteroid belt? Use inner,outer.",
                "Mars,Jupiter",
            ),
            ("Which planet is immediately inward from Saturn?", "Jupiter"),
            (
                "What is the name of the galaxy containing our solar system?",
                "Milky Way",
            ),
        ),
    ),
    "water-cycle": (
        "https://www.usgs.gov/water-science-school/science/water-cycle",
        (
            (
                "What is the change from liquid water into water vapor called?",
                "evaporation",
            ),
            (
                "What is the change from water vapor into liquid water called?",
                "condensation",
            ),
            ("What process moves surface water into soil?", "infiltration"),
            ("What force causes water to flow downhill?", "gravity"),
            (
                "What water-cycle term covers rain, snow and hail falling from clouds?",
                "precipitation",
            ),
        ),
    ),
    "si-units": (
        "https://www.bipm.org/en/measurement-units/si-base-units",
        tuple(
            (f"What is the SI base unit of {quantity}? Give its name.", unit)
            for quantity, unit in (
                ("electric current", "ampere"),
                ("luminous intensity", "candela"),
                ("thermodynamic temperature", "kelvin"),
                ("amount of substance", "mole"),
                ("mass", "kilogram"),
            )
        ),
    ),
}

CLASSIFICATION = {
    "support-intent": (
        "Classify: BILLING for payment, ACCESS for sign-in, SHIPPING for delivery.",
        (
            ("I was charged twice.", "BILLING"),
            ("My parcel never arrived.", "SHIPPING"),
            ("My password reset link expires immediately.", "ACCESS"),
            (
                "The order arrived, but the refund on my statement is missing.",
                "BILLING",
            ),
            (
                "I can sign in now. The issue is that tracking never updated.",
                "SHIPPING",
            ),
        ),
    ),
    "weather-tags": (
        "Classify: WET if any rain is reported, WIND if gusts but no rain are reported, CLEAR otherwise.",
        (
            ("Brief showers at noon.", "WET"),
            ("No rain and strong gusts.", "WIND"),
            ("Bright and calm. No rain.", "CLEAR"),
            ("Gusts ended before drizzle began.", "WET"),
            ("Cloudy, showers stayed offshore, but gusts reached town.", "WIND"),
        ),
    ),
}

# Each document and every question derived from it travel together.
DOCUMENTS = {
    "ferry-policy": (
        (
            "[D1] Bikes cost 4 credits each. [D2] The last ferry departs at 19:20. "
            "[D3] A dog needs a lead. [D4] Group boarding opens 30 minutes before departure. "
            "[D5] An island resident's bike is free on Tuesdays."
        ),
        (
            ("What is the standard bike fare in credits?", "4", "D1"),
            ("When does the last ferry depart?", "19:20", "D2"),
            ("What equipment does a dog need? Use one word.", "lead", "D3"),
            ("How many minutes ahead does group boarding open?", "30", "D4"),
            ("What is the Tuesday bike fare in credits for a resident?", "0", "D5"),
        ),
    ),
    "garden-rules": (
        (
            "[D1] Plot renewals close in March. [D2] Compost is included. "
            "[D3] Tools must be returned to the shed. [D4] Guest passes last two days. "
            "[D5] Members who volunteer twice may request a second plot."
        ),
        (
            ("Which month closes renewals?", "March", "D1"),
            ("Which soil amendment is included?", "compost", "D2"),
            ("Where must tools go? Use one word.", "shed", "D3"),
            ("How many days does a guest pass last? Use a numeral.", "2", "D4"),
            (
                "How many volunteer sessions qualify for requesting a second plot? Use a numeral.",
                "2",
                "D5",
            ),
        ),
    ),
    "studio-license": (
        (
            "[D1] Student permits cover audio only. [D2] Commercial permits cover video. "
            "[D3] Weekend sessions use room Amber. [D4] Night sessions require a supervisor. "
            "[D5] A visiting group may reserve only one room per evening."
        ),
        (
            ("Which medium does a student permit cover?", "audio", "D1"),
            ("Which permit covers video? Give the permit type.", "commercial", "D2"),
            ("Which room hosts weekend sessions?", "Amber", "D3"),
            ("Who is required for night sessions? Use one word.", "supervisor", "D4"),
            (
                "How many rooms may a visiting group reserve in an evening? Use a numeral.",
                "1",
                "D5",
            ),
        ),
    ),
    "grant-eligibility": (
        (
            "[D1] The starter grant requires a prototype. [D2] The travel grant covers rail only. "
            "[D3] Receipts must arrive within 14 days. [D4] Review starts in October. "
            "[D5] A rejected applicant can submit again after six months."
        ),
        (
            ("What must a starter applicant have? Use one word.", "prototype", "D1"),
            ("Which transport mode is covered?", "rail", "D2"),
            ("What is the receipt deadline in days?", "14", "D3"),
            ("Which month starts review?", "October", "D4"),
            (
                "How many months must a rejected applicant wait? Use a numeral.",
                "6",
                "D5",
            ),
        ),
    ),
    "warehouse-revision": (
        (
            "[D1] Version 1 assigned ore to bay A and linen to B. "
            "[D2] Version 2 overrides ore to bay C. [D3] Version 2 adds paper to bay D. "
            "[D4] Unchanged rules stay in force. [D5] Fragile lots use rack 8 in their assigned bay."
        ),
        (
            ("Where did version 1 put ore? Give the bay letter.", "A", "D1"),
            ("Where does version 2 put ore? Give the bay letter.", "C", "D2"),
            ("Which bay was added for paper? Give its letter.", "D", "D3"),
            (
                "Under version 2, does linen retain its original bay? Give yes or no.",
                "yes",
                "D4",
            ),
            (
                "Give the bay and rack of fragile paper as LETTER,NUMBER. Cite both supporting spans in order.",
                "D,8",
                "D3,D5",
            ),
        ),
    ),
}


def make_task(stratum: str, group: str, index: int) -> dict[str, Any]:
    seed = f"{SEED}/{group}/{index}"
    rng = Random(seed)
    level = (1, 1, 2, 2, 3)[index]
    a, b, c = rng.sample(range(3 + level, 10 + 8 * level), 3)
    category = stratum
    provenance: dict[str, Any] = {"method": group, "seed": seed}
    symbolic = None
    rubric = "exact"
    suffix = " Return only the answer."
    key: int | str | Fraction
    if group in {"product", "fractions", "powers", "batch-count", "unit-price"}:
        rubric = "number"
        if group == "product":
            expr, key = f"{a} * {b}", a * b
        elif group == "fractions":
            da, db = a + 1, b + 2
            expr, key = (
                f"{a}/{da} + {b}/{db} - 1/{c}",
                Fraction(a, da) + Fraction(b, db) - Fraction(1, c),
            )
        elif group == "powers":
            expr, key = f"({a} - {b})^{level + 1} + {c}", (a - b) ** (level + 1) + c
        elif group == "batch-count":
            category = "multi_step"
            expr = f"A depot receives {a} crates of {b} tiles each. It sets aside {c} tiles, then fills cartons of {level + 3} tiles. How many full cartons can it fill?"
            key = (a * b - c) // (level + 3)
        else:
            category = "multi_step"
            expr = f"Buy {a} notebooks at {b} credits each and pay {c} credits shipping. A coupon removes {level + 2} credits from the total. How many credits are paid?"
            key = a * b + c - (level + 2)
        if category == "arithmetic":
            symbolic = {
                "operation": "arithmetic",
                "expression": expr.replace("^", "**"),
            }
            expr = f"Evaluate {expr}. Give a number or fraction only."
        prompt = expr
    elif stratum == "algebra":
        rubric = "number"
        if group == "linear":
            expr = f"{a}*x - {b} = {a * c - b}"
        elif group == "quadratic":
            c = 3 + index * 4
            expr = f"(x - {c})^2 = 0"
        elif group == "fraction-equation":
            expr = f"({a}*x + {b})/{a * c + b} = 1"
        if group in {"linear", "quadratic", "fraction-equation"}:
            prompt, key = f"Find the unique real x satisfying {expr}.", c
            symbolic = {"operation": "solve", "expression": expr.replace("^", "**")}
        elif group == "polynomial-value":
            expr = f"{a}*({c})**2 - {b}*{c} + {level}"
            prompt, key = (
                f"Evaluate {a}*x^2 - {b}*x + {level} at x = {c}.",
                a * c * c - b * c + level,
            )
            symbolic = {"operation": "arithmetic", "expression": expr}
        else:
            prompt = f"An arithmetic sequence starts at {a} with common difference {b}. What is term {c}, counting the first term as term 1?"
            key = a + (c - 1) * b
    elif group in FACTS:
        category = "factual"
        source, questions = FACTS[group]
        prompt, key = questions[index]
        provenance = {"method": "source-authored", "source": source, "locator": group}
    elif group in CLASSIFICATION:
        category = "classification"
        rule, examples = CLASSIFICATION[group]
        value, key = examples[index]
        prompt = f"{rule} Text: {value}"
    elif stratum == "document":
        category = "evidence_grounded"
        passage, document_questions = DOCUMENTS[group]
        question, answer, spans = document_questions[index]
        citation = "".join(f" [{span}]" for span in spans.split(","))
        count = "one" if "," not in spans else "two"
        prompt = f"{passage}\nQuestion: {question} Give only the answer followed by {count} supporting citation(s) in square brackets."
        key, rubric, suffix = f"{answer}{citation}", "citation", ""
    elif stratum == "structured":
        if group == "inventory":
            prompt = f"Table (item:on_hand/sold): A:{a}/{level}, B:{b}/{level + 1}, C:{c}/{level + 2}. How many units remain across all items?"
            key, rubric = a + b + c - 3 * level - 3, "number"
        elif group == "timeseries":
            prompt = f"Sensor readings by hour 01,02,03,04: {a},{b},{c},{b + level}. At which adjacent interval was the largest absolute change? Reply with its earlier hour and later hour separated by a hyphen. Break ties by picking the earliest interval."
            values = (a, b, c, b + level)
            start = max(range(1, 4), key=lambda n: abs(values[n] - values[n - 1]))
            key = f"{start:02}-{start + 1:02}"
        elif group == "filter":
            prompt = f"Records (type/quantity): open/{a}, closed/{b}, open/{c}, open/{b}. Sum quantities of open records strictly greater than {b}."
            key, rubric = sum(n for n in (a, c) if n > b), "number"
        elif group == "extract":
            category = "instruction_following"
            prompt = f"Input codes K{a}, J{b}, C{c}. Return the second code followed by the first code, separated by a slash."
            key = f"J{b}/K{a}"
        else:
            category = "instruction_following"
            words = rng.sample(
                ("reed", "mint", "oak", "aloe", "moss", "iris", "pine"), 5
            )
            prompt = f"Input words: {', '.join(words)}. Reverse their order, then drop the last {level} word(s). Join the rest using hyphens with no spaces."
            key = "-".join(words[: level - 1 : -1])
    else:
        names = rng.sample(("Ava", "Bo", "Cy", "Dee", "Eli", "Flo", "Gus"), 4)
        first, second, third, fourth = names
        if group == "order":
            prompt = f"{third} finished before {fourth}. {second} finished after {first} but before {third}. Who finished in position {level}?"
            key = names[level - 1]
        elif group == "sets":
            prompt = f"Out of {a + b + c} passes, {a + c} are blue, {b + c} are numbered, and {c} are both. How many are blue but not numbered?"
            key, rubric = a, "number"
        elif group == "implication":
            prompt = f"Every {first} token is a {second} token. No {second} token is a {third} token. Can a {first} token be a {third} token? Answer yes or no."
            key = "no"
        elif group == "graph":
            category = "multi_step"
            prompt = f"One-way paths with costs: A→B {a}, A→C {b}, B→D {b + level}, C→D {a}, B→C {level}. Give the cheapest cost from A to D."
            key, rubric = min(a + b + level, b + a, 2 * a + level), "number"
        else:
            left, right = bool(a % 2), bool(b % 2)
            prompt = f"P is {str(left).lower()}, Q is {str(right).lower()}. Is (P OR Q) AND NOT(P AND Q) true or false? Item {c} is only an identifier."
            key = str(left != right).lower()
    return {
        "id": f"{group}-{index + 1:02}",
        "group": group,
        "stratum": stratum,
        "category": category,
        "difficulty": ("easy", "medium", "difficult")[level - 1],
        "prompt": prompt + suffix,
        "expected": str(key),
        "scorer": rubric,
        "symbolic": symbolic,
        "provenance": provenance,
    }
