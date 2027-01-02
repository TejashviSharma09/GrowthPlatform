"""Bounded GET-only loopback load; run solely against synthetic local services."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, HTTPRedirectHandler, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def run(path, seconds, rate, workers):
    url = "http://127.0.0.1:8000" + path
    samples = []
    failures = 0

    def one():
        start = time.monotonic()
        try:
            with build_opener(ProxyHandler({}), NoRedirect()).open(url, timeout=3) as response:
                response.read(1024 * 1024)
                ok = response.status == 200
        except (OSError, URLError):
            ok = False
        return (time.monotonic() - start) * 1000, ok

    start = time.monotonic()
    # At most one second's batch is outstanding; no unbounded queue.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for second in range(seconds):
            if second:
                time.sleep(max(0, start + second - time.monotonic()))
            for latency, ok in pool.map(lambda _: one(), range(rate)):
                samples.append(latency)
                failures += not ok
    # Count the full requested observation window, not only the final batch start.
    time.sleep(max(0, start + seconds - time.monotonic()))
    elapsed = time.monotonic() - start
    p95 = sorted(samples)[math.ceil(len(samples) * .95) - 1]
    result = {
        "requests": len(samples), "elapsed_seconds": round(elapsed, 2),
        "achieved_rps": round(len(samples) / elapsed, 2),
        "target_rps": rate, "p95_ms": round(p95, 2),
        "unexpected_error_rate": failures / len(samples),
        "pass": p95 < 500 and failures / len(samples) < .01 and len(samples) / elapsed >= rate * .9,
    }
    print(json.dumps(result, indent=2))
    return result["pass"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=15, choices=range(1, 901), metavar="1..900")
    parser.add_argument("--rate", type=int, default=5, choices=range(1, 51), metavar="1..50")
    parser.add_argument("--workers", type=int, default=5, choices=range(1, 11), metavar="1..10")
    parser.add_argument("--path", choices=("/health/live", "/health/ready"), default="/health/ready")
    parser.add_argument("--synthetic-only", action="store_true", required=True)
    args = parser.parse_args()
    raise SystemExit(0 if run(args.path, args.seconds, args.rate, args.workers) else 1)
