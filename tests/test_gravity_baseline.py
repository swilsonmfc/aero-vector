import json
import math
from pathlib import Path

import pytest

from aero_vector import gravity_baseline as gb
from aero_vector import market_size as ms

CBSAS = [f"{i}0000" for i in range(1, 9)]
PAIRS = [(a, b) for i, a in enumerate(CBSAS) for b in CBSAS[i + 1 :]]


def miles(pair):
    return 100.0 + 50.0 * (CBSAS.index(pair[0]) + 2 * CBSAS.index(pair[1]))


def synthetic_target(fn):
    return {p: fn(miles(p)) for p in PAIRS}


def write_inputs(tmp_path: Path, target: dict, year: int = 2023) -> Path:
    out = tmp_path / "results"
    out.mkdir()
    with (out / f"market_size_target_{year}.csv").open("w") as f:
        f.write("cbsa_a,cbsa_b,passengers\n")
        for (a, b), v in sorted(target.items()):
            f.write(f"{a},{b},{v:.3f}\n")
    with (tmp_path / "dist.csv").open("w") as f:
        f.write("cbsa_a,cbsa_b,miles\n")
        for p in PAIRS:
            f.write(f"{p[0]},{p[1]},{miles(p):.3f}\n")
    return out


def test_assemble_pairs_distance_and_target():
    inputs = gb.assemble_inputs({PAIRS[0]: 5.0}, {PAIRS[0]: 120.0})
    assert inputs == {PAIRS[0]: (120.0, 5.0)}


def test_missing_distance_is_a_clear_error():
    with pytest.raises(gb.GravityError, match="no distance"):
        gb.assemble_inputs({PAIRS[0]: 5.0, PAIRS[1]: 1.0}, {PAIRS[0]: 120.0})


def test_missing_files_and_empty_target_are_clear_errors(tmp_path):
    with pytest.raises(gb.GravityError, match="missing target"):
        gb.load_target(tmp_path / "nope.csv")
    with pytest.raises(gb.GravityError, match="missing distance"):
        gb.load_distances(tmp_path / "nope.csv")
    with pytest.raises(gb.GravityError, match="empty"):
        gb.assemble_inputs({}, {})


def test_distance_only_recovers_known_parameters():
    target = synthetic_target(lambda d: 5000.0 - 600.0 * math.log(d))
    inputs = gb.assemble_inputs(target, {p: miles(p) for p in PAIRS})
    params, predict = gb.fit_distance_only(inputs, PAIRS)
    assert params["intercept"] == pytest.approx(5000.0)
    assert params["slope"] == pytest.approx(-600.0)
    assert predict(PAIRS[3]) == pytest.approx(target[PAIRS[3]])


def test_constant_mass_recovers_known_parameters():
    target = synthetic_target(lambda d: 1e7 * d**-1.5)
    inputs = gb.assemble_inputs(target, {p: miles(p) for p in PAIRS})
    params, predict = gb.fit_constant_mass(inputs, PAIRS)
    assert params["scale"] == pytest.approx(1e7)
    assert params["decay"] == pytest.approx(1.5)
    assert predict(PAIRS[3]) == pytest.approx(target[PAIRS[3]])


def test_constant_mass_skips_zero_pairs_and_records_the_count():
    target = synthetic_target(lambda d: 1e7 * d**-1.5)
    target[PAIRS[0]] = 0.0
    inputs = gb.assemble_inputs(target, {p: miles(p) for p in PAIRS})
    params, _ = gb.fit_constant_mass(inputs, PAIRS)
    assert params["train_pairs_fitted"] == len(PAIRS) - 1


def test_fit_needs_distinct_distances():
    inputs = {PAIRS[0]: (100.0, 1.0), PAIRS[1]: (100.0, 2.0)}
    with pytest.raises(gb.GravityError):
        gb.fit_distance_only(inputs, PAIRS[:2])


def test_metrics_are_the_market_size_metrics():
    target = synthetic_target(lambda d: 1e7 * d**-1.5 + 3.0 * (d % 7))
    inputs = gb.assemble_inputs(target, {p: miles(p) for p in PAIRS})
    result = gb.run_fit(inputs, seed=3)
    import random

    train, test = ms.random_split(sorted(inputs), random.Random(3))
    _, predict = gb.fit_constant_mass(inputs, train)
    expected = ms.metrics([inputs[p][1] for p in test], [predict(p) for p in test])
    got = result["variants"]["constant_mass"]
    assert got["mse"] == expected["mse"]
    assert got["mae"] == expected["mae"]
    assert got["heldout_pairs"] == len(test)


def test_same_inputs_give_identical_results():
    target = synthetic_target(lambda d: 1e7 * d**-1.5 + 3.0 * (d % 7))
    inputs = gb.assemble_inputs(target, {p: miles(p) for p in PAIRS})
    assert gb.run_fit(inputs, seed=0) == gb.run_fit(inputs, seed=0)


def test_run_writes_versioned_results_file(tmp_path):
    out = write_inputs(tmp_path, synthetic_target(lambda d: 1e7 * d**-1.5))
    gb.run(2023, 0, None, tmp_path / "dist.csv", out)
    data = json.loads((out / "gravity_baseline_2023.json").read_text())
    assert data["schema_version"] == gb.SCHEMA_VERSION
    assert set(data["variants"]) == {"distance_only", "constant_mass"}
    for variant in data["variants"].values():
        assert variant["parameters"]
        assert variant["mse"] >= 0
        assert variant["mae"] >= 0
        assert variant["heldout_pairs"] == data["heldout_pairs"] > 0
    assert data["variants"]["constant_mass"]["parameters"]["decay"] == pytest.approx(1.5, abs=1e-3)
    # a second run overwrites with identical content
    first = (out / "gravity_baseline_2023.json").read_text()
    gb.run(2023, 0, None, tmp_path / "dist.csv", out)
    assert (out / "gravity_baseline_2023.json").read_text() == first


def test_main_reports_missing_input(tmp_path, capsys):
    code = gb.main(["--out-dir", str(tmp_path), "--distances", str(tmp_path / "d.csv")])
    assert code == 1
    assert "error:" in capsys.readouterr().err
