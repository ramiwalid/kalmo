"""Text normalisation shared by ingestion and search, so both sides always agree."""

import re

_RAW = re.compile(r"\b(raw|uncooked|unprepared|unheated|dry|dried uncooked)\b")
_COOKED = re.compile(
    r"\b(cooked|boiled|roasted|grilled|baked|broiled|braised|stewed|fried|steamed|poached"
    r"|scrambled|microwaved|simmered|seared|rotisserie|hard-boiled|toasted|smoked|heated)\b"
)
# "dry roasted" nuts and "dry milk" describe a product, not an uncooked weight.
_NOT_RAW = re.compile(
    r"\bdry[- ](roasted|milk|mix|heat)\b|\b(nuts|seeds|milk|wine|cheese)\b.*\bdry\b"
)
_NOT_COOKED = re.compile(r"^(nuts|seeds|peanuts|beverages|bread|bagels)\b")


def normalize(text: str) -> str:
    text = text.lower().replace("&", " and ")
    text = re.sub(r"(?<=\w)['’](?=s\b)", "", text)
    text = re.sub(r"[^a-z0-9%./ ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("oes", "ches", "shes", "sses", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokens(text: str) -> list[str]:
    return [singular(t.strip("./")) for t in normalize(text).split() if t.strip("./")]


def prep_state(description: str) -> str | None:
    d = description.lower()
    if re.search(r"\braw\b.*(?<!un)\b(cooked|boiled|microwaved)\b", d):
        return "cooked"  # "Apples, raw, without skin, cooked, boiled"
    if _RAW.search(d) and not _NOT_RAW.search(d):
        return "raw"
    if _COOKED.search(d) and not _NOT_COOKED.search(d):
        return "cooked"
    return None


_METHODS = re.compile(
    r"\b(cooked|boiled|roasted|grilled|baked|broiled|braised|stewed|steamed|poached|seared|pan"
    r"|air|raw|uncooked|dry|dried|fresh|plain|of|some|my)\b"
)


def strip_methods(query: str) -> str:
    """ "grilled salmon" -> "salmon". Frying is kept: it changes what was eaten."""
    return re.sub(r"\s+", " ", _METHODS.sub(" ", query.lower())).strip(" -,")
