from app.database.mongodb_client import database
from app.models.webpage_model import Webpage
from app.repositories.index_revision_repository import writing

VISIBLE = {"is_active": True, "is_indexable": True}
PRIVATE_TEXT = {
    "content": "",
    "description": "",
    "title": "",
    "keywords": "",
    "headings": "",
    "suggestion_terms": "",
    "outgoing_links": "",
    "content_hash": "",
}


@writing()
def save(page: Webpage):
    document = page.model_dump()
    first_seen = document.pop("first_crawled_at")
    database().web_pages.update_one(
        {"normalized_url": page.normalized_url, "removed": {"$ne": True}},
        {"$set": document, "$setOnInsert": {"first_crawled_at": first_seen}},
        upsert=True,
    )


@writing()
def hide(url: str):
    database().web_pages.update_one(
        {"normalized_url": url},
        {"$set": {"is_indexable": False, "is_active": False}, "$unset": PRIVATE_TEXT},
    )


@writing()
def exclude_resource(queue_url: str, fetched_url: str):
    database().web_pages.update_many(
        {"$or": [{"normalized_url": queue_url}, {"url": fetched_url}]},
        {"$set": {"is_indexable": False, "is_active": False}, "$unset": PRIVATE_TEXT},
    )


@writing()
def restrict_excerpts(fetched_url: str, maximum: int):
    database().web_pages.update_many(
        {
            "url": fetched_url,
            **VISIBLE,
            "$or": [{"snippet_limit": None}, {"snippet_limit": {"$gt": maximum}}],
        },
        {"$set": {"snippet_limit": maximum}},
    )


def removed(urls: list[str]) -> bool:
    return bool(
        database().web_pages.find_one(
            {"normalized_url": {"$in": urls}, "removed": True}, {"_id": 1}
        )
    )


@writing()
def remove(oid):
    db = database()
    page = db.web_pages.find_one_and_update(
        {"_id": oid},
        {
            "$set": {"removed": True, "is_active": False, "is_indexable": False},
            "$unset": PRIVATE_TEXT,
        },
        projection={"normalized_url": 1, "url": 1, "canonical_url": 1},
    )
    if not page:
        return False
    urls = list({page["normalized_url"], page["url"], page["canonical_url"]})
    for url in urls:
        db.web_pages.update_one(
            {"normalized_url": url},
            {
                "$set": {"removed": True, "is_active": False, "is_indexable": False},
                "$setOnInsert": {"url": url, "canonical_url": url},
                "$unset": PRIVATE_TEXT,
            },
            upsert=True,
        )
    db.web_pages.update_many(
        {"$or": [{"url": {"$in": urls}}, {"canonical_url": {"$in": urls}}]},
        {
            "$set": {"removed": True, "is_active": False, "is_indexable": False},
            "$unset": PRIVATE_TEXT,
        },
    )
    db.crawl_queue.update_many(
        {"normalized_url": {"$in": urls}},
        {
            "$set": {
                "status": "blocked",
                "last_error": "operator_removal",
                "worker_id": None,
                "lease_expires_at": None,
            }
        },
    )
    return True


def has_capacity(url, limit):
    pages = database().web_pages
    if pages.find_one({**VISIBLE, "normalized_url": url}, {"_id": 1}):
        return True
    return pages.count_documents(VISIBLE, limit=limit) < limit


def has_hash(digest):
    return bool(database().web_pages.find_one({**VISIBLE, "content_hash": digest}, {"_id": 1}))


def get_visible(oid):
    return database().web_pages.find_one(
        {"_id": oid, **VISIBLE},
        {
            "title": 1,
            "url": 1,
            "domain": 1,
            "language": 1,
            "published_at": 1,
            "last_crawled_at": 1,
            "description": 1,
            "snippet_limit": 1,
            "canonical_url": 1,
        },
    )
