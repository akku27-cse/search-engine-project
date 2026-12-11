def unique_candidates(rows):
    hashes, canonical_urls = set(), set()
    for row in rows:
        digest, canonical = row.get("content_hash"), row.get("canonical_url") or row["url"]
        if (digest and digest in hashes) or canonical in canonical_urls:
            continue
        if digest:
            hashes.add(digest)
        canonical_urls.add(canonical)
        yield row
