import json
import os
import subprocess
import sys
import uuid
from urllib.parse import urlsplit

from app.config.application_settings import settings
from app.exceptions.application_exceptions import ApplicationError
from app.repositories import crawl_history_repository as history
from app.repositories import crawl_queue_repository as queue
from app.repositories import domain_repository
from app.security.crawler_url_security import public_url
from app.services.statistics_service import readiness


def add_seeds(urls):
    readiness()
    pairs = [(url, public_url(url)) for url in urls]
    for host in {urlsplit(normalized).hostname for _, normalized in pairs}:
        domain_repository.register(host)
    return {"affected": queue.enqueue(pairs, depth=0, priority=10)}


def start(maximum):
    readiness()
    if domain_repository.paused():
        raise ApplicationError(409, "CRAWLER_PAUSED", "Resume the crawler before starting a batch")
    run_id = str(uuid.uuid4())
    config = settings()
    if config.crawler_function_name:
        import boto3

        client = boto3.client("lambda", region_name=config.aws_region)
        client.invoke(
            FunctionName=config.crawler_function_name,
            InvocationType="Event",
            Payload=json.dumps({"id": run_id, "max_pages": maximum}).encode(),
        )
    else:
        if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
            raise ApplicationError(503, "WORKER_UNAVAILABLE", "Crawler dispatch unavailable")
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "scripts.run_local_crawler",
                "--run-id",
                run_id,
                "--max-pages",
                str(maximum),
            ],
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    return {"run_id": run_id}


def pause(value):
    return {"affected": domain_repository.set_paused(value)}


def requeue(url, retry):
    count = queue.reschedule(url, ["failed", "blocked"] if retry else ["completed", "failed"])
    if not count:
        raise ApplicationError(
            409, "URL_NOT_ELIGIBLE", "Queue entry is unavailable for this operation"
        )
    return {"affected": count}


def records(status, offset, limit):
    return [{**row, "id": str(row["_id"])} for row in queue.queue_page(status, offset, limit)]


def runs(offset, limit):
    return [{**row, "id": str(row["_id"])} for row in history.recent(offset, limit)]
