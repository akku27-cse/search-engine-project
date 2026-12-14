from pymongo import TEXT, IndexModel

from app.database.mongodb_client import database
from app.repositories import index_revision_repository as revisions


@revisions.writing()
def initialize_indexes():
    db = database()
    weights = {"title": 10, "keywords": 7, "headings": 5, "description": 4, "content": 1}
    db.web_pages.create_indexes(
        [
            IndexModel(
                [(name, TEXT) for name in weights],
                name="webpage_text",
                weights=weights,
                default_language="none",
                language_override="_text_language",
            ),
            IndexModel("normalized_url", unique=True),
            IndexModel("content_hash", unique=True, partialFilterExpression={"is_indexable": True}),
            IndexModel([("is_active", 1), ("is_indexable", 1), ("domain", 1)]),
            IndexModel("canonical_url"),
            IndexModel("url"),
            IndexModel("domain"),
            IndexModel("last_crawled_at"),
            IndexModel("next_crawl_at"),
            IndexModel("published_at"),
            IndexModel("suggestion_terms", partialFilterExpression={"is_indexable": True}),
        ]
    )
    db.crawl_queue.create_indexes(
        [
            IndexModel("normalized_url", unique=True),
            IndexModel([("status", 1), ("priority", -1), ("next_eligible_at", 1), ("_id", 1)]),
            IndexModel([("status", 1), ("next_eligible_at", 1)]),
            IndexModel([("status", 1), ("lease_expires_at", 1)]),
            IndexModel("domain"),
        ]
    )
    db.domains.create_index(
        "host", unique=True, partialFilterExpression={"host": {"$type": "string"}}
    )
    db.crawl_history.create_index("started_at")
    db.crawl_history.create_index("finished_at")
    db.search_logs.create_index("expires_at", expireAfterSeconds=0)
    db.domains.update_one(
        {"_id": "crawler-control"},
        {"$setOnInsert": {"paused": False}, "$set": {"index_version": 1}},
        upsert=True,
    )
