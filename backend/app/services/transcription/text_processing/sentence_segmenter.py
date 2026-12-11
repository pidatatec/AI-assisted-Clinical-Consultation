import re
from dataclasses import dataclass


_TELUGU_SUBJECT = (
    r"నాకు|మీకు|మాకు|మనకు|ఆయనకు|ఆమెకు|వారికి|ఇది|అది|"
    r"నాకు|మీరు|నేను"
)
_TELUGU_COMPLETED_CLAUSE = re.compile(
    r"(?:ఉంది|ఉన్నాయి|ఉన్నాను|ఉన్నాడు|ఉన్నది|కాదు|అయ్యింది|"
    r"అవుతోంది|చేస్తున్నాను|వస్తోంది|పోయింది)$"
)
_BOUNDARY_TOKEN = re.compile(r"(?<=[.!?।])\s+|\n+")
_MIXED_SUBJECT_BOUNDARY = re.compile(
    rf"\s+(?=(?:{_TELUGU_SUBJECT})(?=\s|$))"
)
_ENGLISH_SUBJECT_BOUNDARY = re.compile(
    r"\s+(?=(?:I|you|he|she|we|they)\b)", re.IGNORECASE
)
_ENGLISH_COMPLETED_CLAUSE = re.compile(
    r"\b(?:am|is|are|was|were|have|has|had|feel|feels|felt|"
    r"started|began|noticed|experiencing|getting|having)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Sentence:
    start: int
    end: int
    text: str


def _is_decimal_or_abbreviation(text: str, position: int) -> bool:
    if text[position] != ".":
        return False
    if position > 0 and position + 1 < len(text):
        if text[position - 1].isdigit() and text[position + 1].isdigit():
            return True
    preceding = text[:position].rsplit(None, 1)[-1].casefold()
    return preceding in {"dr.", "mr.", "mrs.", "ms.", "mg.", "ml."}


def _explicit_boundaries(text: str) -> list[int]:
    boundaries = []
    for match in _BOUNDARY_TOKEN.finditer(text):
        position = match.start()
        if position and text[position - 1] == "." and _is_decimal_or_abbreviation(
            text, position - 1
        ):
            continue
        boundaries.append(position)
    return boundaries


def _heuristic_boundaries(text: str) -> list[int]:
    boundaries = []
    for pattern in (_MIXED_SUBJECT_BOUNDARY, _ENGLISH_SUBJECT_BOUNDARY):
        for match in pattern.finditer(text):
            position = match.start()
            previous = text[:position].rstrip()
            following = text[match.end():]
            if len(previous.split()) < 3 or not following.strip():
                continue
            last_word = previous.split()[-1].rstrip(".,!?।").casefold()
            if _TELUGU_COMPLETED_CLAUSE.search(last_word):
                boundaries.append(position)
            elif pattern is _MIXED_SUBJECT_BOUNDARY and _ENGLISH_COMPLETED_CLAUSE.search(
                previous
            ):
                boundaries.append(position)
            elif pattern is _MIXED_SUBJECT_BOUNDARY and any(
                "\u0c00" <= character <= "\u0c7f" for character in previous
            ):
                boundaries.append(position)
            elif pattern is _ENGLISH_SUBJECT_BOUNDARY and not any(
                "\u0c00" <= character <= "\u0c7f" for character in previous
            ):
                boundaries.append(position)
    return boundaries


def segment_sentences(text: str) -> list[Sentence]:
    if not text.strip():
        return []
    split_points = sorted(set(_explicit_boundaries(text) + _heuristic_boundaries(text)))
    sentences = []
    start = 0
    for point in split_points:
        fragment = text[start:point]
        left_trimmed = fragment.rstrip()
        if left_trimmed:
            end = start + len(left_trimmed)
            sentences.append(Sentence(start, end, left_trimmed))
        start = point
        while start < len(text) and text[start].isspace():
            start += 1
    fragment = text[start:]
    right_trimmed = fragment.strip()
    if right_trimmed:
        offset = len(fragment) - len(fragment.lstrip())
        sentence_start = start + offset
        sentences.append(
            Sentence(sentence_start, sentence_start + len(right_trimmed), right_trimmed)
        )
    return sentences
