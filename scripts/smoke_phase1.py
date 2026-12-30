"""Local HTTP smoke test. Requires running API and web; DB may be unavailable."""
import argparse
import json
from urllib.error import HTTPError
from urllib.request import urlopen


def get(url: str) -> tuple[int, str]:
    try:
        with urlopen(url, timeout=20) as response:
            return response.status, response.read().decode()
    except HTTPError as response:
        return response.code, response.read().decode()


def check(db_ready: bool) -> None:
    status, body = get("http://127.0.0.1:3000/")
    assert status == 200 and "GrowthPlatform" in body, status
    for base in ("http://127.0.0.1:8000/health", "http://127.0.0.1:3000/api/health"):
        status, body = get(f"{base}/live")
        assert (status, json.loads(body)) == (200, {"status": "ok"})
        status, body = get(f"{base}/ready")
        expected = (200, {"status": "ok"}) if db_ready else (503, {"status": "unavailable"})
        assert (status, json.loads(body)) == expected, (base, status)
    status, _ = get("http://127.0.0.1:3000/api/health/invalid")
    assert status == 404
    print("Phase 1 HTTP smoke passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-ready", action="store_true")
    check(parser.parse_args().db_ready)
