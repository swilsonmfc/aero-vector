import json
import math
from pathlib import Path

import openpyxl
import pytest

from aero_vector import gravity_baseline as gb
from aero_vector import gravity_income as gi

CBSAS = [f"{i}0000" for i in range(1, 11)]
PAIRS = [(a, b) for i, a in enumerate(CBSAS) for b in CBSAS[i + 1 :]]
POPS = {c: 100_000 * (1 + (i * 7) % 10) ** 2 for i, c in enumerate(CBSAS)}
METRO = {c: 40_000 + 9_000 * ((i * 3) % 10) for i, c in enumerate(CBSAS)}
# wider areas: pairs of CBSAs share a CSA, so wider differs from metro
WIDER = {
    c: (METRO[CBSAS[i - i % 2]] + METRO[CBSAS[i - i % 2 + 1]]) // 2 for i, c in enumerate(CBSAS)
}
INCOMES = {c: {"metro": METRO[c], "wider": WIDER[c]} for c in CBSAS}
METRICS = ("mse", "mae", "log_mse", "log_mae")


def miles(pair):
    return 100.0 + 37.0 * (CBSAS.index(pair[0]) + 3 * CBSAS.index(pair[1]))


def law(pair):
    return 1e-4 * (METRO[pair[0]] * METRO[pair[1]]) ** 0.9 * miles(pair) ** -1.1


def make_inputs(target=law):
    return gb.assemble_inputs({p: target(p) for p in PAIRS}, {p: miles(p) for p in PAIRS})


def test_income_fit_reuses_the_population_model_code_and_recovers_a_law():
    from aero_vector import gravity_population as gp

    inputs = make_inputs()
    params, predict = gp.fit_population(inputs, METRO, PAIRS)
    assert params["alpha"] == pytest.approx(0.9)
    assert params["decay"] == pytest.approx(1.1)
    assert predict(PAIRS[3]) == pytest.approx(law(PAIRS[3]))


def test_three_models_are_scored_on_the_same_held_out_pairs():
    results = gi.run_fit(make_inputs(), POPS, INCOMES, seed=1)
    variants = results["variants"]
    assert {"distance_only", "population", "income_metro", "income_wider_area"} <= set(variants)
    for name in ("income_metro", "income_wider_area"):
        block = variants[name]
        assert block["heldout_pairs"] == results["heldout_pairs"]
        assert set(METRICS) <= set(block)
        # the comparison models are measured on exactly the pairs the income variant is scored on
        assert block["distance_only_same_pairs"] == {
            k: variants["distance_only"][k] for k in METRICS
        }
        assert block["population_same_pairs"] == {k: variants["population"][k] for k in METRICS}


def test_gains_over_baseline_and_population_are_absolute_and_percent():
    block = gi.run_fit(make_inputs(), POPS, INCOMES, seed=0)["variants"]["income_metro"]
    for name in METRICS:
        base, popu, own = (
            block["distance_only_same_pairs"][name],
            block["population_same_pairs"][name],
            block[name],
        )
        assert block["gain_over_distance_only"][name]["absolute"] == pytest.approx(base - own)
        assert block["gain_over_distance_only"][name]["percent"] == pytest.approx(
            100 * (base - own) / base
        )
        assert block["gain_over_population"][name]["absolute"] == pytest.approx(popu - own)
        assert block["gain_over_population"][name]["percent"] == pytest.approx(
            100 * (popu - own) / popu
        )
        assert block["beats_distance_only"][name] is True
    # income drives the target here, so income beats population alone
    assert block["beats_population"]["mse"] is True


def test_a_null_or_negative_gain_over_population_is_a_result_not_an_error():
    def pop_law(pair):
        return 1e-4 * (POPS[pair[0]] * POPS[pair[1]]) ** 0.8 * miles(pair) ** -1.2

    results = gi.run_fit(make_inputs(pop_law), POPS, INCOMES, seed=0)
    block = results["variants"]["income_metro"]
    assert block["gain_over_population"]["mse"]["absolute"] < 0
    assert block["gain_over_population"]["mse"]["percent"] < 0
    assert block["beats_population"]["mse"] is False


def test_percent_is_null_when_the_comparison_error_is_zero():
    assert gi._gain(0.0, 1.0) == {"absolute": -1.0, "percent": None}


def test_holdout_split_scores_the_income_variants_too():
    holdout = gi.run_fit(make_inputs(), POPS, INCOMES, seed=0)["holdout_cbsas"]
    assert holdout["heldout_pairs"] > 0
    assert {"income_metro", "income_wider_area", "population"} <= set(holdout["variants"])
    for name in ("income_metro", "income_wider_area"):
        assert math.isfinite(holdout["variants"][name]["mse"])


def test_pairs_without_income_are_not_scored_and_are_counted():
    partial = {c: v for c, v in INCOMES.items() if c != CBSAS[0]}
    results = gi.run_fit(make_inputs(), POPS, partial, seed=0)
    block = results["variants"]["income_metro"]
    assert block["heldout_pairs"] + block["heldout_pairs_without_income"] == (
        results["heldout_pairs"]
    )


def test_no_scoreable_held_out_pair_is_a_clear_error():
    with pytest.raises(gb.GravityError, match="population and income"):
        gi.run_fit(make_inputs(), POPS, {}, seed=0)


def test_same_seed_gives_identical_results():
    inputs = make_inputs()
    assert gi.run_fit(inputs, POPS, INCOMES, seed=4) == gi.run_fit(inputs, POPS, INCOMES, seed=4)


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
    delineation = {"source": "s", "date": "d"}
    geo = tmp_path / "geo.json"
    geo.write_text(json.dumps({"delineation": delineation}))

    pop_raw = tmp_path / "pop_raw"
    pop_raw.mkdir()
    with (pop_raw / "pop.csv").open("w") as f:
        f.write("CBSA,MDIV,STCOU,NAME,LSAD,POPESTIMATE2023\n")
        for c in CBSAS:
            f.write(f'{c},,,"x",Metropolitan Statistical Area,{POPS[c]}\n')
    pop_pins = tmp_path / "pop_pins.json"
    pop_pins.write_text(
        json.dumps(
            {
                "year": 2023,
                "source": "Census",
                "column": "POPESTIMATE2023",
                "delineation": delineation,
                "files": [{"role": "population", "name": "pop.csv", "url": "x", "sha256": None}],
            }
        )
    )

    inc_raw = tmp_path / "inc_raw"
    inc_raw.mkdir()
    header = ["NAME", "B19013_001E", "geo"]
    # the first CBSA has no income row; the others are in CSAs of two
    cbsa_rows = [header] + [["x", str(METRO[c]), c] for c in CBSAS[1:]]
    csa_rows = [header] + [
        ["x", str(WIDER[CBSAS[i]]), f"9{i:02d}"] for i in range(0, len(CBSAS), 2)
    ]
    (inc_raw / "cbsa.json").write_text(json.dumps(cbsa_rows))
    (inc_raw / "csa.json").write_text(json.dumps(csa_rows))
    inc_pins = tmp_path / "inc_pins.json"
    inc_pins.write_text(
        json.dumps(
            {
                "year": 2023,
                "source": "ACS",
                "table": "B19013",
                "variable": "B19013_001E",
                "delineation": delineation,
                "files": [
                    {"role": "cbsa_income", "name": "cbsa.json", "url": "x", "sha256": None},
                    {"role": "csa_income", "name": "csa.json", "url": "y", "sha256": None},
                ],
            }
        )
    )
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["CBSA Code", "CSA Code", "CBSA Title", "State Name"])
    for i, c in enumerate(CBSAS):
        sheet.append([c, f"9{i - i % 2:02d}", "t", "Alabama"])
    delin = tmp_path / "list1.xlsx"
    book.save(delin)
    return {
        "args": (2023, 0, None, tmp_path / "dist.csv", out, pop_pins, pop_raw, inc_pins, inc_raw,
                 geo, delin),
        "out": out,
    }


def test_run_writes_results_and_both_exclusion_reports_reproducibly(tmp_path):
    w = write_world(tmp_path)
    gi.run(*w["args"])
    results_file = w["out"] / "gravity_baseline_2023.json"
    first = results_file.read_text()
    data = json.loads(first)
    assert data["schema_version"] == gb.SCHEMA_VERSION
    assert {"income_metro", "income_wider_area"} <= set(data["variants"])
    assert "gain_over_population" in data["variants"]["income_metro"]
    assert data["income_input"]["table"] == "B19013"
    assert data["income_input"]["cbsas_excluded"] == 1
    assert data["income_input"]["vintage_year"] == 2023
    assert data["population_input"]["cbsas_excluded"] == 0
    report = json.loads((w["out"] / "income_exclusions_2023.json").read_text())
    assert [e["cbsa"] for e in report["excluded"]] == [CBSAS[0]]
    assert (w["out"] / "population_exclusions_2023.json").exists()
    gi.run(*w["args"])
    assert results_file.read_text() == first


def test_main_reports_missing_input(tmp_path, capsys):
    code = gi.main(["--out-dir", str(tmp_path), "--distances", str(tmp_path / "d.csv")])
    assert code == 1
    assert "error:" in capsys.readouterr().err
