"""Fetch one year of BTS DB1B (coupon, market, ticket) from pinned URLs.

Usage (from the repo root)::

    uv run python -m aero_vector.fetch_db1b --year 2023      # download and verify
    uv run python -m aero_vector.fetch_db1b --year 2023 --pin  # record checksums and vintage

``data/db1b_pins.json`` holds the year, vintage, and each file's URL and SHA-256. The fetch
refuses to run when ``--year`` disagrees with the recorded year, or when a file is not pinned
yet. ``--pin`` downloads each file once and writes its checksum and the pin date as the vintage;
review and commit the result. Downloads stream in fixed-size chunks and a file only appears in
the raw directory after its length and checksum check out.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import httpx

CHUNK_SIZE = 1024 * 1024
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PINS = ROOT / "data" / "db1b_pins.json"
DEFAULT_RAW_DIR = ROOT / "data" / "raw"
DEFAULT_YEAR = 2023


class FetchError(Exception):
    """A download or pin check failed."""


def load_pins(path: Path) -> dict:
    return json.loads(path.read_text())


def check_year(pins: dict, year: int) -> None:
    if pins["year"] != year:
        raise FetchError(f"configured year {year} but pins record year {pins['year']}")


def download(
    client: httpx.Client,
    url: str,
    dest: Path,
    expected_sha256: str | None,
    chunk_size: int = CHUNK_SIZE,
) -> str:
    """Stream ``url`` to ``dest`` in chunks; return the SHA-256 hex digest.

    With ``expected_sha256`` set, a length or checksum mismatch raises ``FetchError`` and
    leaves nothing at ``dest``.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    digest = hashlib.sha256()
    written = 0
    try:
        with client.stream("GET", url) as response:
            response.raise_for_status()
            expected_len = response.headers.get("content-length")
            with part.open("wb") as out:
                for chunk in response.iter_bytes(chunk_size):
                    out.write(chunk)
                    digest.update(chunk)
                    written += len(chunk)
        if expected_len is not None and written != int(expected_len):
            raise FetchError(f"truncated download of {url}: got {written} of {expected_len} bytes")
        actual = digest.hexdigest()
        if expected_sha256 is not None and actual != expected_sha256:
            raise FetchError(
                f"SHA-256 mismatch for {url}: expected {expected_sha256}, got {actual}"
            )
        part.replace(dest)
        return actual
    except httpx.HTTPError as exc:
        raise FetchError(f"download of {url} failed: {exc}") from exc
    finally:
        part.unlink(missing_ok=True)


def fetch(
    year: int,
    pins_path: Path = DEFAULT_PINS,
    raw_dir: Path = DEFAULT_RAW_DIR,
    client: httpx.Client | None = None,
    chunk_size: int = CHUNK_SIZE,
) -> list[Path]:
    pins = load_pins(pins_path)
    check_year(pins, year)
    unpinned = [f["name"] for f in pins["files"] if not f.get("sha256")]
    if unpinned or not pins.get("vintage"):
        raise FetchError(f"pins are incomplete (run with --pin once): {unpinned or 'no vintage'}")
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=60)
    try:
        return [
            _fetch_one(client, f, raw_dir, chunk_size) for f in pins["files"]
        ]
    finally:
        if own:
            client.close()


def _fetch_one(client: httpx.Client, entry: dict, raw_dir: Path, chunk_size: int) -> Path:
    dest = raw_dir / entry["name"]
    download(client, entry["url"], dest, entry["sha256"], chunk_size)
    return dest


def pin(
    year: int,
    pins_path: Path = DEFAULT_PINS,
    raw_dir: Path = DEFAULT_RAW_DIR,
    client: httpx.Client | None = None,
    chunk_size: int = CHUNK_SIZE,
    today: date | None = None,
) -> dict:
    """Download every file once and record its SHA-256 and the vintage in the pins file."""
    pins = load_pins(pins_path)
    check_year(pins, year)
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=60)
    try:
        for entry in pins["files"]:
            entry["sha256"] = download(
                client, entry["url"], raw_dir / entry["name"], None, chunk_size
            )
    finally:
        if own:
            client.close()
    pins["vintage"] = (today or date.today()).isoformat()
    pins_path.write_text(json.dumps(pins, indent=2) + "\n")
    return pins


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--year", type=int, default=DEFAULT_YEAR)
    parser.add_argument("--pins", type=Path, default=DEFAULT_PINS)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--pin", action="store_true", help="record checksums and vintage")
    args = parser.parse_args(argv)
    try:
        if args.pin:
            pin(args.year, args.pins, args.raw_dir)
        else:
            fetch(args.year, args.pins, args.raw_dir)
    except FetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
