"""CBSA population from the public Census Bureau estimates, joined to the pair universe.

Usage (from the repo root)::

    uv run python -m aero_vector.population --pin    # download once, record the checksum
    uv run python -m aero_vector.population --fetch  # download, verify the checksum

``data/population_pins.json`` holds the source URL, the vintage year, the column used and the
file's SHA-256. The raw file goes to ``data/raw/population/`` (git-ignored). The delineation the
estimates use must be the one ``geography`` recorded; a mismatch raises instead of being patched.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

import httpx

from aero_vector.fetch_db1b import CHUNK_SIZE, FetchError, download

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PINS = ROOT / "data" / "population_pins.json"
DEFAULT_GEOGRAPHY_PINS = ROOT / "data" / "geography_pins.json"
DEFAULT_RAW_DIR = ROOT / "data" / "raw" / "population"

CBSA_LSADS = frozenset({"Metropolitan Statistical Area", "Micropolitan Statistical Area"})
REASON_NO_POPULATION = "no population row for this CBSA code in the Census estimates file"
REASON_NOT_POSITIVE = "population value is missing or not positive"


class PopulationError(Exception):
    """The population file or pins are missing, malformed, or on another delineation."""


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_pins(path: Path = DEFAULT_PINS) -> dict:
    return json.loads(path.read_text())


def check_delineation(pins: dict, geography_pins_path: Path = DEFAULT_GEOGRAPHY_PINS) -> None:
    """The population estimates must use the CBSA delineation the geography files use."""
    geography = json.loads(geography_pins_path.read_text())["delineation"]
    if pins["delineation"] != geography:
        raise PopulationError(
            f"delineation mismatch: population is on {pins['delineation']}, "
            f"geography is on {geography}"
        )


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def parse_population(path: Path, column: str = "POPESTIMATE2023") -> dict[str, int]:
    """CBSA code to population from the Census file; county and division rows are skipped.

    A CBSA row whose value is missing or not positive is left out (it then shows up in the
    exclusion report as having no usable population).
    """
    if not path.exists():
        raise PopulationError(f"missing population file {path} (run --fetch)")
    rows = csv.DictReader(io.StringIO(_decode(path.read_bytes()), newline=""))
    if rows.fieldnames is None or not {"CBSA", "LSAD", column} <= set(rows.fieldnames):
        raise PopulationError(f"{path.name} lacks the CBSA, LSAD and {column} columns")
    population: dict[str, int] = {}
    for row in rows:
        if row["LSAD"].strip() not in CBSA_LSADS:
            continue
        try:
            value = int(float(row[column]))
        except ValueError:
            continue
        if value > 0:
            population[row["CBSA"].strip()] = value
    return population


def load_population(
    pins_path: Path = DEFAULT_PINS,
    raw_dir: Path = DEFAULT_RAW_DIR,
    geography_pins_path: Path = DEFAULT_GEOGRAPHY_PINS,
) -> tuple[dict[str, int], dict]:
    """Verified population table and its provenance (url, vintage year, checksum)."""
    pins = load_pins(pins_path)
    check_delineation(pins, geography_pins_path)
    entry = pins["files"][0]
    path = raw_dir / entry["name"]
    if not path.exists():
        raise PopulationError(f"missing population file {path} (run --fetch)")
    actual = sha256_of(path)
    if entry.get("sha256") and actual != entry["sha256"]:
        raise PopulationError(
            f"SHA-256 mismatch for {path.name}: {actual} is not {entry['sha256']}"
        )
    provenance = {
        "source": pins["source"],
        "url": entry["url"],
        "vintage_year": pins["year"],
        "column": pins["column"],
        "sha256": actual,
        "delineation": pins["delineation"],
    }
    return parse_population(path, pins["column"]), provenance


def join_population(
    cbsas: set[str], population: dict[str, int]
) -> tuple[dict[str, int], list[dict]]:
    """Population per CBSA of ``cbsas``, and one exclusion row per CBSA with none."""
    matched = {c: population[c] for c in sorted(cbsas) if c in population}
    excluded = [
        {"cbsa": c, "reason": REASON_NO_POPULATION} for c in sorted(cbsas) if c not in population
    ]
    return matched, excluded


def exclusion_report(cbsas: set[str], excluded: list[dict], provenance: dict) -> dict:
    return {
        "provenance": provenance,
        "cbsas_in_universe": len(cbsas),
        "cbsas_with_population": len(cbsas) - len(excluded),
        "cbsas_excluded": len(excluded),
        "reasons": {REASON_NO_POPULATION: len(excluded)},
        "excluded": excluded,
    }


def write_exclusion_report(path: Path, report: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


def fetch(
    pins_path: Path = DEFAULT_PINS,
    raw_dir: Path = DEFAULT_RAW_DIR,
    client: httpx.Client | None = None,
    pin: bool = False,
) -> None:
    """Download the file; verify its checksum, or with ``pin`` record it in the pins file."""
    pins = load_pins(pins_path)
    unpinned = [f["name"] for f in pins["files"] if not f.get("sha256")]
    if unpinned and not pin:
        raise FetchError(f"pins are incomplete (run with --pin once): {unpinned}")
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=60)
    try:
        for entry in pins["files"]:
            entry["sha256"] = download(
                client, entry["url"], raw_dir / entry["name"], None if pin else entry["sha256"]
            )
    finally:
        if own:
            client.close()
    if pin:
        pins_path.write_text(json.dumps(pins, indent=2) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pin", action="store_true", help="download once, record the checksum")
    mode.add_argument("--fetch", action="store_true", help="download and verify the checksum")
    parser.add_argument("--pins", type=Path, default=DEFAULT_PINS)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    args = parser.parse_args(argv)
    try:
        fetch(args.pins, args.raw_dir, pin=args.pin)
    except FetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
