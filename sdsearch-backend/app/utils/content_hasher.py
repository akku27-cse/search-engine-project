from hashlib import sha256


def content_hash(text: str) -> str:
    return sha256(text.casefold().encode("utf-8")).hexdigest()
