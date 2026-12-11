from urllib.parse import urljoin

from app.config.application_settings import settings
from app.security.crawler_url_security import UnsafeDestination, public_url


def links(base: str, candidates):
    unique = {}
    for href in candidates:
        try:
            url = public_url(urljoin(base, href.strip()))
        except (UnsafeDestination, ValueError):
            continue
        unique[url] = None
        if len(unique) >= settings().crawler_max_links_per_page:
            break
    return list(unique)


def html_links(response):
    anchors = response.css("a[href], link[rel~=sitemap]")
    return links(
        response.url,
        (
            a.attrib["href"]
            for a in anchors
            if a.attrib.get("href") and "nofollow" not in a.attrib.get("rel", "").lower().split()
        ),
    )
