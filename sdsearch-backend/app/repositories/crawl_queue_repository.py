from datetime import timedelta
from urllib.parse import urlsplit

from pymongo import ReturnDocument, UpdateOne
from pymongo.errors import BulkWriteError

from app.config.application_settings import settings
from app.database.mongodb_client import database
from app.models.crawl_queue_model import QueueEntry
from app.repositories import domain_repository
from app.utils.datetime_utils import now


def enqueue(urls, depth: int, priority: int = 0) -> int:
    stamp = now()
    writes = []
    for original, normalized in dict.fromkeys(urls):
        entry = QueueEntry(
            original_url=original,
            normalized_url=normalized,
            domain=urlsplit(normalized).hostname,
            depth=depth,
            priority=priority,
            discovered_at=stamp,
            next_eligible_at=stamp,
        )
        document = entry.model_dump(exclude={"depth", "priority"})
        writes.append(
            UpdateOne(
                {"normalized_url": normalized},
                {
                    "$setOnInsert": document,
                    "$min": {"depth": depth},
                    "$max": {"priority": priority},
                },
                upsert=True,
            )
        )
    if not writes:
        return 0
    try:
        return database().crawl_queue.bulk_write(writes, ordered=False).upserted_count
    except BulkWriteError as exc:
        details = exc.details
        if details.get("writeConcernErrors") or any(
            e["code"] != 11000 for e in details["writeErrors"]
        ):
            raise
        return details["nUpserted"]


def known_at_depth(urls, depth):
    query = {"normalized_url": {"$in": urls}, "depth": {"$lte": depth}, "priority": {"$gte": 0}}
    return {
        row["normalized_url"] for row in database().crawl_queue.find(query, {"normalized_url": 1})
    }


def recover():
    stamp = now()
    queue = database().crawl_queue
    queue.update_many(
        {"status": "processing", "lease_expires_at": {"$lte": stamp}},
        {"$set": {"status": "pending", "worker_id": None, "lease_expires_at": None}},
    )
    queue.update_many(
        {"status": "completed", "next_eligible_at": {"$lte": stamp}},
        {"$set": {"status": "pending", "retry_count": 0}},
    )


def claim(worker: str):
    if domain_repository.paused():
        return None
    stamp = now()
    return database().crawl_queue.find_one_and_update(
        {
            "status": "pending",
            "depth": {"$lte": settings().crawler_max_depth},
            "next_eligible_at": {"$lte": stamp},
        },
        {
            "$set": {
                "status": "processing",
                "worker_id": worker,
                "completed_at": None,
                "lease_expires_at": stamp + timedelta(seconds=settings().crawler_lease_seconds),
            }
        },
        sort=[("priority", -1), ("next_eligible_at", 1), ("_id", 1)],
        return_document=ReturnDocument.AFTER,
    )


def owner(entry):
    return {
        "_id": entry["_id"],
        "status": "processing",
        "worker_id": entry["worker_id"],
        "lease_expires_at": {"$gt": now()},
    }


def is_owned(entry):
    return bool(database().crawl_queue.find_one(owner(entry), {"_id": 1}))


def finish(entry, status: str, reason: str | None = None, eligible=None, retries=None):
    stamp = now()
    fields = {
        "status": status,
        "last_error": reason,
        "lease_expires_at": None,
        "worker_id": None,
        "completed_at": None if status == "pending" else stamp,
        "next_eligible_at": eligible
        or stamp + timedelta(hours=settings().crawler_recrawl_interval_hours),
    }
    if retries is not None:
        fields["retry_count"] = retries
    return database().crawl_queue.update_one(owner(entry), {"$set": fields}).modified_count


def fail(entry, reason: str, retry_at=None):
    retries = entry["retry_count"] + 1
    status = "pending" if retries <= settings().crawler_max_retries else "failed"
    earliest = now() + timedelta(seconds=30 * 2 ** min(retries - 1, 10))
    finish(entry, status, reason, max(earliest, retry_at) if retry_at else earliest, retries)


def reschedule(url: str, states: list[str]):
    return (
        database()
        .crawl_queue.update_one(
            {
                "normalized_url": url,
                "status": {"$in": states},
                "last_error": {"$ne": "operator_removal"},
            },
            {
                "$set": {
                    "status": "pending",
                    "completed_at": None,
                    "next_eligible_at": now(),
                    "last_error": None,
                    "retry_count": 0,
                }
            },
        )
        .modified_count
    )


def queue_page(status, offset, limit):
    query = {"status": status} if status else {}
    return list(
        database()
        .crawl_queue.find(query, {field: 1 for field in QueueEntry.model_fields})
        .sort("_id", -1)
        .skip(offset)
        .limit(limit)
    )
