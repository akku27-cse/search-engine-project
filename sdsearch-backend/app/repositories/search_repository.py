from app.config.application_settings import settings
from app.database.mongodb_client import database
from app.repositories.webpage_repository import VISIBLE


def candidates(query: str, filters: dict):
    fields = {
        "title": 1,
        "url": 1,
        "domain": 1,
        "canonical_url": 1,
        "language": 1,
        "published_at": 1,
        "last_modified_at": 1,
        "last_crawled_at": 1,
        "quality_score": 1,
        "authority_score": 1,
        "content_hash": 1,
        "text_score": {"$meta": "textScore"},
    }
    cursor = database().web_pages.find({**VISIBLE, **filters, "$text": {"$search": query}}, fields)
    return list(
        cursor.sort([("text_score", {"$meta": "textScore"}), ("_id", 1)]).limit(
            settings().search_max_candidates + 1
        )
    )


def excerpts(ids):
    return {
        row["_id"]: row
        for row in database().web_pages.find(
            {"_id": {"$in": ids}, **VISIBLE}, {"content": 1, "description": 1, "snippet_limit": 1}
        )
    }


def suggestion_sample(prefix: str):
    query = dict(VISIBLE)
    if prefix:
        # Simple binary collation. Match a bounded lexicographic interval on the multikey index.
        upper = prefix + chr(0x10FFFF)
        query["suggestion_terms"] = {"$elemMatch": {"$gte": prefix, "$lt": upper}}
    return (
        database()
        .web_pages.find(query, {"suggestion_terms": 1})
        .hint("suggestion_terms_1")
        .limit(250)
    )
