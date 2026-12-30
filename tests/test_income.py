import hashlib
import json
from pathlib import Path

import httpx
import openpyxl
import pytest

from aero_vector import income as inc
from aero_vector import population as pop
from aero_vector.fetch_db1b import FetchError

FIXTURES = Path(__file__).parent / "fixtures"
CBSA_FILE = FIXTURES / "acs_b19013_cbsa_fixture.json"
CSA_FILE = FIXTURES / "acs_b19013_csa_fixture.json"
POP_FIXTURE = FIXTURES / "cbsa_population_fixture.csv"
DELINEATION = {"source": "OMB Bulletin 23-01", "date": "2023-07-01"}


def write_delineation(tmp_path: Path) -> Path:
    """A tiny list1-style workbook: 10000 and 20000 are in CSA 900, 30000 is in none."""
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["List 1. Delineation"])
    sheet.append(["CBSA Code", "CSA Code", "CBSA Title", "State Name"])
    sheet.append(["10000", "900", "Alpha, AA", "Alabama"])
    sheet.append(["10000", "900", "Alpha, AA", "Alabama"])
    sheet.append(["20000", "900", "Beta, BB", "Alabama"])
    sheet.append(["30000", None, "Gamma, CC", "Alabama"])
    sheet.append(["Note: footer row"])
    path = tmp_path / "list1.xlsx"
    book.save(path)
    return path


def write_pins(tmp_path: Path, shas: dict, delineation: dict = DELINEATION) -> Path:
    path = tmp_path / "income_pins.json"
    path.write_text(
        json.dumps(
            {
                "year": 2023,
                "source": "ACS 5-year",
                "table": "B19013",
                "variable": "B19013_001E",
                "delineation": delineation,
                "files": [
                    {
                        "role": "cbsa_income",
                        "name": CBSA_FILE.name,
                        "url": "https://x/cbsa",
                        "sha256": shas.get("cbsa_income"),
                    },
                    {
                        "role": "csa_income",
                        "name": CSA_FILE.name,
                        "url": "https://x/csa",
                        "sha256": shas.get("csa_income"),
                    },
                ],
            }
        )
    )
    return path


def write_geography_pins(tmp_path: Path) -> Path:
    path = tmp_path / "geo.json"
    path.write_text(json.dumps({"delineation": DELINEATION, "files": []}))
    return path


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def good_shas() -> dict:
    return {"cbsa_income": sha(CBSA_FILE), "csa_income": sha(CSA_FILE)}


def test_parse_fixture_row_count_and_no_bad_incomes():
    table = inc.parse_income(CBSA_FILE)
    # Delta has the API's negative suppression sentinel and Epsilon a null: both are left out
    assert table == {"10000": 80000, "20000": 60000, "30000": 45000}
    assert len(table) == 3
    assert all(isinstance(v, int) and v > 0 for v in table.values())


def test_join_keys_match_population_keys():
    income = inc.parse_income(CBSA_FILE)
    population = pop.parse_population(POP_FIXTURE)
    assert set(income) <= set(population)
    assert all(code.isdigit() and len(code) == 5 for code in income)


def test_parse_rejects_a_file_that_is_not_the_table(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('[["NAME","other"],["x","1"]]')
    with pytest.raises(inc.IncomeError, match="not a Census API table"):
        inc.parse_income(bad)
    with pytest.raises(inc.IncomeError, match="missing"):
        inc.parse_income(tmp_path / "nope.json")


def test_csa_membership_is_read_from_the_delineation_file(tmp_path):
    membership = inc.parse_csa_membership(write_delineation(tmp_path))
    assert membership == {"10000": "900", "20000": "900"}


def test_metro_and_wider_values_for_an_endpoint(tmp_path):
    income = inc.parse_income(CBSA_FILE)
    csa_income = inc.parse_income(CSA_FILE)
    membership = inc.parse_csa_membership(write_delineation(tmp_path))
    matched, excluded = inc.join_income({"10000", "20000", "30000"}, income, csa_income, membership)
    assert excluded == []
    # Alpha is in CSA 900: its own income, and the CSA's
    assert matched["10000"] == {"metro": 80000, "wider": 70000}
    assert matched["20000"] == {"metro": 60000, "wider": 70000}
    # Gamma is in no CSA: its wider area is itself
    assert matched["30000"] == {"metro": 45000, "wider": 45000}


def test_join_lists_unmatched_and_never_fills_zero():
    income = inc.parse_income(CBSA_FILE)
    # 40000 has a suppressed value, 99999 no row, 20000's CSA has no value in this table
    matched, excluded = inc.join_income(
        {"10000", "20000", "40000", "99999"}, income, {}, {"20000": "900"}
    )
    assert matched == {"10000": {"metro": 80000, "wider": 80000}}
    assert excluded == [
        {"cbsa": "20000", "reason": inc.REASON_NO_WIDER},
        {"cbsa": "40000", "reason": inc.REASON_NO_METRO},
        {"cbsa": "99999", "reason": inc.REASON_NO_METRO},
    ]
    assert all(v > 0 for row in matched.values() for v in row.values())


def test_exclusion_report_counts_and_is_written(tmp_path):
    excluded = [
        {"cbsa": "40000", "reason": inc.REASON_NO_METRO},
        {"cbsa": "99999", "reason": inc.REASON_NO_METRO},
    ]
    report = inc.exclusion_report({"10000", "40000", "99999"}, excluded, {"table": "B19013"})
    assert report["cbsas_in_universe"] == 3
    assert report["cbsas_with_income"] == 1
    assert report["cbsas_excluded"] == 2
    assert report["reasons"] == {inc.REASON_NO_METRO: 2}
    out = tmp_path / "r" / "x.json"
    inc.write_exclusion_report(out, report)
    assert json.loads(out.read_text()) == report


def test_load_records_source_table_vintage_and_checksums(tmp_path):
    pins = write_pins(tmp_path, good_shas())
    cbsa, csa, membership, provenance = inc.load_income(
        pins, FIXTURES, write_geography_pins(tmp_path), write_delineation(tmp_path)
    )
    assert cbsa["10000"] == 80000 and csa["900"] == 70000 and membership["20000"] == "900"
    assert provenance["table"] == "B19013"
    assert provenance["vintage_year"] == 2023
    assert provenance["sha256"] == good_shas()
    assert provenance["urls"]["csa_income"] == "https://x/csa"


def test_load_rejects_a_checksum_mismatch(tmp_path):
    pins = write_pins(tmp_path, {"cbsa_income": "0" * 64, "csa_income": sha(CSA_FILE)})
    with pytest.raises(inc.IncomeError, match="SHA-256 mismatch"):
        inc.load_income(pins, FIXTURES, write_geography_pins(tmp_path), write_delineation(tmp_path))


def test_delineation_mismatch_is_reported_not_patched(tmp_path):
    other = {"source": "OMB Bulletin 20-01", "date": "2020-03-06"}
    pins = write_pins(tmp_path, good_shas(), other)
    with pytest.raises(pop.PopulationError, match="delineation mismatch"):
        inc.load_income(pins, FIXTURES, write_geography_pins(tmp_path), write_delineation(tmp_path))


def test_repo_pins_record_a_public_acs_table_and_the_geography_delineation():
    pins = inc.load_pins()
    assert pins["table"] == "B19013" and pins["year"] == 2023
    assert {f["role"] for f in pins["files"]} == {"cbsa_income", "csa_income"}
    assert all(f["url"].startswith("https://api.census.gov/") for f in pins["files"])
    assert all("key=" not in f["url"] for f in pins["files"])
    pop.check_delineation(pins)


def test_fetch_needs_a_pin_then_verifies_it(tmp_path):
    bodies = {"/cbsa": CBSA_FILE.read_bytes(), "/csa": CSA_FILE.read_bytes()}
    transport = httpx.MockTransport(
        lambda r: httpx.Response(200, content=bodies[r.url.path])
    )
    client = httpx.Client(transport=transport)
    pins = write_pins(tmp_path, {})
    raw = tmp_path / "raw"
    with pytest.raises(FetchError, match="incomplete"):
        inc.fetch(pins, raw, client)
    inc.fetch(pins, raw, client, pin=True)
    recorded = {f["role"]: f["sha256"] for f in json.loads(pins.read_text())["files"]}
    assert recorded == good_shas()
    inc.fetch(pins, raw, client)
    assert (raw / CBSA_FILE.name).read_bytes() == bodies["/cbsa"]
