import json
import math
from pathlib import Path

import pytest

from aero_vector import gravity_baseline as gb
from aero_vector import gravity_population as gp

CBSAS = [f"{i}0000" for i in range(1, 11)]
PAIRS = [(a, b) for i, a in enumerate(CBSAS) for b in CBSAS[i + 1 :]]
POPS = {c: 100_000 * (1 + (i * 7) % 10) ** 2 for i, c in enumerate(CBSAS)}


def miles(pair):
    return 100.0 + 37.0 * (CBSAS.index(pair[0]) + 3 * CBSAS.index(pair[1]))


def law(pair):
    return 1e-4 * (POPS[pair[0]] * POPS[pair[1]]) ** 0.8 * miles(pair) ** -1.2


def make_inputs():
    target = {p: law(p) for p in PAIRS}
    return gb.assemble_inputs(target, {p: miles(p) for p in PAIRS})


def test_population_fit_recovers_a_gravity_law():
    inputs = make_inputs()
    params, predict = gp.fit_population(inputs, POPS, PAIRS)
    assert params["alpha"] == pytest.approx(0.8)
    assert params["decay"] == pytest.approx(1.2)
    assert params["scale"] == pytest.approx(1e-4, rel=1e-6)
    assert predict(PAIRS[5]) == pytest.approx(law(PAIRS[5]))


def test_same_cbsa_pair_gets_a_prediction():
    inputs = {("10000", "10000"): (5.0, 10.0), **make_inputs()}
    _, predict = gp.fit_population(inputs, POPS, PAIRS)
    assert predict(("10000", "10000")) > 0


def test_degenerate_fit_is_a_clear_error():
    inputs = make_inputs()
    with pytest.raises(gb.GravityError):
        gp.fit_population(inputs, POPS, PAIRS[:2])
    flat = {c: 1000 for c in CBSAS}
    with pytest.raises(gb.GravityError, match="degenerate"):
        gp.fit_population(inputs, flat, PAIRS)


def test_run_fit_adds_population_beside_the_baselines_on_the_same_split():
    inputs = make_inputs()
    base = gb.run_fit(inputs, seed=1)
    results = gp.run_fit(inputs, POPS, seed=1)
    for name in ("distance_only", "constant_mass"):
        assert results["variants"][name] == base["variants"][name]
    block = results["variants"]["population"]
    assert block["heldout_pairs"] == base["heldout_pairs"]
    assert block["distance_only_same_pairs"] == {
        k: base["variants"]["distance_only"][k] for k in ("mse", "mae", "log_mse", "log_mae")
    }
    for name in ("mse", "mae", "log_mse", "log_mae"):
        assert block["gain_over_distance_only"][name] == pytest.approx(
            block["distance_only_same_pairs"][name] - block[name]
        )
        assert block["beats_distance_only"][name] is True


def test_holdout_split_scores_every_variant_with_whole_cbsas_held_out():
    results = gp.run_fit(make_inputs(), POPS, seed=0)
    holdout = results["holdout_cbsas"]
    assert holdout["heldout_pairs"] > 0
    assert set(holdout["variants"]) == {"distance_only", "constant_mass", "population"}
    for variant in holdout["variants"].values():
        assert variant["mse"] >= 0 and variant["log_mae"] >= 0
        assert variant["heldout_pairs"] == holdout["heldout_pairs"]


def test_metrics_use_the_shared_metric_code():
    inputs = make_inputs()
    results = gp.run_fit(inputs, POPS, seed=2)
    from random import Random

    from aero_vector import market_size as ms

    train, test = ms.random_split(sorted(inputs), Random(2))
    _, predict = gp.fit_population(inputs, POPS, train)
    expected = ms.metrics([inputs[p][1] for p in test], [predict(p) for p in test])
    got = results["variants"]["population"]
    assert (got["mse"], got["mae"]) == (expected["mse"], expected["mae"])


def test_pairs_without_population_are_not_scored_and_are_counted():
    inputs = make_inputs()
    partial = {c: v for c, v in POPS.items() if c != CBSAS[0]}
    results = gp.run_fit(inputs, partial, seed=0)
    block = results["variants"]["population"]
    assert block["heldout_pairs"] + block["heldout_pairs_without_population"] == (
        results["heldout_pairs"]
    )
    assert block["parameters"]["train_pairs_with_population"] < block["parameters"]["train_pairs"]


def test_a_variant_that_does_not_beat_the_baseline_says_so():
    # target unrelated to population: only distance matters, with a linear-in-ln(miles) shape
    target = {p: 5000.0 - 600.0 * math.log(miles(p)) for p in PAIRS}
    inputs = gb.assemble_inputs(target, {p: miles(p) for p in PAIRS})
    block = gp.run_fit(inputs, POPS, seed=0)["variants"]["population"]
    assert block["beats_distance_only"]["mse"] is False
    assert block["gain_over_distance_only"]["mse"] < 0


def test_same_seed_gives_identical_results():
    inputs = make_inputs()
    assert gp.run_fit(inputs, POPS, seed=4) == gp.run_fit(inputs, POPS, seed=4)


def write_world(tmp_path: Path) -> dict:
    out = tmp_path / "results"
    out.mkdir()
    with (out / "market_size_target_2023.csv").open("w") as f:
        f.write("cbsa_a,cbsa_b,passengers\n")
        for p in PAIRS:
            f.write(f"{p[0]},{p[1]},{law(p):.3f}\n")
    with (tmp_path / "dist.csv").open("w") as f:
        f.write("cbsa_a,cbsa_b,miles\n")
        for p in PAIRS:
            f.write(f"{p[0]},{p[1]},{miles(p):.3f}\n")
    raw = tmp_path / "raw"
    raw.mkdir()
    with (raw / "pop.csv").open("w") as f:
        f.write("CBSA,MDIV,STCOU,NAME,LSAD,POPESTIMATE2023\n")
        for c in CBSAS[1:]:  # first CBSA has no population row
            f.write(f'{c},,,"x",Metropolitan Statistical Area,{POPS[c]}\n')
    delineation = {"source": "s", "date": "d"}
    pins = tmp_path / "pins.json"
    pins.write_text(
        json.dumps(
            {
                "year": 2023,
                "source": "Census",
                "column": "POPESTIMATE2023",
                "delineation": delineation,
                "files": [
                    {"role": "population", "name": "pop.csv", "url": "https://x", "sha256": None}
                ],
            }
        )
    )
    geo = tmp_path / "geo.json"
    geo.write_text(json.dumps({"delineation": delineation}))
    return {"out": out, "dist": tmp_path / "dist.csv", "pins": pins, "raw": raw, "geo": geo}


def test_run_writes_results_and_exclusion_report_reproducibly(tmp_path):
    w = write_world(tmp_path)
    args = (2023, 0, None, w["dist"], w["out"], w["pins"], w["raw"], w["geo"])
    gp.run(*args)
    results_file = w["out"] / "gravity_baseline_2023.json"
    first = results_file.read_text()
    data = json.loads(first)
    assert data["schema_version"] == gb.SCHEMA_VERSION
    assert set(data["variants"]) == {"distance_only", "constant_mass", "population"}
    assert "gain_over_distance_only" in data["variants"]["population"]
    assert data["population_input"]["cbsas_excluded"] == 1
    assert data["population_input"]["vintage_year"] == 2023
    assert len(data["population_input"]["sha256"]) == 64
    report = json.loads((w["out"] / "population_exclusions_2023.json").read_text())
    assert report["cbsas_excluded"] == 1
    assert report["excluded"][0]["cbsa"] == CBSAS[0]
    gp.run(*args)
    assert results_file.read_text() == first


def test_main_reports_missing_input(tmp_path, capsys):
    code = gp.main(["--out-dir", str(tmp_path), "--distances", str(tmp_path / "d.csv")])
    assert code == 1
    assert "error:" in capsys.readouterr().err
