"""Understands misspelled food names and Indian words typed in English letters."""

import re
import time
from functools import lru_cache

from server.db import db

# The words used in the catalogue, with other words people use for them.
OTHER_WORDS = {
    "chicken": "murgh murg murga murgi kozhi koli kodi",
    "mutton": "gosht ghosht matan",
    "fish": "machli machhli machi machhi macchi meen",
    "prawn": "jhinga jhinge shrimp eral royyalu sigadi",
    "crab": "kekda kekra nandu",
    "egg": "anda ande muttai motte guddu",
    "rice": "chawal chaval bhaat annam",
    "aloo": "potato batata",
    "chole": "chana chane channa chickpea chickpeas",
    "peanut": "moongphali mungfali groundnut",
    "dosa": "dose dosai",
    "noodles": "chowmein chowmin",
    "desserts": "mithai meetha sweet sweets",
}
_CATALOGUE_WORD = {
    other: word for word, others in OTHER_WORDS.items() for other in others.split()
}

# Real words that are one letter away from a word in the catalogue.
_NOT_TYPOS = {"spicy", "fries"}

# Different ways to write the same sound, such as "poori" and "puri".
_SAME_SOUND = [
    ("ck", "k"), ("sh", "s"), ("ee", "i"), ("ie", "i"), ("oo", "u"), ("aa", "a"),
    ("w", "v"), ("z", "s"), ("y", "i"), ("q", "k"),
]


def _sound(word: str) -> str:
    for spelling, sound in _SAME_SOUND:
        word = word.replace(spelling, sound)

    word = re.sub(r"(?<=[bdgjkpt])h", "", word)
    return re.sub(r"(.)\1+", r"\1", word)


def _typos(a: str, b: str) -> int:
    """Letters to add, remove, change or swap to turn one word into the other."""
    before, last = [], list(range(len(b) + 1))

    for i, x in enumerate(a, 1):
        row = [i]

        for j, y in enumerate(b, 1):
            cost = min(last[j] + 1, row[j - 1] + 1, last[j - 1] + (x != y))

            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                cost = min(cost, before[j - 2] + 1)

            row.append(cost)

        before, last = last, row

    return last[-1]


@lru_cache(maxsize=1)
def _load_words(_period: int) -> tuple[str, ...]:
    rows = [
        *db.prepare("SELECT DISTINCT name AS text FROM dishes").all(),
        *db.prepare("SELECT name AS text FROM restaurants").all(),
        *db.prepare("SELECT DISTINCT cuisine AS text FROM restaurants").all(),
    ]
    words = {word for row in rows for word in re.findall(r"[a-z]{3,}", row["text"].lower())}
    return tuple(sorted(words))


def _catalogue_words() -> tuple[str, ...]:
    # Read again every five minutes, so new dishes are picked up.
    return _load_words(int(time.time() // 300))


def _correct_word(word: str) -> str:
    if word in _CATALOGUE_WORD:
        return _CATALOGUE_WORD[word]

    words = _catalogue_words()

    if len(word) < 3 or word in _NOT_TYPOS or any(
        known.startswith(word) or word in (f"{known}s", f"{known}es") for known in words
    ):
        return word

    # Short words are too easily mistaken for each other, so they must sound the same.
    sound = _sound(word)
    allowed = 0 if len(word) < 5 else 1 if len(word) < 7 else 2
    typos, _, closest = min(
        (
            (_typos(sound, _sound(known)), _typos(word, known), known)
            for known in words
            if _sound(known)[0] == sound[0]
        ),
        default=(99, 99, word),
    )

    return closest if typos <= allowed else word


def correct_query(query: str | None) -> str:
    """The search in the catalogue's own words: "chiken biriyani" -> "chicken biryani"."""
    return re.sub(
        r"[a-z]+", lambda match: _correct_word(match[0]), (query or "").strip().lower()
    )


def query_words(query: str) -> list[str]:
    return re.findall(r"[a-z0-9]{2,}", query.lower())


def has_all_words(name: str, query: str) -> bool:
    """Whether a dish is what was asked for, not just something similar."""
    words = query_words(query)
    text = f" {name.lower()}"
    return bool(words) and all(
        f" {word}" in text or (word.endswith("s") and f" {word[:-1]}" in text)
        for word in words
    )
