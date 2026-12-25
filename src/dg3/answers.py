"""Language-neutral answer matching for Turkish and English QA replies.

Exact answer containment works for English but undercounts Turkish: reference spans are
inflected ("Kuznets'in eğri hipotezini"), models re-inflect them, and dotted/dotless i breaks
naive lowercasing. The same rules are applied to both languages, so a language difference in
utility cannot come from two different matchers.

Rules (deterministic, no model):

* NFKC, typographic quotes and dashes unified, zero-width characters removed, case folded with
  all i-variants (I, ı, İ, i) merged;
* suffixes after an apostrophe dropped (1992'de -> 1992, Tesla's -> tesla);
* thousands separators removed and decimal commas mapped to points (20,8 -> 20.8);
* a reference counts as found when enough of its content tokens occur in the reply. Numbers and
  short words must match exactly; longer words may differ in their ending (Turkish suffixes).
"""
from __future__ import annotations

import math
import re
import unicodedata

_ZERO_WIDTH = dict.fromkeys(map(ord, "\ufeff\u200b\u200c\u200d\u2060\u00ad"))
_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-")
_QUOTES = {ord("\u2019"): "'", ord("\u2018"): "'", ord("\u02bc"): "'", ord("\u201c"): '"', ord("\u201d"): '"'}
_APOSTROPHE_SUFFIX = re.compile(r"(\w)'\w{1,6}\b")
_THOUSANDS = re.compile(r"(?<=\d)[.,](?=\d{3}(?!\d))")
_DECIMAL_COMMA = re.compile(r"(?<=\d),(?=\d)")
_TOKEN = re.compile(r"\d+(?:\.\d+)?|[^\W\d_]+")

STOPWORDS = frozenset(
    "a an the of in on at to by for and or as is are was were be it its with from that this "
    "ve veya ya da de bir bu şu o ile için gibi olarak olan daha en ki".replace("ı", "i").split())
MIN_STEM = 4          # words shorter than this must match exactly
STEM_SHARE = 0.7      # share of the shorter word that must agree from its start
SHORT_WORD = 6        # below this length the endings may differ by at most MAX_SHORT_SUFFIX letters
MAX_SHORT_SUFFIX = 3  # Mars / Marstan match, Mars / Marsilya do not
LONG_ANSWER_SHARE = 0.6


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).translate(_DASHES).translate(_QUOTES)
    text = text.replace("İ", "i").replace("I", "i").replace("ı", "i").casefold()
    text = unicodedata.normalize("NFC", text)
    text = _APOSTROPHE_SUFFIX.sub(r"\1", text)
    return _DECIMAL_COMMA.sub(".", _THOUSANDS.sub("", text))


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(normalize(text))


def content_tokens(text: str) -> list[str]:
    all_tokens = tokens(text)
    return [t for t in all_tokens if t not in STOPWORDS] or all_tokens


def _same_word(ref: str, other: str) -> bool:
    if ref == other:
        return True
    if ref[0].isdigit() or other[0].isdigit():
        return False
    shorter = min(len(ref), len(other))
    if shorter < MIN_STEM or (shorter < SHORT_WORD and abs(len(ref) - len(other)) > MAX_SHORT_SUFFIX):
        return False
    need = max(MIN_STEM, math.ceil(STEM_SHARE * shorter))
    return ref[:need] == other[:need]


def answer_found(reply: str, reference: str) -> bool:
    """True when the reply contains the reference answer (all tokens if it has 1-2, else 60%)."""
    ref = content_tokens(reference)
    if not ref:
        return False
    reply_tokens = set(tokens(reply))
    hits = sum(any(_same_word(r, t) for t in reply_tokens) for r in ref)
    needed = len(ref) if len(ref) <= 2 else math.ceil(LONG_ANSWER_SHARE * len(ref))
    return hits >= needed


def any_answer_found(reply: str, references: list[str]) -> bool:
    return any(answer_found(reply, r) for r in references if r)
