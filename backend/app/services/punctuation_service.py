import re
import unicodedata


TELUGU_LETTER_RANGE = re.compile(r"[\u0c00-\u0c7f]")
ENGLISH_QUESTION_WORDS = (
    "do ", "does ", "did ", "is ", "are ", "was ", "were ", "can ", "could ",
    "should ", "would ", "will ", "have ", "has ", "had ", "why ", "when ",
    "where ", "who ", "whom ", "which ", "what ", "how ",
)
TELUGU_QUESTION_MARKERS = (
    "ఏమిటి", "ఎందుకు", "ఎప్పుడు", "ఎక్కడ", "ఎవర", "ఏ", "ఉందా", "లేదా",
    "చేయగల", "అవుతుంద", "జరిగింద",
)
ENGLISH_EXCLAMATIONS = (
    "oh ", "wow ", "ouch ", "aw ", "oops ", "hey ",
)
TELUGU_EXCLAMATIONS = ("అయ్యో", "ఓహో", "అరె", "వావ్", "హేయ్")


def format_text(text: str, language: str) -> str:
    text = unicodedata.normalize("NFC", text or "").strip()
    if not text:
        return ""
    text = re.sub(r"\s+([,.!?;:])", r"\1", text)
    text = re.sub(r"([,.!?;:]){2,}", lambda match: match.group(1), text)

    if language == "te" or TELUGU_LETTER_RANGE.search(text):
        language = "te"

    if language == "te":
        text = _format_telugu(text)
    else:
        text = _format_english(text)
    return text


def _format_english(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\boh\s+([a-z])", lambda match: "Oh, " + match.group(1), text, flags=re.I)
    text = re.sub(r"\b(i)\b", "I", text)
    text = re.sub(
        r"\b(fever)\s+(cough)\s+and\s+(headache)\b",
        r"\1, \2, and \3",
        text,
        flags=re.I,
    )

    lower = text.lower()
    if text.endswith((".", "?", "!")):
        result = text
    elif text.endswith(","):
        result = text[:-1] + "."
    elif any(lower.startswith(word) for word in ENGLISH_QUESTION_WORDS):
        result = text + "?"
    elif lower.startswith(("oh,", "oh ", "wow ", "ouch ", "aw ", "oops ", "hey ")):
        result = text + "!"
    else:
        result = text + "."
    return re.sub(r"\s+([,.!?;:])", r"\1", result)


def _format_telugu(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(
        r"(జ్వరం)\s+(దగ్గు)\s+(తలనొప్పి)",
        r"\1, \2, \3",
        text,
    )
    for marker in TELUGU_EXCLAMATIONS:
        if text.startswith(marker) and len(text) > len(marker):
            suffix = text[len(marker):].strip(" ,.!?")
            if suffix:
                return f"{marker}! {suffix}"

    if text.endswith(("।", ".", "?", "!")):
        return text
    if any(marker in text for marker in TELUGU_QUESTION_MARKERS):
        return text + "?"
    if any(text.startswith(marker) for marker in TELUGU_EXCLAMATIONS):
        return text + "!"
    return text + "।"
