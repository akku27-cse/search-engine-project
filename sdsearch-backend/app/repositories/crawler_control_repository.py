from datetime import timedelta

from pymongo.errors import DuplicateKeyError

from app.config.application_settings import settings
from app.database.mongodb_client import database
from app.utils.datetime_utils import now


def acquire_run(run_id):
    stamp = now()
    try:
        database().domains.update_one(
            {
                "_id": "crawler-lock",
                "$or": [{"expires": {"$lte": stamp}}, {"expires": {"$exists": False}}],
            },
            {
                "$set": {
                    "owner": run_id,
                    "expires": stamp + timedelta(seconds=settings().crawler_lease_seconds),
                }
            },
            upsert=True,
        )
    except DuplicateKeyError:
        return False
    return True


def run_active():
    return (
        database().domains.find_one({"_id": "crawler-lock", "expires": {"$gt": now()}}, {"_id": 1})
        is not None
    )


def release_run(run_id):
    database().domains.update_one(
        {"_id": "crawler-lock", "owner": run_id}, {"$set": {"expires": now()}}
    )


def storage_full():
    stats = database().command("dbStats", scale=1)
    size = max(stats["dataSize"], stats["storageSize"]) + stats["indexSize"]
    return size >= settings().max_database_storage_mb * 1024**2


def reserve_daily_attempt():
    stamp = now()
    key = "quota-" + stamp.date().isoformat()
    try:
        database().domains.update_one(
            {"_id": key, "used": {"$not": {"$gte": settings().crawler_max_pages_per_day}}},
            {"$inc": {"used": 1}},
            upsert=True,
        )
        return True
    except DuplicateKeyError:
        return False
