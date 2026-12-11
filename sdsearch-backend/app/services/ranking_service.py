import math
from collections import Counter

from app.config.application_settings import settings
from app.services.deduplication_service import unique_candidates
from app.utils.datetime_utils import now
from app.utils.text_normalizer import terms


def rank(rows, query, sort):
    if not rows:
        return []
    config = settings()
    peak = max((r["text_score"] for r in rows), default=1) or 1
    tokens = set(terms(query))
    phrase = query.replace('"', "").casefold().strip()
    current = now()
    for row in rows:
        title = row["title"].casefold()
        coverage = len(tokens.intersection(terms(title))) / max(len(tokens), 1)
        title_score = 0.65 * coverage + 0.35 * (phrase in title)
        timestamp = row.get("published_at") or row.get("last_modified_at")
        row["freshness_date"] = timestamp
        freshness = (
            0.5 if timestamp is None else math.exp(-max(0, (current - timestamp).days) / 365)
        )
        signals = (
            row["text_score"] / peak,
            title_score,
            row.get("quality_score", 0.5),
            row.get("authority_score", 0.5),
            freshness,
        )
        weights = config.ranking_weights
        row["ranking_score"] = sum(w * min(1, max(0, s)) for w, s in zip(weights, signals)) / sum(
            weights
        )
    rows.sort(key=lambda r: (-r["ranking_score"], str(r["_id"])))
    rows = list(unique_candidates(rows))
    if config.ranking_domain_diversity:
        counts = Counter()
        for row in rows:
            row["ranking_score"] /= 1 + config.ranking_domain_diversity * counts[row["domain"]]
            counts[row["domain"]] += 1
        rows.sort(key=lambda r: (-r["ranking_score"], str(r["_id"])))
    if sort == "freshness":
        rows.sort(
            key=lambda r: (r["freshness_date"] is not None, r["freshness_date"]), reverse=True
        )
    return rows
