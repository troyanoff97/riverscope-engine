"""Fetch a publisher's manifest, RSS and live MP3 over pinned HTTPS."""

import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
from contextlib import closing, contextmanager

_LOCAL = {
    "alt",
    "arpa",
    "corp",
    "example",
    "home",
    "internal",
    "intranet",
    "invalid",
    "lan",
    "local",
    "localdomain",
    "localhost",
    "onion",
    "private",
    "test",
}
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
# Azure exposes its platform services at a globally numbered address.
_AZURE_PLATFORM = ipaddress.ip_address("168.63.129.16")


def _hostname(host: str) -> str:
    if not isinstance(host, str) or not host.isascii() or len(host) > 253:
        raise ValueError("Invalid publisher hostname")
    labels = host.lower().split(".")
    if (
        len(labels) < 2
        or not re.fullmatch("[a-z]{2,63}", labels[-1])
        or labels[-1] in _LOCAL
        or any(not _LABEL.fullmatch(label) or label.startswith("xn--") for label in labels)
    ):
        raise ValueError("Invalid publisher hostname")
    return host.lower()


def origin(host: str) -> str:
    return f"https://{_hostname(host)}"


def validate_path(path: str) -> str:
    if (
        not isinstance(path, str)
        or len(path) > 1024
        or not re.fullmatch(r"/[a-zA-Z0-9_./~-]*", path)
        or "//" in path
        or any(part in {".", ".."} for part in path.split("/"))
    ):
        raise ValueError("Invalid publisher path")
    return path


def _public_ipv4(host: str) -> str:
    # Use an absolute name so DNS search suffixes cannot change the destination.
    answers = socket.getaddrinfo(host + ".", 443, type=socket.SOCK_STREAM)
    address = None
    for family, _, _, _, sockaddr in answers:
        ip = ipaddress.ip_address(sockaddr[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved or ip == _AZURE_PLATFORM:
            raise ValueError("Non-public publisher address")
        if family == socket.AF_INET and address is None:
            address = str(ip)
    if address is None:
        raise ValueError("Publisher requires public IPv4")
    return address


class _PinnedHTTPS(http.client.HTTPConnection):
    default_port = 443

    def connect(self):
        address = _public_ipv4(self.host)
        # Connect to the checked IP once, preserving the hostname for SNI, TLS and Host.
        context = ssl.create_default_context()
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
            raw.settimeout(self.timeout)
            raw.connect((address, 443))
            self.sock = context.wrap_socket(raw, server_hostname=self.host)


@contextmanager
def _get(host, path, *mimes):
    with closing(_PinnedHTTPS(_hostname(host), timeout=5)) as connection:
        try:
            connection.request("GET", path, headers={"Accept": ", ".join(mimes)})
            # getresponse may hand the socket to the response and clear connection.sock.
            sock = connection.sock
            response = connection.getresponse()
        except (OSError, http.client.HTTPException):
            raise OSError("Publisher request failed") from None
        with response:
            if (
                response.status != 200
                or len(response.headers.get_all("Content-Type", [])) != 1
                or response.headers.get_content_type() not in mimes
                or response.getheader("Content-Encoding", "identity").lower() != "identity"
            ):
                raise ValueError("Unexpected publisher response")
            yield response, sock


def _document(host, path, limit, *mimes):
    deadline = time.monotonic() + 8
    with _get(host, path, *mimes) as (response, sock):
        charset = response.headers.get_content_charset("utf-8")
        if charset not in {"utf-8", "utf8"}:
            raise ValueError("Expected UTF-8 publisher document")
        if response.length and response.length > limit:
            raise ValueError("Oversized publisher document")
        data = bytearray()
        while not response.isclosed():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Publisher document timed out")
            sock.settimeout(min(5, remaining))
            chunk = response.read1(min(65536, limit + 1 - len(data)))
            if time.monotonic() >= deadline:
                raise TimeoutError("Publisher document timed out")
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > limit:
                raise ValueError("Oversized publisher document")
        if response.length:
            raise ValueError("Incomplete publisher document")
    return bytes(data)


def rss(host: str, path: str) -> bytes:
    data = _document(
        host, validate_path(path), 512 << 10, "application/rss+xml", "application/xml", "text/xml"
    )
    if b"\0" in data:
        raise ValueError("Invalid publisher feed")
    data.decode("utf-8")
    return data


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate manifest key")
    return result


def _invalid_number(_):
    raise ValueError("Non-finite manifest number")


def manifest(host: str) -> dict:
    data = _document(host, "/.well-known/riverscope.json", 8192, "application/json")
    try:
        result = json.loads(
            data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_invalid_number
        )
    except (ValueError, RecursionError):
        raise ValueError("Invalid publisher manifest") from None
    if isinstance(result, dict):
        return result
    raise ValueError("Expected publisher manifest object")


@contextmanager
def audio(host: str, path: str):
    with _get(host, validate_path(path), "audio/mpeg") as (response, _):
        yield response
