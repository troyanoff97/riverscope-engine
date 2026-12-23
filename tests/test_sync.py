import asyncio
import json
import sys

import httpx
import pytest

from riverscope import sync


def result(provider, offline=False):
    return httpx.Response(
        200, json={"source": provider, "offline": offline, "items": [{"title": "private metadata"}]}
    )


def test_once_runs_providers_concurrently_and_retries_only_failure(monkeypatch, capsys):
    calls = []
    delays = []
    youtube_done = asyncio.Event()

    async def respond(self, request):
        assert request.method == "POST"
        assert str(request.url) == "http://127.0.0.1:18457/api/streams/sync"
        data = json.loads(request.content)
        pair = data["provider"], data["topic"]
        calls.append(pair)
        if pair == ("kick", "cs2") and calls.count(pair) == 1:
            await asyncio.wait_for(youtube_done.wait(), timeout=2)
            raise httpx.ReadTimeout("private upstream details")
        if pair == ("youtube", "poker"):
            youtube_done.set()
        return result(pair[0])

    async def sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", respond)
    monkeypatch.setattr(sync, "sleep", sleep)
    monkeypatch.setattr(sys, "argv", ["sync", "--once"])
    sync.main()
    assert calls == [
        ("kick", "cs2"),
        ("youtube", "cs2"),
        ("youtube", "poker"),
        ("kick", "poker"),
        ("kick", "cs2"),
    ]
    assert delays == [5]
    log = capsys.readouterr().out
    assert "private" not in log and "state=failed" in log and "state=fresh items=1" in log


def test_retry_budget_and_local_port(monkeypatch, capsys):
    calls = []
    delays = []

    async def respond(self, request):
        assert request.url.host == "127.0.0.1" and request.url.port == 8000
        body = json.loads(request.content)
        provider, topic = body["provider"], body["topic"]
        calls.append((provider, topic))
        if provider == "kick":
            return httpx.Response(503, json={"error": "not_configured"})
        if topic == "cs2":
            return httpx.Response(200, content=b"broken")
        return result(provider, offline=True)

    async def sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", respond)
    monkeypatch.setattr(sync, "sleep", sleep)
    monkeypatch.setattr(sys, "argv", ["sync", "--once", "--port", "8000"])
    with pytest.raises(SystemExit) as exc:
        sync.main()
    assert exc.value.code == 1
    assert calls.count(("kick", "cs2")) == calls.count(("kick", "poker")) == 1
    assert calls.count(("youtube", "cs2")) == calls.count(("youtube", "poker")) == 3
    assert delays == [5, 15]
    assert "state=cached" in capsys.readouterr().out


@pytest.mark.parametrize(("provider", "interval"), [("kick", 300), ("youtube", 900)])
def test_period_accounts_for_request_duration(monkeypatch, provider, interval):
    clock = iter((100, 112))
    monkeypatch.setattr(sync, "monotonic", lambda: next(clock))

    async def refresh(client, source, topic):
        return "fresh", 1

    async def sleep(delay):
        assert delay == interval - 12
        raise asyncio.CancelledError

    monkeypatch.setattr(sync, "refresh", refresh)
    monkeypatch.setattr(sync, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(sync.worker(None, provider, False))


def test_invalid_port_rejected_before_network(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["sync", "--port", "65536"])
    with pytest.raises(SystemExit) as exc:
        sync.main()
    assert exc.value.code == 2
