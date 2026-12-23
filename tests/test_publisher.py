import http.client
import io
import socket
import ssl
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from riverscope import publisher

HOST = "radio.example.com"


@pytest.mark.parametrize(
    "host",
    [
        None,
        "",
        "localhost",
        "a.localhost",
        "node.local",
        "a.internal",
        "node.home.arpa",
        "127.0.0.1",
        "127.1",
        "2130706433",
        "0x7f.0x1",
        "[::1]",
        "user:pw@" + HOST,
        HOST + ":443",
        "https://" + HOST,
        HOST + "/abc",
        HOST + "#fragment",
        HOST + "?q=1",
        HOST + "\r\n",
        HOST + ".",
        "-a.com",
        "a-.com",
        "a..com",
        "xn--e1afmkfd.com",
        "радио.com",
        "K.com",
        "a" * 64 + ".com",
        "a." * 126 + "com",
    ],
)
def test_reject_host(host):
    with pytest.raises(ValueError):
        publisher.origin(host)


@pytest.mark.parametrize(
    "path",
    [
        None,
        "",
        "stream",
        "//host/path",
        "/a//b",
        "/..",
        "/a/./b",
        "/../b",
        "/%2e%2e",
        "/a?key=value",
        "/a#x",
        "/a\\b",
        "/a\n",
        "/a b",
        "/:80",
        "/аудио",
        "/" + "a" * 1024,
    ],
)
def test_reject_path(path):
    with pytest.raises(ValueError):
        publisher.validate_path(path)


def dns(*addresses):
    return [
        (socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))
        for ip in addresses
    ]


@pytest.fixture
def network(monkeypatch):
    net = MagicMock()
    net.resolve.return_value = dns("8.8.8.8", "2606:4700:4700::1111")
    monkeypatch.setattr(socket, "getaddrinfo", net.resolve)
    monkeypatch.setattr(socket, "socket", net.socket)
    net.socket.return_value.__enter__.return_value = net.raw
    net.tls.return_value = net.stream
    monkeypatch.setattr(ssl.SSLContext, "wrap_socket", net.tls)
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:8080")

    def respond(body=b"{}", mime="application/json", status=200, headers=""):
        head = f"HTTP/1.1 {status} Example\r\nContent-Type: {mime}\r\n{headers}\r\n"
        net.stream.makefile.return_value = io.BytesIO(head.encode() + body)

    net.respond = respond
    return net


@pytest.mark.parametrize(
    "bad",
    [
        "0.0.0.0",
        "127.0.0.1",
        "10.1.2.3",
        "169.254.169.254",
        "100.64.0.1",
        "168.63.129.16",
        "224.0.0.1",
        "240.0.0.1",
        "::1",
        "ff02::1",
        "fd00::1",
        "::ffff:127.0.0.1",
    ],
)
def test_reject_mixed_dns_before_connect(network, bad):
    network.resolve.return_value = dns("8.8.8.8", bad)
    with pytest.raises(ValueError):
        publisher.manifest(HOST)
    network.socket.assert_not_called()


def test_pinned_https_manifest(network):
    assert publisher.origin(HOST.upper()) == "https://" + HOST
    network.resolve.side_effect = [dns("8.8.8.8"), dns("127.0.0.1")]
    network.respond(b'{"ok":true}'.ljust(8192), "Application/JSON; charset=UTF-8")
    assert publisher.manifest(HOST.upper()) == {"ok": True}
    network.resolve.assert_called_once_with(HOST + ".", 443, type=socket.SOCK_STREAM)
    network.raw.settimeout.assert_called_once_with(5)
    network.raw.connect.assert_called_once_with(("8.8.8.8", 443))
    network.tls.assert_called_once_with(network.raw, server_hostname=HOST)
    request = network.stream.sendall.call_args.args[0]
    assert request.startswith(b"GET /.well-known/riverscope.json HTTP/1.1\r\n")
    assert b"Host: radio.example.com\r\n" in request
    assert b"Accept: application/json\r\n" in request
    network.stream.close.assert_called()


@pytest.mark.parametrize(
    "body",
    [
        b"{}",
        b"{}".ljust(8193),
        b"null",
        b"[]",
        b'{"a":1,"a":2}',
        b'{"a":{"b":1,"b":2}}',
        b'{"a":NaN}',
        b'{"a":"\xff"}',
        b'{"a":' + b"[" * 2000,
    ],
)
def test_invalid_manifest(network, body):
    network.respond(body, headers="Content-Length: 9\r\n" if body == b"{}" else "")
    with pytest.raises(ValueError):
        publisher.manifest(HOST)


@pytest.mark.parametrize("status, mime", [(301, "audio/mpeg"), (200, "text/html"), (206, "audio/mpeg")])
def test_no_redirects_or_wrong_media(network, status, mime):
    network.respond(mime=mime, status=status, headers="Location: https://other.example.com/\r\n")
    with pytest.raises(ValueError), publisher.audio(HOST, "/live"):
        pytest.fail("unexpected stream")
    assert network.resolve.call_count == 1
    network.stream.close.assert_called()


def test_audio_is_streamed_and_closed(network):
    network.respond(
        b"9\r\nlive-data\r\n0\r\n\r\n", "audio/mpeg", headers="Transfer-Encoding: chunked\r\n"
    )
    with publisher.audio(HOST, "/streams/live_1-~.mp3") as response:
        assert isinstance(response, http.client.HTTPResponse)
        assert response.read(4) == b"live"
    assert response.closed
    assert network.stream.sendall.call_args.args[0].startswith(b"GET /streams/live_1-~.mp3 ")


def test_no_sensitive_error_on_tls_failure(network):
    network.tls.side_effect = ssl.SSLCertVerificationError("sensitive")
    with pytest.raises(OSError, match="^Publisher request failed$"):
        publisher.manifest(HOST)
    network.stream.sendall.assert_not_called()


@pytest.mark.parametrize("mime", ["application/rss+xml", "application/xml", "text/xml; charset=UTF-8"])
def test_rss_returns_original_utf8_bytes_without_parsing(network, mime):
    source = "Прямой эфир".encode().ljust(512 << 10)
    network.respond(source, mime)
    assert publisher.rss(HOST, "/shows/feed.xml") == source
    request = network.stream.sendall.call_args.args[0]
    assert request.startswith(b"GET /shows/feed.xml HTTP/1.1\r\n")
    assert b"Accept: application/rss+xml, application/xml, text/xml\r\n" in request
    network.tls.assert_called_once_with(network.raw, server_hostname=HOST)
    network.stream.close.assert_called()


@pytest.mark.parametrize(
    "body, mime, status, headers",
    [
        (b"x", "text/html", 200, ""),
        (b"x", "text/xml; charset=iso-8859-1", 200, ""),
        (b"\xff", "text/xml", 200, ""),
        (b"<\0x\0", "text/xml", 200, ""),
        (b"x", "text/xml", 302, "Location: https://other.example.com/\r\n"),
        (b"x", "text/xml", 200, "Content-Encoding: gzip\r\n"),
        (b"x", "text/xml", 200, "Content-Length: 20\r\n"),
        (b"x", "text/xml", 200, "Content-Length: 524289\r\n"),
        (b"x" * 524289, "application/rss+xml", 200, ""),
    ],
    ids=["html", "charset", "utf8", "nul", "redirect", "gzip", "truncated", "length", "oversized"],
)
def test_rss_rejects_invalid_responses(network, body, mime, status, headers):
    network.respond(body, mime, status, headers)
    with pytest.raises(ValueError):
        publisher.rss(HOST, "/feed.xml")
    assert network.resolve.call_count == 1
    network.stream.close.assert_called()


def test_rss_validates_paths_before_resolving(network):
    with pytest.raises(ValueError):
        publisher.rss(HOST, "//another.example.com")
    network.resolve.assert_not_called()


@pytest.mark.parametrize("feed", [False, True])
def test_document_deadline_applies_to_trickling_responses(network, monkeypatch, feed):
    # Header processing and the first chunk use 7 s. The second arrives too late.
    clock = iter([10, 13, 17, 17, 18.1])
    monkeypatch.setattr(publisher, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    network.respond(
        b"1\r\n{\r\n1\r\n}\r\n0\r\n\r\n",
        "text/xml" if feed else "application/json",
        headers="Transfer-Encoding: chunked\r\n",
    )
    with pytest.raises(TimeoutError):
        if feed:
            publisher.rss(HOST, "/feed")
        else:
            publisher.manifest(HOST)
    network.stream.settimeout.assert_called_with(1)
    network.stream.close.assert_called()
