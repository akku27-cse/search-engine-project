"""Persist the cache generation alongside the MongoDB crawl controls."""

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Event
from uuid import uuid4

from pymongo import ReadPreference, ReturnDocument
from pymongo.write_concern import WriteConcern

from app.database.mongodb_client import database

DOCUMENT = {"_id": "search-index-revision"}
log = logging.getLogger(__name__)
_inside_write = ContextVar("inside_index_write", default=False)
# Scrapy dispatches callbacks in separate contexts inside its dedicated subprocess.
_crawler_batch_active = Event()


def collection():
    return database().domains.with_options(
        read_preference=ReadPreference.PRIMARY, write_concern=WriteConcern(w="majority")
    )


def current():
    row = collection().find_one(DOCUMENT)
    if not row or row.get("crawler") or row.get("writers"):
        return None
    return f"{row['revision']}.{row['sequence']}"


def invalidate():
    # A random generation also separates recreated databases and overlapping deployments.
    revision = uuid4().hex
    row = collection().find_one_and_update(
        DOCUMENT,
        {"$set": {"revision": revision}, "$inc": {"sequence": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return f"{revision}.{row['sequence']}"


def recover_offline():
    """Operator recovery after stopping all index writers and finishing pending removals."""
    collection().update_one(
        DOCUMENT,
        {
            "$unset": {"writers": "", "crawler": ""},
            "$set": {"revision": uuid4().hex},
            "$inc": {"sequence": 1},
        },
    )


@contextmanager
def writing(*, crawler=False):
    if _inside_write.get() or _crawler_batch_active.is_set():
        yield
        return
    token = uuid4().hex
    # The Mongo run lease serializes bounded crawler subprocesses. Its successor
    # can replace a killed crawler's marker. Other writers have independent markers.
    update = {"$set": {"crawler": token}} if crawler else {"$addToSet": {"writers": token}}
    collection().update_one(DOCUMENT, update, upsert=True)
    context_token = _inside_write.set(True)
    if crawler:
        _crawler_batch_active.set()
    try:
        yield
    except Exception:
        # A timed-out write may still commit on the primary. Keep bypassing
        # caches until a successor batch or offline recovery reconciles it.
        log.warning("index_write_interrupted")
        raise
    else:
        revision = uuid4().hex
        match = {**DOCUMENT, "crawler": token} if crawler else {**DOCUMENT, "writers": token}
        end = {"$unset": {"crawler": ""}} if crawler else {"$pull": {"writers": token}}
        collection().update_one(
            match, {**end, "$set": {"revision": revision}, "$inc": {"sequence": 1}}
        )
        log.info(
            "cache_revision_advanced",
            extra={"outcome": "crawl_batch" if crawler else "index_write"},
        )
    finally:
        if crawler:
            _crawler_batch_active.clear()
        _inside_write.reset(context_token)
