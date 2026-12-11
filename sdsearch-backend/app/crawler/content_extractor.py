import json
import re

from scrapy.http import HtmlResponse
from trafilatura import extract

from app.config.application_settings import settings
from app.crawler.link_extractor import links
from app.utils.datetime_utils import parse_timestamp
from app.utils.text_normalizer import clean, terms


def directives(response):
    agent = settings().crawler_user_agent.split("/")[0].lower()
    values = []
    for node in response.css("meta[name][content]") if isinstance(response, HtmlResponse) else []:
        if node.attrib["name"].lower() in {"robots", agent}:
            values.append(node.attrib["content"].lower())
    for header in response.headers.getlist("X-Robots-Tag"):
        scope = None
        for token in header.decode("latin-1").lower().split(","):
            target = re.match(r"\s*([a-z][\w*-]*)\s*:\s*(.*)", token)
            if target and target[1] not in {
                "max-snippet",
                "max-image-preview",
                "max-video-preview",
                "unavailable_after",
            }:
                scope, token = target.groups()
            if scope in {None, "*", agent}:
                values.append(token)
    combined = " ".join(values)
    words = set(re.findall(r"[\w-]+", combined))
    limits = [int(n) for n in re.findall(r"\bmax-snippet\s*:\s*(\d{1,8})\b", combined)]
    limit = 0 if "nosnippet" in words else min(limits, default=None)
    return not bool(words & {"noindex", "none"}), not bool(words & {"nofollow", "none"}), limit


def structured_dates(response):
    dates = {}
    # Schema.org dates are accepted only from a page or article object.
    for raw in response.css('script[type="application/ld+json"]::text').getall()[:12]:
        try:
            value = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        nodes = value if isinstance(value, list) else [value]
        for node in nodes[:40]:
            if not isinstance(node, dict):
                continue
            graph = node.get("@graph")
            records = [node, *(graph[:40] if isinstance(graph, list) else [])]
            for record in records:
                if not isinstance(record, dict):
                    continue
                types = record.get("@type", [])
                types = types if isinstance(types, list) else [types]
                if not any(
                    isinstance(t, str)
                    and (t.endswith("Article") or t in {"WebPage", "BlogPosting"})
                    for t in types
                ):
                    continue
                for key in ("datePublished", "dateModified"):
                    stamp = record.get(key)
                    if isinstance(stamp, str) and parse_timestamp(stamp):
                        dates.setdefault(key, stamp)
    return dates


def extract_page(response):
    config = settings()
    dates = structured_dates(response)
    # Honor element-level snippet exclusions throughout all extracted text surfaces.
    for node in response.css("[data-nosnippet], script, style, nav, footer, aside, [hidden]"):
        if node.root is response.selector.root:
            node.root.clear()
        elif node.root.getparent() is not None:
            node.root.drop_tree()
    html = response.selector.get()
    raw = (
        extract(
            html,
            url=response.url,
            include_comments=False,
            include_tables=True,
            favor_precision=True,
            deduplicate=True,
        )
        or ""
    )
    content = clean(" ".join(dict.fromkeys(raw.splitlines())), config.max_indexed_content_length)
    title = clean(response.css("title::text").get(), 300)
    headings = [clean(node.xpath("string(.)").get(), 150) for node in response.css("h1,h2,h3")[:24]]
    meta = {
        (
            n.attrib.get("name") or n.attrib.get("property") or n.attrib.get("itemprop", "")
        ).lower(): n.attrib["content"]
        for n in response.css("meta[content]")
    }
    keywords = [clean(word, 80) for word in meta.get("keywords", "").split(",") if clean(word)]
    keywords = list(dict.fromkeys(keywords or [w for w in terms(title) if len(w) > 2]))[:24]
    hints = links(response.url, response.css("link[rel~=canonical]::attr(href)").getall())
    language = (
        clean(response.css("html::attr(lang)").get() or meta.get("og:locale"), 35)
        .lower()
        .replace("_", "-")
    )
    return {
        "title": title or next((h for h in headings if h), response.url),
        "content": content,
        "description": clean(meta.get("description") or meta.get("og:description"), 600),
        "headings": headings,
        "keywords": keywords,
        "canonical_hint": next(iter(hints), None),
        "language": language if re.fullmatch(r"[a-z]{2,8}(?:-[a-z0-9]{1,8})*", language) else None,
        "published_at": parse_timestamp(
            meta.get("article:published_time")
            or meta.get("datepublished")
            or dates.get("datePublished")
            or response.css('time[itemprop="datePublished"]::attr(datetime)').get()
        ),
        "last_modified_at": parse_timestamp(
            meta.get("article:modified_time")
            or meta.get("datemodified")
            or dates.get("dateModified")
            or response.css('time[itemprop="dateModified"]::attr(datetime)').get()
            or response.headers.get("Last-Modified", b"").decode("ascii", "ignore")
        ),
    }
