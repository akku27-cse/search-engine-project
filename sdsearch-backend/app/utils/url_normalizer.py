import ipaddress
import re
from urllib.parse import quote, urlsplit, urlunsplit

HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")


def normalize_host(host: str) -> str:
    host = host.rstrip(".").lower()
    if "%" in host or not host:
        raise ValueError("Invalid host")
    try:
        return ipaddress.ip_address(host).compressed
    except ValueError:
        host = host.encode("idna").decode("ascii")
    if len(host) > 253 or not all(HOST_LABEL.fullmatch(label) for label in host.split(".")):
        raise ValueError("Invalid host")
    return host


def encode_component(value: str, safe: str) -> str:
    if re.search(r"%(?![a-fA-F0-9]{2})", value):
        raise ValueError("Malformed URL encoding")

    def normalize_escape(match):
        character = chr(int(match[1], 16))
        return character if character in UNRESERVED else "%" + match[1].upper()

    return quote(re.sub(r"%([a-fA-F0-9]{2})", normalize_escape, value), safe=safe + "%")


def normalize_url(value: str) -> str:
    if len(value) > 2048 or "\\" in value or any(ord(c) < 33 or ord(c) == 127 for c in value):
        raise ValueError("Invalid URL")
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
        raise ValueError("A public HTTP or HTTPS URL is required")
    if parts.port not in {None, 443 if parts.scheme == "https" else 80}:
        raise ValueError("Unsupported port")
    host = normalize_host(parts.hostname)
    if ":" in host:
        host = f"[{host}]"
    path = encode_component(parts.path or "/", "/:@!$&'()*+,;=")
    segments = []
    for segment in path.split("/")[1:]:
        if segment == "..":
            if segments:
                segments.pop()
        elif segment != ".":
            segments.append(segment)
    path = "/" + "/".join(segments)
    if parts.path.endswith(("/.", "/..")) and not path.endswith("/"):
        path += "/"
    query = encode_component(parts.query, "/?:@!$&'()*+,;=")
    normalized = urlunsplit((parts.scheme, host, path, query, ""))
    if len(normalized) > 2048:
        raise ValueError("URL exceeds storage limit")
    return normalized
