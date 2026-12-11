from collections import Counter

from app.repositories.search_repository import suggestion_sample
from app.utils.text_normalizer import clean


def suggest(query, limit):
    prefix = clean(query).casefold()
    counts = Counter(
        term
        for row in suggestion_sample(prefix)
        for term in set(row.get("suggestion_terms", []))
        if term.startswith(prefix)
    )
    return {"suggestions": sorted(counts, key=lambda term: (-counts[term], term))[:limit]}
