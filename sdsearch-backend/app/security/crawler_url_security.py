import ipaddress
import socket
from urllib.parse import urlsplit

from app.utils.url_normalizer import normalize_url


class UnsafeDestination(ValueError):
    """A URL fails the public destination policy."""


def public_address(value: str):
    address = ipaddress.ip_address(value)
    if (
        not address.is_global
        or address.is_multicast
        or address.is_reserved
        or getattr(address, "ipv4_mapped", None)
        or getattr(address, "sixtofour", None)
        or getattr(address, "teredo", None)
        or (address.version == 6 and address in ipaddress.ip_network("64:ff9b::/96"))
        or value in {"168.63.129.16", "100.100.100.200"}
    ):
        raise UnsafeDestination("Restricted network address")


def public_url(value: str) -> str:
    try:
        url = normalize_url(value)
    except (ValueError, UnicodeError) as exc:
        raise UnsafeDestination("Invalid URL") from exc
    host = urlsplit(url).hostname
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".home.arpa")):
        raise UnsafeDestination("Restricted host")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if "." not in host:
            raise UnsafeDestination("A fully qualified domain is required")
    else:
        public_address(str(address))
    return url


def validated_endpoints(host: str, port: int):
    endpoints = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    for _, _, _, _, address in endpoints:
        public_address(address[0])
    return endpoints
