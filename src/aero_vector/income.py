"""CBSA median household income from the public Census ACS 5-year table B19013, joined to the pairs.

Usage (from the repo root)::

    uv run python -m aero_vector.income --pin    # download once, record the checksums
    uv run python -m aero_vector.income --fetch  # download, verify the checksums

``data/income_pins.json`` holds the source, table, vintage year, the download URLs and each file's
SHA-256. The raw files go to ``data/raw/income/`` (git-ignored). Both downloads come from the open
Census data API (no key or login). The delineation the estimates use must be the one ``geography``
recorded; a mismatch raises instead of being patched.

Each CBSA carries two values: ``metro`` (its own median household income) and ``wider`` (the median
household income of the combined statistical area, CSA, it belongs to; a CBSA in no CSA is its own
wider area, so ``wider`` equals ``metro``). CBSA to CSA membership is read from the Census
delineation file ``geography`` already pins.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx
import openpyxl

from aero_vector.fetch_db1b import FetchError, download
from aero_vector.population import check_delineation, sha256_of

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PINS = ROOT / "data" / "income_pins.json"
DEFAULT_GEOGRAPHY_PINS = ROOT / "data" / "geography_pins.json"
DEFAULT_RAW_DIR = ROOT / "data" / "raw" / "income"
DEFAULT_DELINEATION = ROOT / "data" / "raw" / "geography" / "list1_2023.xlsx"

REASON_NO_METRO = "no usable median household income for this CBSA in the ACS file"
REASON_NO_WIDER = "no usable median household income for this CBSA's combined statistical area"


class IncomeError(Exception):
    """The income files or pins are missing, malformed, or on another delineation."""


def load_pins(path: Path = DEFAULT_PINS) -> dict:
    return json.loads(path.read_text())


def parse_income(path: Path, variable: str = "B19013_001E") -> dict[str, int]:
    """Geography code to median household income from a Census API JSON file.

    The API returns a header row then one row per area; the geography code is the last column. A
    null or non-positive value (the API's suppression sentinels are negative) is left out.
    """
    if not path.exists():
        raise IncomeError(f"missing income file {path} (run --fetch)")
    try:
        rows = json.loads(path.read_text())
        header = rows[0]
        value_col, code_col = header.index(variable), len(header) - 1
    except (ValueError, IndexError, TypeError) as exc:
        raise IncomeError(f"{path.name} is not a Census API table with column {variable}") from exc
    income: dict[str, int] = {}
    for row in rows[1:]:
        try:
            value = int(float(row[value_col]))
        except (TypeError, ValueError):
            continue
        if value > 0:
            income[str(row[code_col]).strip()] = value
    return income


def parse_csa_membership(path: Path) -> dict[str, str]:
    """CBSA code to CSA code from the Census list1 delineation xlsx; CBSAs in no CSA are absent."""
    if not path.exists():
        raise IncomeError(f"missing delineation file {path} (run geography --fetch)")
    sheet = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    rows = sheet.iter_rows(values_only=True)
    header = None
    for row in rows:
        if row and str(row[0]).strip() == "CBSA Code":
            header = [str(c).strip() for c in row]
            break
    if header is None or "CSA Code" not in header:
        raise IncomeError(f"{path.name}: no 'CBSA Code' and 'CSA Code' header row")
    csa_col = header.index("CSA Code")
    membership: dict[str, str] = {}
    for row in rows:
        if not row or row[0] is None or not str(row[0]).strip().isdigit():
            continue
        csa = row[csa_col]
        if csa is not None and str(csa).strip().isdigit():
            membership[str(row[0]).strip()] = str(csa).strip()
    return membership


def load_income(
    pins_path: Path = DEFAULT_PINS,
    raw_dir: Path = DEFAULT_RAW_DIR,
    geography_pins_path: Path = DEFAULT_GEOGRAPHY_PINS,
    delineation_path: Path = DEFAULT_DELINEATION,
) -> tuple[dict[str, int], dict[str, int], dict[str, str], dict]:
    """Verified CBSA income, CSA income, CBSA to CSA membership, and the provenance."""
    pins = load_pins(pins_path)
    check_delineation(pins, geography_pins_path)
    files = {f["role"]: f for f in pins["files"]}
    checksums = {}
    for role in ("cbsa_income", "csa_income"):
        entry = files[role]
        path = raw_dir / entry["name"]
        if not path.exists():
            raise IncomeError(f"missing income file {path} (run --fetch)")
        actual = sha256_of(path)
        if entry.get("sha256") and actual != entry["sha256"]:
            raise IncomeError(
                f"SHA-256 mismatch for {path.name}: {actual} is not {entry['sha256']}"
            )
        checksums[role] = actual
    provenance = {
        "source": pins["source"],
        "table": pins["table"],
        "variable": pins["variable"],
        "vintage_year": pins["year"],
        "urls": {role: files[role]["url"] for role in checksums},
        "sha256": checksums,
        "delineation": pins["delineation"],
    }
    variable = pins["variable"]
    return (
        parse_income(raw_dir / files["cbsa_income"]["name"], variable),
        parse_income(raw_dir / files["csa_income"]["name"], variable),
        parse_csa_membership(delineation_path),
        provenance,
    )


def join_income(
    cbsas: set[str],
    income: dict[str, int],
    csa_income: dict[str, int],
    membership: dict[str, str],
) -> tuple[dict[str, dict[str, int]], list[dict]]:
    """Metro and wider-area income per CBSA of ``cbsas``, and one exclusion row per CBSA without.

    Nothing is filled: a CBSA missing either value is listed with its reason and left out.
    """
    matched: dict[str, dict[str, int]] = {}
    excluded: list[dict] = []
    for cbsa in sorted(cbsas):
        if cbsa not in income:
            excluded.append({"cbsa": cbsa, "reason": REASON_NO_METRO})
            continue
        csa = membership.get(cbsa)
        wider = income[cbsa] if csa is None else csa_income.get(csa)
        if wider is None:
            excluded.append({"cbsa": cbsa, "reason": REASON_NO_WIDER})
            continue
        matched[cbsa] = {"metro": income[cbsa], "wider": wider}
    return matched, excluded


def exclusion_report(cbsas: set[str], excluded: list[dict], provenance: dict) -> dict:
    reasons: dict[str, int] = {}
    for row in excluded:
        reasons[row["reason"]] = reasons.get(row["reason"], 0) + 1
    return {
        "provenance": provenance,
        "cbsas_in_universe": len(cbsas),
        "cbsas_with_income": len(cbsas) - len(excluded),
        "cbsas_excluded": len(excluded),
        "reasons": reasons,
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
    """Download the files; verify their checksums, or with ``pin`` record them in the pins file."""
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
    mode.add_argument("--pin", action="store_true", help="download once, record the checksums")
    mode.add_argument("--fetch", action="store_true", help="download and verify the checksums")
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
