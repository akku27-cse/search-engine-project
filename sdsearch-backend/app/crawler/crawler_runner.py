import argparse
import logging
import subprocess
import sys
import time
import uuid

from pymongo.errors import DuplicateKeyError

from app.config.application_settings import settings
from app.config.logging_configuration import configure_logging, request_id

log = logging.getLogger("app.crawler.crawler_runner")


def command(run_id, maximum, deadline):
    return [
        sys.executable,
        "-m",
        "app.crawler.crawler_runner",
        "--run-id",
        run_id,
        "--max-pages",
        str(maximum),
        "--deadline",
        str(deadline),
    ]


def run_bounded(run_id=None, max_pages=None, remaining=None):
    config = settings()
    run_id = str(run_id or uuid.uuid4())
    maximum = max(
        1, min(int(max_pages or config.crawler_max_pages_per_run), config.crawler_max_pages_per_run)
    )
    budget = min(
        config.crawler_run_seconds,
        remaining - 5 if remaining is not None else config.crawler_run_seconds,
    )
    if budget < 8:
        return {"run_id": run_id, "status": "deadline"}
    child = subprocess.Popen(command(run_id, maximum, time.time() + budget - 3))
    try:
        child.wait(timeout=budget)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=3)
        log.warning("crawl_budget_expired")
        return {"run_id": run_id, "status": "deadline"}
    if child.returncode:
        raise RuntimeError("Crawler process failed")
    return {"run_id": run_id, "status": "finished"}


def execute(run_id, maximum, deadline):
    from scrapy.crawler import CrawlerProcess
    from scrapy.settings import Settings

    from app.crawler import crawler_settings
    from app.crawler.spiders.web_crawler_spider import WebCrawlerSpider
    from app.repositories import crawl_history_repository as history
    from app.repositories import crawl_queue_repository as queue
    from app.repositories.crawler_control_repository import acquire_run, release_run
    from app.services.statistics_service import readiness

    started = time.monotonic()
    request_id.set(run_id)
    readiness()
    try:
        history.begin(run_id)
    except DuplicateKeyError:
        log.info("crawl_event_already_recorded")
        return
    if not acquire_run(run_id):
        history.close(run_id, "worker_busy")
        log.info("crawler_already_running")
        return
    try:
        history.interrupt_older_runs(run_id)
        queue.recover()
        options = Settings()
        options.setmodule(crawler_settings)
        process = CrawlerProcess(options, install_root_handler=False)
        # Scrapy installs its own logger levels when it creates the process.
        configure_logging()
        crawler = process.create_crawler(WebCrawlerSpider)
        errors = []
        process.crawl(crawler, run_id=run_id, maximum=maximum, deadline=deadline).addErrback(
            errors.append
        )
        from twisted.internet import reactor

        reactor.callLater(max(0, deadline - time.time()), process.stop)
        process.start(install_signal_handlers=False)
        if errors or not crawler.spider or crawler.spider.fatal:
            raise RuntimeError("Crawler execution failed")
        outcome = "deadline" if time.time() >= deadline else crawler.spider.scheduler.reason
        counts = history.close(run_id, outcome)
        log.info(
            "crawl_finished",
            extra={
                "outcome": outcome,
                "counts": counts,
                "duration_ms": round((time.monotonic() - started) * 1000, 3),
            },
        )
    except Exception:
        history.close(run_id, "failed")
        raise
    finally:
        release_run(run_id)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--max-pages", type=int, required=True)
    parser.add_argument("--deadline", type=float, required=True)
    args = parser.parse_args()
    configure_logging()
    try:
        execute(
            args.run_id, min(args.max_pages, settings().crawler_max_pages_per_run), args.deadline
        )
    except Exception as exc:
        log.error("crawler_process_failed", extra={"error_type": type(exc).__name__})
        sys.exit(1)


if __name__ == "__main__":
    main()
