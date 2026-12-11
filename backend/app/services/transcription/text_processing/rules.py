import re


_ENGLISH_SYMPTOMS = (
    "fever", "cough", "headache", "nausea", "vomiting", "fatigue", "body pains"
)
_TELUGU_SYMPTOMS = ("జ్వరం", "దగ్గు", "తలనొప్పి", "వాంతులు", "నొప్పి")
_ENGLISH_LIST = re.compile(
    r"\b(" + "|".join(re.escape(word) for word in _ENGLISH_SYMPTOMS) + r")"
    r"\s+(" + "|".join(re.escape(word) for word in _ENGLISH_SYMPTOMS) + r")"
    r"(?=\s|$)",
    re.IGNORECASE,
)
_TELUGU_LIST = re.compile(
    r"(" + "|".join(_TELUGU_SYMPTOMS) + r")\s+(" + "|".join(_TELUGU_SYMPTOMS) + r")"
    r"(?=\s|$)"
)
_ENGLISH_CONJOINED_LIST = re.compile(
    r"\b(" + "|".join(re.escape(word) for word in _ENGLISH_SYMPTOMS[:3]) + r")"
    r",?\s+and\s+(" + "|".join(re.escape(word) for word in _ENGLISH_SYMPTOMS[:3]) + r")"
    r"\s+and\s+(" + "|".join(re.escape(word) for word in _ENGLISH_SYMPTOMS[:3]) + r")\b",
    re.IGNORECASE,
)
_ENGLISH_INCOMPLETE_ENDINGS = {
    "and", "or", "but", "with", "because", "to", "of", "for", "since"
}
_ENGLISH_COMPLETION = re.compile(
    r"\b(?:am|is|are|was|were|have|has|had|feel|feels|felt|"
    r"started|began|noticed|experiencing|getting|having)\b",
    re.IGNORECASE,
)
_TELUGU_COMPLETION = re.compile(
    r"(?:ఉంది|ఉన్నాయి|ఉన్నాను|ఉన్నాడు|ఉన్నది|కాదు|అయ్యింది|"
    r"అవుతోంది|చేస్తున్నాను|వస్తోంది|పోయింది)$"
)


def insert_list_commas(text: str) -> tuple[str, bool]:
    changed = False

    def replace_conjoined(match: re.Match[str]) -> str:
        nonlocal changed
        changed = True
        return f"{match.group(1)}, {match.group(2)}, and {match.group(3)}"

    def replace_match(match: re.Match[str]) -> str:
        nonlocal changed
        changed = True
        return f"{match.group(1)}, {match.group(2)}"

    result = _ENGLISH_CONJOINED_LIST.sub(replace_conjoined, text)
    previous = None
    while result != previous:
        previous = result
        result = _ENGLISH_LIST.sub(replace_match, result)
        result = _TELUGU_LIST.sub(replace_match, result)
    return result, changed


def has_complete_statement(text: str) -> bool:
    words = text.split()
    if not words or words[-1].rstrip(".,!?।").casefold() in _ENGLISH_INCOMPLETE_ENDINGS:
        return False
    if _TELUGU_COMPLETION.search(text):
        return True
    return len(words) >= 3 and bool(_ENGLISH_COMPLETION.search(text))
