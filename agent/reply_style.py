"""Turns model output into plain conversational text.

The system prompt asks for this too, but free models do not follow it reliably.
"""

import re
import unicodedata

_TABLE_DIVIDER = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")

# Restaurant (R001) and dish (D0001) IDs, and generated ones such as conf_ab12.
_ID = r"(?:R\d{3}|D\d{4}|(?:conf|cart|ci|conv)_[a-z0-9]{8,})"
_ID_LABEL = r"(?:(?:dish|restaurant|confirmation|cart)\s+)?(?:id\s*[:#]?\s*)?"
_BRACKETED_ID = re.compile(rf"\s*[(\[]\s*{_ID_LABEL}{_ID}\s*[)\]]", re.IGNORECASE)
_BARE_ID = re.compile(rf"\b{_ID_LABEL}{_ID}\b[ \t]*", re.IGNORECASE)


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _row_to_sentence(header: list[str], row: list[str]) -> str:
    parts = []

    for index, cell in enumerate(row):
        name = header[index].lower() if index < len(header) else ""

        if not cell or name in ("#", "no", "no.", "s.no", "id"):
            continue

        # A bare number means nothing without its column name.
        is_number = re.fullmatch(r"[\d.,]+", cell)
        parts.append(f"{name} {cell}" if is_number and name else cell)

    return ", ".join(parts) + "." if parts else ""


def _flatten_tables(text: str) -> str:
    lines = text.split("\n")
    result = []
    index = 0

    while index < len(lines):
        is_table = (
            "|" in lines[index]
            and index + 1 < len(lines)
            and "|" in lines[index + 1]
            and _TABLE_DIVIDER.match(lines[index + 1])
        )

        if not is_table:
            result.append(lines[index])
            index += 1
            continue

        header = _cells(lines[index])
        index += 2

        while index < len(lines) and "|" in lines[index]:
            result.append(_row_to_sentence(header, _cells(lines[index])))
            index += 1

    return "\n".join(result)


def finished_part(text: str) -> str:
    """The start of a reply that is still arriving, up to where it is safe to show.

    Leaves out a word, table, bold text or bracket that has begun but not ended,
    because to_conversational can only clean those up once they are complete.
    """
    text = text[: text.rfind(" ") + 1]

    for table_or_heading in ("|", "\n#"):
        text = text.partition(table_or_heading)[0]

    if text.count("**") % 2:
        text = text[: text.rfind("**")]

    for opening, closing in ("()", "[]"):
        if text.rfind(opening) > text.rfind(closing):
            text = text[: text.rfind(opening)]

    return text


def to_conversational(text: str) -> str:
    # Indian languages in English letters: "tumba khāra" is easier to read as "tumba khara".
    text = re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFD", text))
    text = unicodedata.normalize("NFC", text)

    # IDs go first, while table cells holding only an ID can still be dropped.
    text = _BRACKETED_ID.sub("", text)
    text = _BARE_ID.sub("", text)
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"^\s*#{1,6}\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", r"\2", text)
    text = re.sub(r"(?<![\w*])\*(?=[^\s*])([^*\n]+?)(?<=\S)\*(?![\w*])", r"\1", text)
    text = re.sub(r"`+([^`\n]+)`+", r"\1", text)
    text = _flatten_tables(text)
    text = re.sub(r"^\s*(?:-{3,}|\*{3,})\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"[ \t]+$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()
