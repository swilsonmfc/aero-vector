import csv
import io
import json
import math
import random
import zipfile
from pathlib import Path

import pytest

from aero_vector import market_size as ms

CBSAS = ["10100", "20200", "30300", "40400", "50500", "60600", "70700", "80800", "90900"]


def all_pairs(cbsas=CBSAS):
    return [(a, b) for i, a in enumerate(cbsas) for b in cbsas[i + 1 :]]


def test_scale_up_by_sampling_rate():
    target = ms.build_target({("A", "B"): 7.0}, [("A", "B")], sample_rate=0.1)
    assert target == {("A", "B"): 70.0}
    assert ms.build_target({("A", "B"): 7.0}, [("A", "B")], sample_rate=1.0)[("A", "B")] == 7.0


def test_bad_sample_rate_rejected():
    with pytest.raises(ms.MarketSizeError):
        ms.build_target({}, [("A", "B")], sample_rate=0)


def test_zero_rule_pair_with_no_passengers_is_zero_not_missing():
    universe = [("A", "B"), ("A", "C")]
    target = ms.build_target({("A", "B"): 3.0}, universe)
    assert set(target) == set(universe)
    assert target[("A", "C")] == 0


def test_count_pairs_undirected_and_drops_unmapped_and_same_cbsa():
    crosswalk = {"JFK": "1", "LGA": "1", "LAX": "2"}
    markets = [
        ("JFK", "LAX", 1.0),
        ("LAX", "LGA", 2.0),  # reverse direction lands on the same undirected pair
        ("JFK", "LGA", 5.0),  # same CBSA: dropped
        ("JFK", "OTZ", 4.0),  # OTZ in no CBSA: dropped
    ]
    assert ms.count_pairs(markets, crosswalk) == {("1", "2"): 3.0}


def test_universe_is_undirected_distinct_cbsas(tmp_path: Path):
    path = tmp_path / "d.csv"
    path.write_text("cbsa_a,cbsa_b,miles\n1,1,5.000\n1,2,100.000\n1,3,200.000\n2,2,6.000\n")
    assert ms.universe_pairs(path) == [("1", "2"), ("1", "3")]


def coupon_zip(path: Path, rows: list[tuple]) -> None:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["ItinID", "MktID", "SeqNum", "Origin", "Dest", "Passengers"])
    writer.writerows(rows)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("coupon.csv", out.getvalue())


def test_read_markets_joins_coupons_in_sequence(tmp_path: Path):
    path = tmp_path / "c.zip"
    coupon_zip(
        path,
        [
            (1, 11, 2, "DEN", "LAX", "1.00"),  # out of order on purpose
            (1, 11, 1, "JFK", "DEN", "1.00"),
            (2, 22, 1, "ATL", "ORD", "2.00"),
        ],
    )
    assert sorted(ms.read_markets(path)) == [("ATL", "ORD", 2.0), ("JFK", "LAX", 1.0)]


def test_metrics_match_hand_computed_values():
    # errors (pred - true): 0, 3, -2 -> mse 13/3, mae 5/3
    got = ms.metrics([10.0, 0.0, 4.0], [10.0, 3.0, 2.0])
    assert got["mse"] == pytest.approx(13 / 3)
    assert got["mae"] == pytest.approx(5 / 3)
    # log1p errors: 0, log(4), log(3) - log(5)
    e = [0.0, math.log(4), math.log(3) - math.log(5)]
    assert got["log_mse"] == pytest.approx(sum(x * x for x in e) / 3)
    assert got["log_mae"] == pytest.approx(sum(abs(x) for x in e) / 3)


def test_negative_prediction_floored_on_log_scale():
    got = ms.metrics([0.0], [-5.0])
    assert got["log_mse"] == 0 and got["log_mae"] == 0
    assert got["mae"] == 5


def make_target(seed=1):
    rng = random.Random(seed)
    return {p: float(rng.randint(0, 1000)) for p in all_pairs()}


def test_report_has_repeats_mean_and_std():
    report = ms.run_report(make_target(), seed=3, repeats=10)
    random_part = report["random_pairs"]
    assert random_part["repeats"] == 10
    assert len(random_part["test_pairs"]) == 10
    for name in ms.METRIC_NAMES:
        assert set(random_part["metrics"][name]) == {"mean", "std"}


def test_fewer_than_ten_repeats_rejected():
    with pytest.raises(ms.MarketSizeError):
        ms.run_report(make_target(), repeats=9)


def test_same_seed_gives_identical_numbers():
    target = make_target()
    assert ms.run_report(target, seed=5) == ms.run_report(target, seed=5)
    assert ms.run_report(target, seed=5) != ms.run_report(target, seed=6)


def test_holdout_cbsas_never_appear_in_training():
    pairs = all_pairs()
    for seed in range(20):
        train, test = ms.cbsa_holdout_split(pairs, random.Random(seed), 0.4)
        assert test
        held = {c for p in test for c in p}
        trained = {c for p in train for c in p}
        assert not held & trained
        assert not set(train) & set(test)


def test_random_split_partitions_pairs():
    pairs = all_pairs()
    train, test = ms.random_split(pairs, random.Random(0), 0.25)
    assert sorted(train + test) == pairs
    assert len(test) == round(len(pairs) * 0.25)


def test_end_to_end_writes_versioned_files(tmp_path: Path):
    geo = tmp_path / "geo"
    geo.mkdir()
    airports = {"AAA": "1", "BBB": "2", "CCC": "3", "DDD": "4"}
    with (geo / "airport_cbsa.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["airport", "state", "cbsa", "cbsa_title", "treatment"])
        for code, cbsa in airports.items():
            writer.writerow([code, "XX", cbsa, "", "cbsa"])
    with (geo / "cbsa_distance.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["cbsa_a", "cbsa_b", "miles"])
        cbsas = sorted(set(airports.values()))
        for i, a in enumerate(cbsas):
            for b in cbsas[i:]:
                writer.writerow([a, b, "1.000"])
    raw = tmp_path / "raw"
    raw.mkdir()
    name = "Origin_and_Destination_Survey_DB1BCoupon_2023_1.zip"
    coupon_zip(raw / name, [(1, 1, 1, "AAA", "BBB", "2.00"), (2, 1, 1, "BBB", "AAA", "1.00")])
    pins = tmp_path / "pins.json"
    pins.write_text(json.dumps({"year": 2023, "vintage": "2026-01-01", "files": [{"name": name}]}))

    def run(out):
        return ms.build_all(2023, 4, 10, 0.1, pins, raw, geo, out)

    report = run(tmp_path / "out1")
    assert report["year"] == 2023 and report["seed"] == 4 and report["schema_version"] == 1
    assert report["pair_universe"] == {
        "directed": False,
        "pairs": 6,
        "pairs_with_passengers": 1,
        "pairs_zero": 5,
    }
    rows = list(csv.DictReader((tmp_path / "out1" / "market_size_target_2023.csv").open()))
    assert len(rows) == 6
    by_pair = {(r["cbsa_a"], r["cbsa_b"]): float(r["passengers"]) for r in rows}
    assert by_pair[("1", "2")] == pytest.approx(30.0)
    assert by_pair[("3", "4")] == 0
    saved = json.loads((tmp_path / "out1" / "market_size_report_2023.json").read_text())
    assert saved == report
    again = run(tmp_path / "out2")
    assert again == report
    assert (tmp_path / "out1" / "market_size_report_2023.json").read_bytes() == (
        tmp_path / "out2" / "market_size_report_2023.json"
    ).read_bytes()


def test_wrong_year_rejected(tmp_path: Path):
    pins = tmp_path / "pins.json"
    pins.write_text(json.dumps({"year": 2022, "files": []}))
    assert ms.main(["--year", "2023", "--pins", str(pins)]) == 1
