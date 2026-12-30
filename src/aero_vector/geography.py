"""Airport-to-CBSA crosswalk and CBSA-to-CBSA distances, from pinned public inputs.

Usage (from the repo root)::

    uv run python -m aero_vector.geography --pin    # download inputs once, record checksums
    uv run python -m aero_vector.geography --fetch  # download inputs, verify checksums
    uv run python -m aero_vector.geography --build  # raw inputs -> data/geography/ (no network)

``--build`` reads only ``data/raw/geography/`` and writes ``airport_cbsa.csv``,
``cbsa_distance.csv`` and ``provenance.json`` to ``data/geography/``. Rows are sorted and miles
carry three decimals, so rebuilding from the same inputs produces byte-identical files. The
rules (rural airports, territories, same-CBSA pairs) and why they were chosen are in
``docs/geography.md``; ``RULES`` below is the copy recorded in ``provenance.json``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

import httpx
import openpyxl

from aero_vector.fetch_db1b import CHUNK_SIZE, FetchError, download

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PINS = ROOT / "data" / "geography_pins.json"
DEFAULT_RAW_DIR = ROOT / "data" / "raw" / "geography"
DEFAULT_OUT_DIR = ROOT / "data" / "geography"

EARTH_RADIUS_MILES = 3958.7613
# Same-CBSA rule: distance of a CBSA to itself is this fraction of the radius of a circle with
# the CBSA's land area, the usual intra-zonal distance of a gravity model.
INTRA_FACTOR = 0.667
NO_CBSA = "NONE"
TERRITORIES = frozenset({"AS", "GU", "MP", "VI"})

TREATMENT_CBSA = "cbsa"
TREATMENT_RURAL = "rural"
TREATMENT_TERRITORY = "territory"

RULES = {
    "rural": (
        "An airport whose county is in no CBSA is kept in the crosswalk with cbsa NONE and "
        "treatment rural. It is never dropped, and it has no row in the distance file."
    ),
    "territory": (
        "An airport in American Samoa, Guam, the Northern Mariana Islands or the US Virgin "
        "Islands is kept with cbsa NONE and treatment territory, because OMB delineates no "
        "CBSA there. Puerto Rico is delineated, so its airports map to CBSAs like any state."
    ),
    "same_cbsa": (
        "The distance from a CBSA to itself, and so between two airports in one CBSA, is "
        f"{INTRA_FACTOR} * sqrt(land_area / pi), in miles: positive, never missing."
    ),
    "distance": (
        "Other CBSA pairs use the great-circle distance in miles between the CBSAs' Census "
        "internal points, on a sphere of radius "
        f"{EARTH_RADIUS_MILES} miles. One row per unordered pair, cbsa_a <= cbsa_b."
    ),
    "scope": (
        "Airports are the public-use airports with a three-letter FAA identifier in NASR. The "
        "distance file covers the CBSAs that hold at least one such airport."
    ),
}

STATE_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC",
    "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL",
    "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
    "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
    "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK",
    "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC",
    "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT",
    "Virginia": "VA", "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI",
    "Wyoming": "WY", "Puerto Rico": "PR",
}

_COUNTY_SUFFIXES = (
    " CITY AND BOROUGH", " CENSUS AREA", " MUNICIPALITY", " BOROUGH", " PARISH", " COUNTY",
    " MUNICIPIO",
)


class GeographyError(Exception):
    """An input is missing, malformed, or does not line up with another input."""


@dataclass(frozen=True)
class Airport:
    code: str
    state: str
    county: str


@dataclass(frozen=True)
class Cbsa:
    code: str
    title: str
    lat: float
    lon: float
    land_sqmi: float


def norm_county(name: str) -> str:
    """Normalize a county name so NASR ("SUFFOLK") and Census ("Suffolk County") agree."""
    text = name.strip()
    independent_city = text.endswith(" city") or text.upper().endswith("(CITY)")
    text = re.sub(r"\(CITY\)", "", text, flags=re.IGNORECASE).strip().upper()
    text = text.replace(".", "").replace("'", "")
    text = re.sub(r"\bSAINT\b", "ST", text)
    if independent_city:
        return re.sub(r" CITY$", "", text).strip() + " (CITY)"
    for suffix in _COUNTY_SUFFIXES:
        if text.endswith(suffix):
            return text[: -len(suffix)].strip()
    return text


def _zip_text(path: Path, suffix: str) -> io.TextIOWrapper:
    archive = zipfile.ZipFile(path)
    names = [n for n in archive.namelist() if n.lower().endswith(suffix.lower())]
    if not names:
        raise GeographyError(f"{path.name} has no member ending {suffix}")
    return io.TextIOWrapper(archive.open(names[0]), encoding="utf-8-sig", newline="")


def parse_airports(path: Path) -> list[Airport]:
    """Public-use airports with a three-letter FAA identifier, from NASR ``APT_BASE.csv``."""
    seen: dict[str, Airport] = {}
    with _zip_text(path, "APT_BASE.csv") as handle:
        for row in csv.DictReader(handle):
            code = row["ARPT_ID"].strip().upper()
            if row["SITE_TYPE_CODE"].strip() != "A" or row["FACILITY_USE_CODE"].strip() != "PU":
                continue
            if not re.fullmatch(r"[A-Z]{3}", code):
                continue
            seen[code] = Airport(
                code,
                row["STATE_CODE"].strip().upper(),
                row["COUNTY_NAME"].strip(),
            )
    return sorted(seen.values(), key=lambda a: a.code)


def parse_delineation(path: Path) -> dict[tuple[str, str], tuple[str, str]]:
    """Map (state, normalized county) to (CBSA code, CBSA title) from the Census list1 xlsx."""
    sheet = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    rows = sheet.iter_rows(values_only=True)
    header = None
    for row in rows:
        if row and str(row[0]).strip() == "CBSA Code":
            header = [str(c).strip() for c in row]
            break
    if header is None:
        raise GeographyError(f"{path.name}: no 'CBSA Code' header row")
    col = {name: i for i, name in enumerate(header)}
    mapping: dict[tuple[str, str], tuple[str, str]] = {}
    for row in rows:
        if not row or row[0] is None or not str(row[0]).strip().isdigit():
            continue
        state = STATE_ABBR.get(str(row[col["State Name"]]).strip())
        if state is None:
            raise GeographyError(f"unknown state name {row[col['State Name']]!r}")
        key = (state, norm_county(str(row[col["County/County Equivalent"]])))
        mapping[key] = (str(row[0]).strip(), str(row[col["CBSA Title"]]).strip())
    return mapping


def parse_counties(path: Path) -> set[tuple[str, str]]:
    """All (state, normalized county) pairs from the Census counties Gazetteer."""
    counties = set()
    with _zip_text(path, ".txt") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            row = {k.strip(): v.strip() for k, v in row.items()}
            counties.add((row["USPS"], norm_county(row["NAME"])))
    return counties


def parse_cbsas(path: Path, titles: dict[str, str]) -> dict[str, Cbsa]:
    """CBSA internal points and land area from the Census CBSA Gazetteer."""
    cbsas = {}
    with _zip_text(path, ".txt") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            row = {k.strip(): v.strip() for k, v in row.items()}
            code = row["GEOID"]
            cbsas[code] = Cbsa(
                code,
                titles.get(code, row.get("NAME", "")),
                float(row["INTPTLAT"]),
                float(row["INTPTLONG"]),
                float(row["ALAND_SQMI"]),
            )
    return cbsas


def build_crosswalk(
    airports: list[Airport],
    delineation: dict[tuple[str, str], tuple[str, str]],
    counties: set[tuple[str, str]],
) -> list[dict]:
    """One row per airport: CBSA code or NONE, with the treatment that explains it."""
    rows = []
    for airport in airports:
        if airport.state in TERRITORIES:
            rows.append(_row(airport, NO_CBSA, "", TREATMENT_TERRITORY))
            continue
        key = (airport.state, norm_county(airport.county))
        if key in delineation:
            code, title = delineation[key]
            rows.append(_row(airport, code, title, TREATMENT_CBSA))
        elif key in counties:
            rows.append(_row(airport, NO_CBSA, "", TREATMENT_RURAL))
        else:
            raise GeographyError(
                f"airport {airport.code}: county {airport.county!r} in {airport.state} "
                "matches no Census county; fix the name or add an alias"
            )
    return rows


def _row(airport: Airport, cbsa: str, title: str, treatment: str) -> dict:
    return {
        "airport": airport.code,
        "state": airport.state,
        "cbsa": cbsa,
        "cbsa_title": title,
        "treatment": treatment,
    }


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlam / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def same_cbsa_miles(cbsa: Cbsa) -> float:
    return INTRA_FACTOR * math.sqrt(cbsa.land_sqmi / math.pi)


def build_distances(crosswalk: list[dict], cbsas: dict[str, Cbsa]) -> list[dict]:
    """One row per unordered pair of the CBSAs that hold an airport, self pairs included."""
    used = sorted({r["cbsa"] for r in crosswalk if r["cbsa"] != NO_CBSA})
    missing = [c for c in used if c not in cbsas]
    if missing:
        raise GeographyError(f"CBSAs with no Gazetteer entry: {missing}")
    rows = []
    for i, a in enumerate(used):
        for b in used[i:]:
            if a == b:
                miles = same_cbsa_miles(cbsas[a])
            else:
                miles = haversine_miles(
                    cbsas[a].lat, cbsas[a].lon, cbsas[b].lat, cbsas[b].lon
                )
            rows.append({"cbsa_a": a, "cbsa_b": b, "miles": f"{miles:.3f}"})
    return rows


def _write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build(
    pins_path: Path = DEFAULT_PINS,
    raw_dir: Path = DEFAULT_RAW_DIR,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> None:
    """Read the raw inputs and write the crosswalk, the distances and their provenance."""
    pins = json.loads(pins_path.read_text())
    files = {f["role"]: raw_dir / f["name"] for f in pins["files"]}
    for role, path in files.items():
        if not path.exists():
            raise GeographyError(f"missing input {role}: {path} (run --fetch)")
    delineation = parse_delineation(files["delineation"])
    titles = {code: title for code, title in delineation.values()}
    cbsas = parse_cbsas(files["cbsa_gazetteer"], titles)
    crosswalk = build_crosswalk(
        parse_airports(files["airports"]), delineation, parse_counties(files["counties"])
    )
    distances = build_distances(crosswalk, cbsas)

    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(
        out_dir / "airport_cbsa.csv",
        ["airport", "state", "cbsa", "cbsa_title", "treatment"],
        crosswalk,
    )
    _write_csv(out_dir / "cbsa_distance.csv", ["cbsa_a", "cbsa_b", "miles"], distances)
    provenance = {
        "delineation": pins["delineation"],
        "inputs": [
            {"role": f["role"], "url": f["url"], "sha256": _sha256(files[f["role"]])}
            for f in pins["files"]
        ],
        "rules": RULES,
        "rows": {"airport_cbsa": len(crosswalk), "cbsa_distance": len(distances)},
    }
    (out_dir / "provenance.json").write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n"
    )


def fetch(
    pins_path: Path = DEFAULT_PINS,
    raw_dir: Path = DEFAULT_RAW_DIR,
    client: httpx.Client | None = None,
    pin: bool = False,
) -> None:
    """Download every input; verify its checksum, or with ``pin`` record it in the pins file."""
    pins = json.loads(pins_path.read_text())
    unpinned = [f["name"] for f in pins["files"] if not f.get("sha256")]
    if unpinned and not pin:
        raise FetchError(f"pins are incomplete (run with --pin once): {unpinned}")
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=60)
    try:
        for entry in pins["files"]:
            digest = download(
                client, entry["url"], raw_dir / entry["name"], None if pin else entry["sha256"]
            )
            entry["sha256"] = digest
    finally:
        if own:
            client.close()
    if pin:
        pins_path.write_text(json.dumps(pins, indent=2) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pin", action="store_true", help="download once, record checksums")
    mode.add_argument("--fetch", action="store_true", help="download and verify checksums")
    mode.add_argument("--build", action="store_true", help="build the files from raw inputs")
    parser.add_argument("--pins", type=Path, default=DEFAULT_PINS)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)
    try:
        if args.build:
            build(args.pins, args.raw_dir, args.out_dir)
        else:
            fetch(args.pins, args.raw_dir, pin=args.pin)
    except (FetchError, GeographyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
