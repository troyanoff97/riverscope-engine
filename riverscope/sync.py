"""Refresh the local stream indexes in the foreground."""

import argparse
import asyncio
from asyncio import sleep
from time import monotonic

import httpx

INTERVALS = {"kick": 300, "youtube": 900}


async def refresh(client, provider, topic):
    try:
        # Allow for a hosted collector cold start but bound the whole request.
        async with asyncio.timeout(75):
            response = await client.post(
                "/api/streams/sync", json={"provider": provider, "topic": topic}
            )
        if response.status_code == 503 and response.json() == {"error": "not_configured"}:
            return "unconfigured", 0
        response.raise_for_status()
        data = response.json()
        if data["source"] == provider and isinstance(data["items"], list):
            if data["offline"] is False:
                return "fresh", len(data["items"])
            if data["offline"] is True:
                return "cached", len(data["items"])
    except (TimeoutError, httpx.HTTPError, ValueError, KeyError, TypeError):
        pass
    return "failed", 0


async def worker(client, provider, once):
    while True:
        started = monotonic()
        pending = ["cs2", "poker"]
        failed = False
        for attempt, delay in enumerate((0, 5, 15), 1):
            if delay:
                await sleep(delay)
            retry = []
            for topic in pending:
                state, count = await refresh(client, provider, topic)
                print(f"{provider} {topic} attempt={attempt} state={state} items={count}", flush=True)
                if state == "unconfigured":
                    failed = True
                elif state != "fresh":
                    retry.append(topic)
            pending = retry
            if not pending:
                break
        if once:
            return not failed and not pending
        await sleep(max(0, INTERVALS[provider] - (monotonic() - started)))


async def run(port, once):
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}", timeout=httpx.Timeout(72, connect=3), trust_env=False
    ) as client:
        results = await asyncio.gather(*(worker(client, p, once) for p in INTERVALS))
        return all(results)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--port", type=int, default=18457, help="Local FastAPI port (default 18457)")
    parser.add_argument("--once", action="store_true", help="Refresh all feeds once, including retries")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    try:
        if not asyncio.run(run(args.port, args.once)):
            raise SystemExit(1)
    except KeyboardInterrupt:
        raise SystemExit(130) from None


if __name__ == "__main__":
    main()
