from datetime import timedelta

from app.config.application_settings import settings
from app.database.mongodb_client import database
from app.models.crawl_history_model import CrawlRun
from app.utils.datetime_utils import now


def begin(run_id):
    database().crawl_history.insert_one({"_id": run_id, **CrawlRun(started_at=now()).model_dump()})


def record(run_id, **counts):
    database().crawl_history.update_one({"_id": run_id}, {"$inc": counts})


def close(run_id, status):
    return database().crawl_history.find_one_and_update(
        {"_id": run_id},
        {"$set": {"finished_at": now(), "status": status}},
        projection={
            "_id": 0,
            "claimed": 1,
            "indexed": 1,
            "failed": 1,
            "blocked": 1,
            "duplicates": 1,
        },
    )


def interrupt_older_runs(current_run_id):
    cutoff = now() - timedelta(seconds=settings().crawler_lease_seconds)
    database().crawl_history.update_many(
        {"status": "running", "_id": {"$ne": current_run_id}, "started_at": {"$lte": cutoff}},
        {"$set": {"status": "interrupted", "finished_at": now()}},
    )


def recent(offset, limit):
    return list(database().crawl_history.find().sort("started_at", -1).skip(offset).limit(limit))
