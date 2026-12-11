from scrapy.http import HtmlResponse

from app.crawler.content_extractor import directives, extract_page
from app.crawler.link_extractor import html_links, links
from app.crawler.sitemap_parser import locations


class ContentProcessingPipeline:
    def process_item(self, item, spider):
        response = item["response"]
        indexable, follow, limit = directives(response)
        html = isinstance(response, HtmlResponse)
        item["outgoing"] = []
        if follow:
            discovered = html_links(response) if html else locations(response)
            item["outgoing"] = links(
                response.url, [*response.meta.get("sitemaps", []), *discovered]
            )
        item["extracted"] = extract_page(response) if html and indexable else None
        item["snippet_limit"] = limit
        return item
