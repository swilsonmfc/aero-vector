import hashlib
import json
from pathlib import Path

import httpx
import pytest

from aero_vector import population as pop
from aero_vector.fetch_db1b import FetchError

FIXTURE = Path(__file__).parent / "fixtures" / "cbsa_population_fixture.csv"
DELINEATION = {"source": "OMB Bulletin 23-01", "date": "2023-07-01"}


def write_pins(tmp_path: Path, sha: str | None, delineation: dict = DELINEATION) -> Path:
    path = tmp_path / "pins.json"
    path.write_text(
        json.dumps(
            {
                "year": 2023,
                "source": "Census",
                "column": "POPESTIMATE2023",
                "delineation": delineation,
                "files": [
                    {
                        "role": "population",
                        "name": FIXTURE.name,
                        "url": "https://x/p.csv",
                        "sha256": sha,
                    }
                ],
            }
        )
    )
    return path


def write_geography_pins(tmp_path: Path) -> Path:
    path = tmp_path / "geo.json"
    path.write_text(json.dumps({"delineation": DELINEATION, "files": []}))
    return path


def fixture_sha() -> str:
    return hashlib.sha256(FIXTURE.read_bytes()).hexdigest()


def test_parse_keeps_only_cbsa_rows_with_positive_population():
    assert pop.parse_population(FIXTURE) == {"10000": 1004000, "20000": 502000, "30000": 50400}


def test_parse_rejects_a_file_without_the_columns(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n")
    with pytest.raises(pop.PopulationError, match="lacks"):
        pop.parse_population(bad)
    with pytest.raises(pop.PopulationError, match="missing"):
        pop.parse_population(tmp_path / "nope.csv")


def test_join_matches_and_lists_unmatched_cbsa():
    table = pop.parse_population(FIXTURE)
    # 40000 has a zero population row, 99999 has no row at all
    matched, excluded = pop.join_population({"10000", "20000", "40000", "99999"}, table)
    assert matched == {"10000": 1004000, "20000": 502000}
    assert [e["cbsa"] for e in excluded] == ["40000", "99999"]
    assert all(e["reason"] == pop.REASON_NO_POPULATION for e in excluded)


def test_same_cbsa_pair_counts_its_cbsa_once():
    table = pop.parse_population(FIXTURE)
    cbsas = {c for pair in [("10000", "10000"), ("10000", "20000")] for c in pair}
    matched, excluded = pop.join_population(cbsas, table)
    assert matched == {"10000": 1004000, "20000": 502000}
    assert excluded == []


def test_exclusion_report_counts_and_is_written(tmp_path):
    report = pop.exclusion_report(
        {"10000", "99999"}, [{"cbsa": "99999", "reason": pop.REASON_NO_POPULATION}], {"url": "u"}
    )
    assert report["cbsas_in_universe"] == 2
    assert report["cbsas_with_population"] == 1
    assert report["cbsas_excluded"] == 1
    assert report["reasons"] == {pop.REASON_NO_POPULATION: 1}
    out = tmp_path / "r" / "x.json"
    pop.write_exclusion_report(out, report)
    assert json.loads(out.read_text()) == report


def test_load_records_source_vintage_and_checksum(tmp_path):
    pins = write_pins(tmp_path, fixture_sha())
    table, provenance = pop.load_population(pins, FIXTURE.parent, write_geography_pins(tmp_path))
    assert table["20000"] == 502000
    assert provenance["url"] == "https://x/p.csv"
    assert provenance["vintage_year"] == 2023
    assert provenance["sha256"] == fixture_sha()


def test_load_rejects_a_checksum_mismatch(tmp_path):
    pins = write_pins(tmp_path, "0" * 64)
    with pytest.raises(pop.PopulationError, match="SHA-256 mismatch"):
        pop.load_population(pins, FIXTURE.parent, write_geography_pins(tmp_path))


def test_delineation_mismatch_is_reported_not_patched(tmp_path):
    other = {"source": "OMB Bulletin 20-01", "date": "2020-03-06"}
    pins = write_pins(tmp_path, fixture_sha(), other)
    with pytest.raises(pop.PopulationError, match="delineation mismatch"):
        pop.load_population(pins, FIXTURE.parent, write_geography_pins(tmp_path))


def test_repo_pins_record_a_public_url_and_the_geography_delineation():
    pins = pop.load_pins()
    assert pins["files"][0]["url"].startswith("https://www2.census.gov/")
    pop.check_delineation(pins)
    assert "data/raw/" in (Path(__file__).parents[1] / ".gitignore").read_text()


def test_fetch_needs_a_pin_then_verifies_it(tmp_path):
    body = FIXTURE.read_bytes()
    transport = httpx.MockTransport(lambda r: httpx.Response(200, content=body))
    client = httpx.Client(transport=transport)
    pins = write_pins(tmp_path, None)
    raw = tmp_path / "raw"
    with pytest.raises(FetchError, match="incomplete"):
        pop.fetch(pins, raw, client)
    pop.fetch(pins, raw, client, pin=True)
    assert json.loads(pins.read_text())["files"][0]["sha256"] == fixture_sha()
    pop.fetch(pins, raw, client)
    assert (raw / FIXTURE.name).read_bytes() == body
