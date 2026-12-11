import gzip
import http.client
import io
import socket
import ssl
import time
from urllib.parse import urlsplit

from scrapy.http import Headers, HtmlResponse, Response, TextResponse
from twisted.internet.threads import deferToThread

from app.config.application_settings import settings
from app.security.crawler_url_security import (
    UnsafeDestination,
    public_url,
    validated_endpoints,
)

HTML = {"text/html", "application/xhtml+xml"}
XML = {"application/xml", "text/xml", "application/sitemap+xml"}
TLS = ssl.create_default_context()


def limited_gzip(body: bytes, maximum: int) -> bytes:
    with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
        decoded = stream.read(maximum + 1)
    if len(decoded) > maximum:
        raise UnsafeDestination("Decoded response exceeds size limit")
    return decoded


def connect(host, port, secure, deadline):
    endpoints = validated_endpoints(host, port)
    for family, kind, protocol, _, address in endpoints:
        sock = socket.socket(family, kind, protocol)
        try:
            sock.settimeout(max(0.1, deadline - time.monotonic()))
            sock.connect(address)
            return TLS.wrap_socket(sock, server_hostname=host) if secure else sock
        except ssl.SSLError:
            sock.close()
            raise
        except OSError:
            sock.close()
            if time.monotonic() >= deadline:
                break
    raise OSError("No reachable validated endpoint")


class PinnedDownloadHandler:
    def download_request(self, request, spider):
        return deferToThread(self.fetch, request)

    def fetch(self, request):
        config = settings()
        url = public_url(request.url)
        parts = urlsplit(url)
        secure = parts.scheme == "https"
        port = 443 if secure else 80
        started = time.monotonic()
        deadline = started + config.crawler_request_timeout
        maximum = config.max_response_size_bytes
        # Supplying the connected socket prevents HTTPConnection from resolving the hostname again.
        connection = http.client.HTTPConnection(
            parts.hostname, port, timeout=config.crawler_request_timeout
        )
        try:
            transport = connect(parts.hostname, port, secure, deadline)
            connection.sock = transport
            target = parts.path + ("?" + parts.query if parts.query else "")
            connection.request(
                "GET",
                target,
                headers={
                    "Host": parts.netloc,
                    "User-Agent": config.user_agent,
                    "Accept": "text/html, application/xml, text/plain, */*;q=0.1",
                    "Accept-Encoding": "gzip",
                    "Connection": "close",
                },
            )
            response = connection.getresponse()
            headers = Headers()
            for key, value in response.getheaders():
                headers.appendlist(key, value.encode("latin-1"))
            request.meta["download_latency"] = time.monotonic() - started
            base = {"url": url, "status": response.status, "headers": headers, "request": request}
            if response.status < 200 or response.status >= 300:
                return Response(**base)
            mime = response.getheader("Content-Type", "").split(";")[0].strip().lower()
            robots = request.meta.get("robots_request", False)
            zipped_xml = mime in {"application/gzip", "application/x-gzip"} and parts.path.endswith(
                ".gz"
            )
            if (robots and mime != "text/plain") or (
                not robots and mime not in HTML | XML and not zipped_xml
            ):
                raise UnsafeDestination("Unsupported response type")
            if response.length is not None and response.length > maximum:
                raise UnsafeDestination("Response exceeds size limit")
            chunks = bytearray()
            while len(chunks) <= maximum:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Request deadline exceeded")
                # getresponse() can detach a close-delimited socket into the response.
                if transport.fileno() >= 0:
                    transport.settimeout(remaining)
                chunk = response.read1(min(65536, maximum + 1 - len(chunks)))
                if not chunk:
                    break
                chunks.extend(chunk)
            if len(chunks) > maximum:
                raise UnsafeDestination("Response exceeds size limit")
            body = bytes(chunks)
            encoding = response.getheader("Content-Encoding", "identity").strip().lower()
            if encoding == "gzip" or (zipped_xml and encoding == "identity"):
                body = limited_gzip(body, maximum)
                headers.pop("Content-Encoding", None)
            elif encoding != "identity":
                raise UnsafeDestination("Unsupported response encoding")
            response_type = HtmlResponse if mime in HTML else TextResponse
            return response_type(**base, body=body)
        finally:
            connection.close()
