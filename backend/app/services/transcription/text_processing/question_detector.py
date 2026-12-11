import re


ENGLISH_QUESTION_START = re.compile(
    r"^(?:what|why|when|where|who|whom|which|whose|how)\b|"
    r"^(?:do|does|did|is|are|am|was|were|can|could|should|would|will|"
    r"have|has|had)\b",
    re.IGNORECASE,
)
TELUGU_QUESTION_PATTERN = re.compile(
    r"ఏమి|ఏమిటి|ఏంటి|ఎందుకు|ఎప్పుడు|ఎప్పటి|ఎక్కడ|ఎవరు|ఎవరి|ఎలా|"
    r"ఉందా|ఉన్నాయా|ఉన్నాడా|ఉన్నారా|వచ్చిందా|కావాలా|చేస్తారా|"
    r"తెలుసా|చెప్పగలరా"
)


def is_question(sentence: str) -> bool:
    text = sentence.strip()
    if not text:
        return False
    if text.endswith("?") or TELUGU_QUESTION_PATTERN.search(text):
        return True
    return bool(ENGLISH_QUESTION_START.search(text))
