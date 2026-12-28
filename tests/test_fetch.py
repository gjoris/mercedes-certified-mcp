import asyncio

import httpx
import pytest

from mercedes_certified_mcp import fetch


def make(handler, monkeypatch, interval=0.0):
    monkeypatch.setattr(fetch, "MIN_INTERVAL_S", interval)
    return fetch.Fetcher(transport=httpx.MockTransport(handler))


def test_get_sends_plain_user_agent_and_caches(monkeypatch):
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, text="ok")

    f = make(handler, monkeypatch)
    assert asyncio.run(f.get_text("/a", {"x": "1"})) == "ok"

    async def twice():
        return await f.get_text("/a", {"x": "1"})

    assert asyncio.run(twice()) == "ok"
    assert len(seen) == 1
    assert seen[0].headers["User-Agent"] == fetch.USER_AGENT
    assert seen[0].url.params["x"] == "1"


def test_expired_cache_refetches(monkeypatch):
    seen = []
    f = make(lambda req: seen.append(req) or httpx.Response(200, text="ok"), monkeypatch)
    monkeypatch.setattr(fetch, "CACHE_TTL_S", 0.0)
    asyncio.run(f.get_text("/a"))
    asyncio.run(f.get_text("/a"))
    assert len(seen) == 2


def test_concurrent_requests_share_one_download(monkeypatch):
    seen = []
    # a short throttle makes the first request yield, so the second waits on the lock
    f = make(lambda req: seen.append(req) or httpx.Response(200, text="ok"), monkeypatch, interval=0.01)
    f._last = fetch.time.monotonic()

    async def both():
        return await asyncio.gather(f.get_text("/same"), f.get_text("/same"))

    assert asyncio.run(both()) == ["ok", "ok"]
    assert len(seen) == 1


def test_requests_are_throttled(monkeypatch):
    sleeps = []
    real_sleep = asyncio.sleep

    async def fake_sleep(s):
        sleeps.append(s)
        await real_sleep(0)

    monkeypatch.setattr(fetch.asyncio, "sleep", fake_sleep)
    f = make(lambda req: httpx.Response(200, text="ok"), monkeypatch, interval=5.0)

    async def two():
        await f.get_text("/1")
        await f.get_text("/2")

    asyncio.run(two())
    assert len(sleeps) == 1 and 4.0 < sleeps[0] <= 5.0


@pytest.mark.parametrize("status", [404, 503])
def test_http_errors_carry_status(monkeypatch, status):
    f = make(lambda req: httpx.Response(status), monkeypatch)
    with pytest.raises(fetch.FetchError) as e:
        asyncio.run(f.get_text("/x"))
    assert e.value.status == status


def test_oversized_response_is_rejected(monkeypatch):
    monkeypatch.setattr(fetch, "MAX_BYTES", 3)
    f = make(lambda req: httpx.Response(200, text="toolong"), monkeypatch)
    with pytest.raises(fetch.FetchError, match="too large"):
        asyncio.run(f.get_text("/x"))
