from app.database.mongodb_client import database
from app.models.crawl_queue_model import QueueStatus
from app.repositories.webpage_repository import VISIBLE


def public_counts():
    db = database()
    return {
        "total_indexed_webpages": db.web_pages.count_documents({"is_indexable": True}),
        "active_indexed_webpages": db.web_pages.count_documents(VISIBLE),
        "total_discovered_domains": db.domains.count_documents({"host": {"$type": "string"}}),
    }


def queue_counts():
    queue = database().crawl_queue
    return {state.value: queue.count_documents({"status": state.value}) for state in QueueStatus}


def last_success():
    row = (
        database().domains.find_one({"_id": "crawler-control"}, {"last_successful_crawl_at": 1})
        or {}
    )
    if row.get("last_successful_crawl_at"):
        return row["last_successful_crawl_at"]
    latest = database().web_pages.find_one(
        VISIBLE, {"last_crawled_at": 1}, sort=[("last_crawled_at", -1)]
    )
    return latest["last_crawled_at"] if latest else None


def ready():
    db = database()
    db.command("ping")
    return (
        db.domains.find_one({"_id": "crawler-control", "index_version": 1}, {"_id": 1}) is not None
    )
