import logging
from urllib.parse import urlsplit

from app.config.application_settings import settings
from app.repositories import crawl_history_repository as history
from app.repositories import crawl_queue_repository as queue
from app.repositories import domain_repository, webpage_repository
from app.services import crawler_cache_service
from app.services.indexing_service import index

log = logging.getLogger(__name__)


class MongoDBStoragePipeline:
    def process_item(self, item, spider):
        entry = item["entry"]
        if not queue.is_owned(entry):
            return item
        response = item["response"]
        outgoing = domain_repository.eligible_links(
            item["outgoing"], urlsplit(response.url).hostname
        )
        if entry["depth"] < settings().crawler_max_depth:
            crawler_cache_service.discovered(outgoing, entry["depth"] + 1)
        outcome = "excluded"
        if item["extracted"] is None:
            webpage_repository.exclude_resource(entry["normalized_url"], response.url)
        else:
            if item["snippet_limit"] is not None:
                webpage_repository.restrict_excerpts(response.url, item["snippet_limit"])
            outcome = index(entry, response, item["extracted"], outgoing, item["snippet_limit"])
        if outcome == "removed":
            queue.finish(entry, "blocked", "operator_removal")
            history.record(spider.run_id, blocked=1)
        else:
            if queue.finish(entry, "completed", outcome, retries=0):
                crawler_cache_service.visited(entry["normalized_url"])
            domain_repository.record_success()
            if outcome in {"indexed", "duplicate"}:
                field = "indexed" if outcome == "indexed" else "duplicates"
                history.record(spider.run_id, **{field: 1})
        log.info("page_processed", extra={"outcome": outcome, "run_id": spider.run_id})
        return item
