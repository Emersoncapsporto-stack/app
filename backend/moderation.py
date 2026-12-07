"""Offensive-language filter for table chat (PT-BR + common English). Blocks, never stores, offensive messages."""
import re
import unicodedata

LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i"})


def _squash(w: str) -> str:
    return re.sub(r"(.)\1+", r"\1", w)


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c)).translate(LEET)
    return re.sub(r"[^a-z\s]", " ", t)


# Matched as whole words (after normalising accents/leetspeak and squashing repeated letters)
WORDS = {
    "porra", "prr", "caralho", "krl", "crl", "buceta", "boceta", "puta", "puto", "putaria", "putinha", "merda", "mrd",
    "foda", "fodase", "foder", "fudido", "fodido", "fdp", "vsf", "vtnc", "tnc", "pqp", "cu", "cuzao", "cuzona",
    "arrombado", "arrombada", "viado", "viadinho", "bicha", "sapatao", "otario", "otaria", "babaca", "idiota",
    "imbecil", "retardado", "retardada", "desgracado", "desgracada", "piranha", "vagabundo", "vagabunda", "vadia",
    "corno", "corna", "cacete", "punheta", "punheteiro", "xoxota", "xereca", "bosta", "escroto", "escrota",
    "quenga", "rapariga", "estupro", "estuprador", "nazista", "fuder", "fudeu", "fudida", "krlh", "vsefuder", "fuck", "fucking",
    "shit", "bitch", "asshole", "cunt", "dick", "nigger", "nigga", "faggot", "whore", "slut",
}
# Also matched inside other words / spaced-out text (long, unambiguous roots)
ROOTS = {"caralh", "bucet", "bocet", "arrombad", "filhodaput", "putari", "punhet", "desgracad", "retardad",
         "vagabund", "xoxot", "xerec", "fodas", "fuck", "nigger", "faggot", "escrot"}

_WORDS = {_squash(w) for w in WORDS}
_ROOTS = {_squash(r) for r in ROOTS}


def is_offensive(text: str) -> bool:
    tokens = [_squash(w) for w in normalize(text).split()]
    candidates = set(tokens)
    # spaced-out / dotted words: join runs of single letters ("p o r r a", "f.o.d.a")
    run = []
    for t in tokens + [""]:
        if len(t) == 1:
            run.append(t)
            continue
        if len(run) >= 2:
            candidates.add(_squash("".join(run)))
        run = []
    # words split in two ("pu-ta", "mer da") — exact match only, to avoid false positives across real words
    pairs = {_squash(a + b) for a, b in zip(tokens, tokens[1:])}
    if candidates & _WORDS or pairs & _WORDS:
        return True
    return any(r in c for c in candidates for r in _ROOTS)
