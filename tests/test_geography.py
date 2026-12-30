import csv
import io
import json
import math
import zipfile
from pathlib import Path

import openpyxl
import pytest

from aero_vector import geography
from aero_vector.geography import (
    NO_CBSA,
    GeographyError,
    build,
    haversine_miles,
    main,
    norm_county,
)

REPO = Path(__file__).resolve().parents[1]
COMMITTED = REPO / "data" / "geography"

# (airport, state, county, treatment)
AIRPORTS = [
    ("JFK", "NY", "QUEENS", "cbsa"),
    ("LGA", "NY", "QUEENS", "cbsa"),
    ("LAX", "CA", "LOS ANGELES", "cbsa"),
    ("ORD", "IL", "COOK", "cbsa"),
    ("IAH", "TX", "HARRIS", "cbsa"),
    ("ATL", "GA", "FULTON", "cbsa"),
    ("MIA", "FL", "MIAMI-DADE", "cbsa"),
    ("SJU", "PR", "SAN JUAN", "cbsa"),
    ("OTZ", "AK", "NORTHWEST ARCTIC", "rural"),
    ("GUM", "GU", "GUAM", "territory"),
    ("STT", "VI", "ST THOMAS", "territory"),
]

# CBSA code, title, state, counties, internal point, land area (sq mi)
CBSAS = [
    ("35620", "New York-Newark-Jersey City", "NY", ["Queens County"], 40.71, -74.00, 3450),
    ("31080", "Los Angeles-Long Beach-Anaheim", "CA", ["Los Angeles County"], 34.05, -118.24, 4850),
    ("16980", "Chicago-Naperville-Elgin", "IL", ["Cook County"], 41.88, -87.63, 7000),
    ("26420", "Houston-The Woodlands-Sugar Land", "TX", ["Harris County"], 29.76, -95.37, 8800),
    ("12060", "Atlanta-Sandy Springs-Roswell", "GA", ["Fulton County"], 33.75, -84.39, 8400),
    ("33100", "Miami-Fort Lauderdale-West Palm", "FL", ["Miami-Dade County"], 25.76, -80.19, 5100),
    ("41980", "San Juan-Bayamon-Caguas", "PR", ["San Juan Municipio"], 18.40, -66.06, 900),
]
STATE_NAMES = {v: k for k, v in geography.STATE_ABBR.items()}


def make_inputs(tmp_path: Path, airports=AIRPORTS) -> Path:
    """Write fixture inputs shaped like the real ones; return a pins file."""
    raw = tmp_path / "raw"
    raw.mkdir()

    apt = io.StringIO()
    writer = csv.writer(apt)
    writer.writerow(["ARPT_ID", "SITE_TYPE_CODE", "FACILITY_USE_CODE", "STATE_CODE", "COUNTY_NAME"])
    for code, state, county, _ in airports:
        writer.writerow([code, "A", "PU", state, county])
    writer.writerow(["XYZ", "A", "PR", "NY", "QUEENS"])  # private: skipped
    writer.writerow(["1N7", "A", "PU", "NY", "QUEENS"])  # not three letters: skipped
    writer.writerow(["HLP", "H", "PU", "NY", "QUEENS"])  # heliport: skipped
    with zipfile.ZipFile(raw / "apt.zip", "w") as z:
        z.writestr("APT_BASE.csv", apt.getvalue())

    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["Core Based Statistical Areas (Delineations of July 2023)"])
    sheet.append([])
    sheet.append(
        ["CBSA Code", "CBSA Title", "County/County Equivalent", "State Name", "FIPS County Code"]
    )
    for code, title, state, counties, *_ in CBSAS:
        for county in counties:
            sheet.append([code, title, county, STATE_NAMES[state], "001"])
    sheet.append([])
    sheet.append(["Note: footer text"])
    book.save(raw / "list1.xlsx")

    gaz = "GEOID\tNAME\tALAND_SQMI\tINTPTLAT\tINTPTLONG  \n"
    for code, title, _, _, lat, lon, area in CBSAS:
        gaz += f"{code}\t{title}\t{area}\t{lat}\t{lon}\n"
    with zipfile.ZipFile(raw / "cbsa.zip", "w") as z:
        z.writestr("2023_Gaz_cbsa_national.txt", gaz)

    counties = "USPS\tGEOID\tNAME\n"
    for _code, state, county, _ in airports:
        if state not in geography.TERRITORIES:
            counties += f"{state}\t0\t{county.title()} County\n"
    for _, _, state, names, *_ in CBSAS:
        for name in names:
            counties += f"{state}\t0\t{name}\n"
    with zipfile.ZipFile(raw / "counties.zip", "w") as z:
        z.writestr("2023_Gaz_counties_national.txt", counties)

    pins = {
        "delineation": {"source": "OMB Bulletin 23-01 (fixture)", "date": "2023-07-01"},
        "files": [
            {"role": "airports", "name": "apt.zip", "url": "https://example.test/a",
             "sha256": None},
            {"role": "delineation", "name": "list1.xlsx", "url": "https://example.test/d",
             "sha256": None},
            {"role": "cbsa_gazetteer", "name": "cbsa.zip", "url": "https://example.test/c",
             "sha256": None},
            {"role": "counties", "name": "counties.zip", "url": "https://example.test/k",
             "sha256": None},
        ],
    }
    path = tmp_path / "pins.json"
    path.write_text(json.dumps(pins))
    return path


@pytest.fixture
def built(tmp_path):
    pins = make_inputs(tmp_path)
    out = tmp_path / "out"
    build(pins, tmp_path / "raw", out)
    return pins, out


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def distance_lookup(out: Path) -> dict:
    return {
        (r["cbsa_a"], r["cbsa_b"]): float(r["miles"]) for r in read_csv(out / "cbsa_distance.csv")
    }


def test_crosswalk_one_row_per_airport(built):
    _, out = built
    rows = read_csv(out / "airport_cbsa.csv")
    assert [r["airport"] for r in rows] == sorted(a[0] for a in AIRPORTS)
    by_code = {r["airport"]: r for r in rows}
    assert by_code["JFK"]["cbsa"] == by_code["LGA"]["cbsa"] == "35620"
    assert by_code["MIA"]["cbsa"] == "33100"


def test_distance_rows_are_unique_sorted_pairs(built):
    _, out = built
    rows = read_csv(out / "cbsa_distance.csv")
    pairs = [(r["cbsa_a"], r["cbsa_b"]) for r in rows]
    assert pairs == sorted(pairs)
    assert len(set(pairs)) == len(pairs)
    assert all(a <= b for a, b in pairs)
    n = len(CBSAS)
    assert len(pairs) == n * (n + 1) // 2


def test_provenance_records_vintage(built):
    _, out = built
    prov = json.loads((out / "provenance.json").read_text())
    assert prov["delineation"]["date"] == "2023-07-01"
    assert "OMB Bulletin" in prov["delineation"]["source"]
    assert {i["role"] for i in prov["inputs"]} == {
        "airports", "delineation", "cbsa_gazetteer", "counties"
    }
    assert all(len(i["sha256"]) == 64 for i in prov["inputs"])
    assert set(prov["rules"]) >= {"rural", "territory", "same_cbsa"}


def test_regeneration_is_byte_identical(tmp_path, built):
    pins, out = built
    again = tmp_path / "again"
    build(pins, tmp_path / "raw", again)
    for name in ("airport_cbsa.csv", "cbsa_distance.csv", "provenance.json"):
        assert (out / name).read_bytes() == (again / name).read_bytes()


def test_rural_airport_kept_with_marker(built):
    _, out = built
    rows = {r["airport"]: r for r in read_csv(out / "airport_cbsa.csv")}
    assert rows["OTZ"]["cbsa"] == NO_CBSA
    assert rows["OTZ"]["treatment"] == "rural"
    for airport, _, _, _ in AIRPORTS:
        row = rows[airport]
        assert row["cbsa"] != NO_CBSA or row["treatment"] in {"rural", "territory"}
    assert NO_CBSA not in {c for pair in distance_lookup(out) for c in pair}


def test_unknown_county_is_an_error_not_rural(tmp_path):
    airports = [*AIRPORTS, ("BAD", "NY", "ATLANTIS", "rural")]
    pins = make_inputs(tmp_path, airports)
    counties = tmp_path / "raw" / "counties.zip"
    with zipfile.ZipFile(counties, "w") as z:  # ATLANTIS is not a county
        z.writestr("c.txt", "USPS\tGEOID\tNAME\nNY\t0\tQueens County\n")
    with pytest.raises(GeographyError, match="ATLANTIS"):
        build(pins, tmp_path / "raw", tmp_path / "out")


def test_territory_airports_marked(built):
    _, out = built
    rows = {r["airport"]: r for r in read_csv(out / "airport_cbsa.csv")}
    for code in ("GUM", "STT"):
        assert rows[code]["cbsa"] == NO_CBSA
        assert rows[code]["treatment"] == "territory"
    # Puerto Rico is delineated, so it maps like a state.
    assert rows["SJU"]["cbsa"] == "41980"
    assert rows["SJU"]["treatment"] == "cbsa"


def test_rules_doc_states_treatments(built):
    _, out = built
    doc = (REPO / "docs" / "geography.md").read_text()
    prov = json.loads((out / "provenance.json").read_text())
    for token in ("`rural`", "`territory`", "`NONE`", "Puerto Rico", "0.667"):
        assert token in doc
    for territory in ("American Samoa", "Guam", "Northern Mariana", "Virgin Islands"):
        assert territory in doc
        assert territory in prov["rules"]["territory"]
    assert "Puerto Rico" in prov["rules"]["territory"]


def test_same_cbsa_pair_uses_internal_distance(built):
    _, out = built
    crosswalk = {r["airport"]: r["cbsa"] for r in read_csv(out / "airport_cbsa.csv")}
    assert crosswalk["JFK"] == crosswalk["LGA"]
    cbsa = crosswalk["JFK"]
    miles = distance_lookup(out)[(cbsa, cbsa)]
    assert not math.isnan(miles)
    assert miles == pytest.approx(0.667 * math.sqrt(3450 / math.pi), abs=0.001)
    assert miles > 0


def test_distances_finite_non_negative(built):
    _, out = built
    check_distance_file(read_csv(out / "cbsa_distance.csv"))


def check_distance_file(rows: list[dict]) -> None:
    assert rows
    for r in rows:
        assert r["miles"] != ""
        miles = float(r["miles"])
        assert math.isfinite(miles) and miles >= 0
        if r["cbsa_a"] == r["cbsa_b"]:
            assert miles > 0


# Published great-circle distances between city centers, in miles.
REFERENCE_PAIRS = [
    ("35620", "31080", 2445),  # New York - Los Angeles
    ("16980", "26420", 940),  # Chicago - Houston
    ("12060", "33100", 604),  # Atlanta - Miami
]
TOLERANCE = 0.02


@pytest.mark.parametrize(("a", "b", "reference"), REFERENCE_PAIRS)
def test_reference_pairs(built, a, b, reference):
    _, out = built
    miles = distance_lookup(out)[tuple(sorted((a, b)))]
    assert miles == pytest.approx(reference, rel=TOLERANCE)


def test_haversine_quarter_circumference():
    assert haversine_miles(0, 0, 0, 90) == pytest.approx(
        math.pi / 2 * geography.EARTH_RADIUS_MILES
    )


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Suffolk County", "SUFFOLK"),
        ("SUFFOLK", "SUFFOLK"),
        ("Orleans Parish", "ORLEANS"),
        ("St. Louis County", "ST LOUIS"),
        ("SAINT LOUIS", "ST LOUIS"),
        ("Richmond city", "RICHMOND (CITY)"),
        ("RICHMOND (CITY)", "RICHMOND (CITY)"),
        ("Richmond County", "RICHMOND"),
    ],
)
def test_norm_county(name, expected):
    assert norm_county(name) == expected


def test_main_build_and_missing_input(tmp_path, capsys):
    pins = make_inputs(tmp_path)
    out = tmp_path / "out"
    assert main(["--build", "--pins", str(pins), "--raw-dir", str(tmp_path / "raw"),
                 "--out-dir", str(out)]) == 0
    assert (out / "airport_cbsa.csv").exists()
    assert main(["--build", "--pins", str(pins), "--raw-dir", str(tmp_path / "nope"),
                 "--out-dir", str(out)]) == 1
    assert "missing input" in capsys.readouterr().err


@pytest.mark.skipif(not COMMITTED.exists(), reason="data/geography/ not generated yet")
def test_committed_files_hold_the_invariants():
    check_distance_file(read_csv(COMMITTED / "cbsa_distance.csv"))
    rows = read_csv(COMMITTED / "airport_cbsa.csv")
    assert all(r["cbsa"] != NO_CBSA or r["treatment"] in {"rural", "territory"} for r in rows)
    assert (COMMITTED / "provenance.json").exists()
