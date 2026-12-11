import re

from app.utils.text_normalizer import terms


def snippet(content, description, query, restriction):
    maximum = min(220, restriction) if restriction is not None else 220
    if maximum <= 0:
        return "", []
    words = terms(query)
    phrases = [p.strip() for p in re.findall(r'"([^"]+)"', query) if p.strip()]
    choices = sorted(dict.fromkeys(phrases + words), key=len, reverse=True)
    pattern = re.compile("|".join(map(re.escape, choices)), re.IGNORECASE) if choices else None
    text = content or description or ""
    match = pattern.search(text) if pattern else None
    if not match and description:
        text = description
        match = pattern.search(text) if pattern else None
    start = max(0, match.start() - maximum // 4) if match else 0
    if start and text[start - 1] != " ":
        boundary = text.find(" ", start, match.start())
        if boundary >= 0:
            start = boundary + 1
    sample = text[start : start + maximum]
    if start + maximum < len(text) and " " in sample:
        sample = sample.rsplit(" ", 1)[0]
    highlights = list(dict.fromkeys(m.group() for m in pattern.finditer(sample))) if pattern else []
    return sample, highlights
