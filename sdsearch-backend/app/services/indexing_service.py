from datetime import timedelta
from urllib.parse import urlsplit

from pymongo.errors import DuplicateKeyError

from app.config.application_settings import settings
from app.models.webpage_model import Webpage
from app.repositories import domain_repository, webpage_repository
from app.repositories.index_revision_repository import writing
from app.services.content_quality_service import estimate
from app.utils.content_hasher import content_hash
from app.utils.datetime_utils import now


@writing()
def index(entry, response, extracted, outgoing, snippet_limit):
    config = settings()
    domain = urlsplit(response.url).hostname
    hint = extracted.pop("canonical_hint")
    canonical = hint if hint and urlsplit(hint).hostname == domain else response.url
    normalized = entry["normalized_url"]
    if webpage_repository.removed([normalized, response.url, canonical]):
        webpage_repository.hide(normalized)
        return "removed"
    if len(extracted["content"]) < config.min_indexed_content_length:
        webpage_repository.hide(normalized)
        return "short"
    if not webpage_repository.has_capacity(normalized, config.max_indexed_pages):
        return "capacity"
    stamp = now()
    content = extracted["content"]
    suggestions = (
        [extracted["title"], *extracted["keywords"]] if snippet_limit != 0 else [extracted["title"]]
    )
    page = Webpage(
        url=response.url,
        normalized_url=normalized,
        canonical_url=canonical,
        domain=domain,
        **extracted,
        outgoing_links=outgoing,
        content_hash=content_hash(content),
        content_length=len(content),
        quality_score=estimate(content, extracted["title"], extracted["headings"]),
        authority_score=domain_repository.authority(domain),
        first_crawled_at=stamp,
        last_crawled_at=stamp,
        next_crawl_at=stamp + timedelta(hours=config.crawler_recrawl_interval_hours),
        http_status=response.status,
        snippet_limit=snippet_limit,
        suggestion_terms=list(dict.fromkeys(s.casefold()[:160] for s in suggestions if s)),
    )
    try:
        webpage_repository.save(page)
    except DuplicateKeyError:
        if webpage_repository.removed([normalized, response.url, canonical]):
            return "removed"
        if not webpage_repository.has_hash(page.content_hash):
            raise
        webpage_repository.hide(normalized)
        return "duplicate"
    # A concurrent removal of a redirect target also applies to its aliases.
    if webpage_repository.removed([normalized, response.url, canonical]):
        webpage_repository.hide(normalized)
        return "removed"
    return "indexed"
