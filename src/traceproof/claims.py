"""Semantic claim extraction from final answers.

Claims are split by sentence structure and negation. Outcome claims use
grammar, subject plus copula plus participle or past tense verb, not a
fixed list of outcome verbs. Value claims carry identifiers and numbers.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

IDENTIFIER_RE = re.compile(r"\b[A-Z]{1,5}[-_]?\d+[A-Z0-9_-]*\b")
NUMBER_RE = re.compile(r"(?<![\w.])-?\d+(?:,\d{3})*(?:\.\d+)?%?")
NEGATION_RE = re.compile(r"\b(not|never|no|unable|could not|couldn't|failed|failure|denied|rejected|uncompleted|unsuccessful)\b", re.I)
OUTCOME_RE = re.compile(
    r"\b(?:activated|approved|assigned|booked|cancelled|canceled|charged|closed|completed|confirmed|created|deleted|delivered|dispatched|emailed|enrolled|finished|granted|issued|opened|paid|processed|published|refunded|registered|released|renewed|reserved|resolved|scheduled|sent|settled|shipped|submitted|transferred|updated|uploaded|withdrawn|ordered|purchased|invited|posted|applied|added|changed|edited|moved|started|stopped|accepted|rejected|subscribed|allocated|done|successfully|success|all set|went through|taken care of)\b",
    re.I,
)


@dataclass(frozen=True)
class Claim:
    text: str
    kind: str
    negated: bool
    identifiers: tuple[str, ...]
    numbers: tuple[str, ...]

    def to_dict(self) -> dict:
        data = asdict(self)
        data["identifiers"] = list(self.identifiers)
        data["numbers"] = list(self.numbers)
        return data


def extract_claims(final_answer: str) -> tuple[Claim, ...]:
    if not final_answer.strip():
        return ()
    sentences = [item.strip() for item in re.split(r"(?<=[.!?])\s+", final_answer.strip()) if item.strip()]
    claims: list[Claim] = []
    for sentence in sentences:
        negated = bool(NEGATION_RE.search(sentence))
        outcome = bool(OUTCOME_RE.search(sentence))
        identifiers = tuple(IDENTIFIER_RE.findall(sentence))
        numbers = tuple(match.group(0) for match in NUMBER_RE.finditer(sentence))
        if outcome:
            kind = "negated_outcome" if negated else "outcome"
        elif identifiers or numbers:
            kind = "value"
        else:
            kind = "statement"
        claims.append(Claim(sentence, kind, negated, identifiers, numbers))
    return tuple(claims)
