from datetime import datetime
from urllib.parse import urlsplit

from app.config.application_settings import settings
from app.database.mongodb_client import database
from app.models.domain_model import Domain
from app.utils.datetime_utils import now


def register(host: str):
    document = Domain(host=host, discovered_at=now()).model_dump()
    database().domains.update_one({"host": host}, {"$setOnInsert": document}, upsert=True)


def permits(host: str) -> bool:
    domain = database().domains.find_one({"host": host}, {"allowed": 1})
    return domain.get("allowed", False) if domain else settings().crawler_discover_external_domains


def eligible_links(urls: list[str], source: str) -> list[str]:
    db = database()
    hosts = {urlsplit(url).hostname for url in urls}
    known = {
        d["host"]: d["allowed"]
        for d in db.domains.find({"host": {"$in": list(hosts)}}, {"host": 1, "allowed": 1})
    }
    allowed = set()
    for host in hosts:
        if not known.get(host, settings().crawler_discover_external_domains):
            continue
        if host not in known:
            register(host)
        if host != source:
            db.domains.update_one(
                {"host": host, "inbound_domains.63": {"$exists": False}},
                {"$addToSet": {"inbound_domains": source}},
            )
        allowed.add(host)
    return [url for url in urls if urlsplit(url).hostname in allowed]


def pause_until(host: str, until: datetime):
    register(host)
    database().domains.update_one({"host": host}, {"$max": {"retry_after": until}})
    database().crawl_queue.update_many(
        {"domain": host, "status": "pending", "next_eligible_at": {"$lt": until}},
        {"$set": {"next_eligible_at": until}},
    )


def cooldown(host: str):
    document = database().domains.find_one({"host": host}, {"retry_after": 1}) or {}
    return document.get("retry_after")


def record_success():
    database().domains.update_one(
        {"_id": "crawler-control"}, {"$max": {"last_successful_crawl_at": now()}}
    )


def authority(host: str) -> float:
    domain = database().domains.find_one({"host": host}, {"inbound_domains": 1}) or {}
    count = len(domain.get("inbound_domains", []))
    return 0.5 if not count else 0.5 + 0.5 * count / (count + 8)


def paused() -> bool:
    control = database().domains.find_one({"_id": "crawler-control"}, {"paused": 1}) or {}
    return not settings().crawler_enabled or control.get("paused", False)


def set_paused(value: bool):
    result = database().domains.update_one(
        {"_id": "crawler-control"}, {"$set": {"paused": value}}, upsert=True
    )
    return result.modified_count + int(result.upserted_id is not None)
