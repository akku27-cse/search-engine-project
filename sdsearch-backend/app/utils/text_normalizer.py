import re
import unicodedata


def clean(value: str | None, limit: int | None = None) -> str:
    text = unicodedata.normalize("NFKC", value or "")
    text = "".join(
        " " if c.isspace() or unicodedata.category(c) in {"Cc", "Cf"} else c for c in text
    )
    return " ".join(text.split())[:limit].strip()


def terms(value: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"[^\W_]+", value.casefold())))
