import unicodedata


def preserve_script(text: str) -> str:
    """Normalize Unicode composition without transliterating or translating text."""
    return unicodedata.normalize("NFC", text)


def script_types(text: str) -> set[str]:
    scripts = set()
    for character in text:
        if "\u0c00" <= character <= "\u0c7f":
            scripts.add("telugu")
        elif character.isascii() and character.isalpha():
            scripts.add("latin")
    return scripts
