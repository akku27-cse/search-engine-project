from lxml import etree

from app.crawler.link_extractor import links


def locations(response):
    parser = etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False
    )
    root = etree.fromstring(response.body, parser)
    if root.getroottree().docinfo.doctype or etree.QName(root).localname not in {
        "urlset",
        "sitemapindex",
    }:
        return []
    return links(
        response.url,
        (
            loc.text
            for child in root
            if isinstance(child.tag, str)
            for loc in child
            if isinstance(loc.tag, str) and etree.QName(loc).localname == "loc" and loc.text
        ),
    )
