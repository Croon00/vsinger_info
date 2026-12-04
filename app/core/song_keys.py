"""Conservative normalization of setlist song text into comparable match keys.

The key only groups identical spellings (width, case, spacing, wrapping quotes).
It never decides that two different spellings are the same song.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping

# song_match_keys.key_version produced by song_key(); bump only with a re-keying plan.
KEY_VERSION = 1

_SPACE = re.compile(r"\s+")
_WRAPPERS = ("「」", "『』", '""', "“”", "''", "‘’", "【】", "〈〉", "《》")


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    text = _SPACE.sub(" ", unicodedata.normalize("NFKC", value).casefold()).strip()
    changed = True
    while changed and len(text) >= 2:
        changed = False
        for opening, closing in _WRAPPERS:
            inner = text[1:-1]
            # Strip only one wrapping pair, never 「A」と「B」-style inner quoting.
            if text[0] == opening and text[-1] == closing and opening not in inner and closing not in inner:
                text, changed = inner.strip(), True
                break
    return text


def song_key(title: str | None, artist: str | None) -> tuple[str, str]:
    """(normalized title, normalized original artist); artist is '' when unknown."""
    return normalize_text(title), normalize_text(artist)


# Rule-parsed setlist lines keep "title / artist" or "title - artist" in raw_title.
_COMBINED_SEPARATOR = re.compile(r"\s*[/／]\s*|\s+[-－–—]\s+")
# Numbered setlists ("＃10 二息歩行 / DECO*27"): a hash mark, 1-3 digits, then space.
# A bare number is left alone because it can be the song title ("55", "20").
_NUMBERING = re.compile(r"^\s*[#＃♯]\s*[0-9０-９]{1,3}\s+(?=\S)")


def strip_numbering(title: str | None) -> str | None:
    """``title`` without a leading ``＃N `` setlist number, or None when it has none."""
    if not title:
        return None
    match = _NUMBERING.match(title)
    return title[match.end():] if match else None


# Setlist list numbers written with punctuation ("05.曲", "10) 曲", "3: 曲"). A number without
# punctuation, or one followed directly by digits ("8.32", "8.8"), is left alone: it can be the title.
_LIST_NUMBER = re.compile(r"^\s*[0-9０-９]{1,3}\s*[.．:：)）、]\s*(?=[^\s0-9０-９])")
# Performance notes written before the title. Only these reviewed words: other leading brackets
# are often part of the title ("[A]ddiction", "(please) forgive").
_PERFORMANCE_NOTE = re.compile(
    r"^\s*[(（\[［【〔<＜]+\s*(?:(?:ギター|ピアノ)?弾き語り|アカペラ|初披露|初歌唱|初|新曲|声入り|リクエスト"
    r"|short\s*ver\.?|full\s*ver\.?|tv\s*size|take\s*[0-9０-９]+)\s*[)）\]］】〕>＞]+\s*(?=\S)",
    re.IGNORECASE)


def strip_setlist_prefix(title: str | None) -> str | None:
    """``title`` without leading list numbers ("05.") and performance notes ("(弾き語り)", "【初】"),
    or None when there is none or too little title would remain."""
    if not title:
        return None
    text = title
    while True:
        match = _LIST_NUMBER.match(text) or _PERFORMANCE_NOTE.match(text)
        if not match:
            break
        text = text[match.end():]
    rest = normalize_text(text)
    if text == title or len(re.sub(r"[\s\W_]", "", rest)) < 2 or rest.isdigit():
        return None
    return text


def lookup_keys(title: str | None, artist: str | None) -> list[tuple[str, str]]:
    """Exact key first, then lookup-only variants: the title without a ``＃N`` number, the title
    without leading list numbers and performance notes (`strip_setlist_prefix`), and every
    (title, artist) split of a combined line when no artist is given.

    Variants are only lookup candidates against confirmed keys; they are never stored.
    """
    exact = song_key(title, artist)
    keys = [exact]
    if not title:
        return keys
    titles = [title]
    for bare in (strip_numbering(title), strip_setlist_prefix(title)):
        if bare and bare not in titles:
            titles.append(bare)
            key = song_key(bare, artist)
            if key[0] and key not in keys:
                keys.append(key)
    if exact[1]:
        return keys
    for text in titles:
        for match in _COMBINED_SEPARATOR.finditer(text):
            key = song_key(text[:match.start()], text[match.end():])
            if key[0] and key[1] and key not in keys:
                keys.append(key)
    return keys


def resolve_key(candidates: list[tuple[str, str]], confirmed: Mapping[tuple[str, str], int]) -> tuple[str, str] | None:
    """The exact key if confirmed; else the split key when all confirmed splits name one song."""
    if not candidates:
        return None
    if candidates[0] in confirmed:
        return candidates[0]
    matched = [key for key in candidates[1:] if key in confirmed]
    return matched[0] if len({confirmed[key] for key in matched}) == 1 else None


def ascii_latin(value: str | None) -> str | None:
    """Latin-field form: diacritics stripped (Tōkyō -> Tokyo), printable ASCII only.

    Returns None when anything outside printable ASCII remains (kana, kanji, symbols),
    matching the revision 003 CHECK on ``title_latin`` / ``name_latin``.
    """
    if not value:
        return None
    decomposed = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", value))
    text = _SPACE.sub(" ", "".join(c for c in decomposed if not unicodedata.combining(c))).strip()
    if not text or any(not " " <= c <= "~" for c in text):
        return None
    return text
