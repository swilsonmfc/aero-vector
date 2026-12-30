"""Income variants of the gravity model, compared with the baseline and with population alone.

Usage (from the repo root, after the ``gravity_population`` inputs exist and ``income --fetch``)::

    uv run python -m aero_vector.gravity_income --year 2023 --seed 0

The run does what ``gravity_population`` does (same target, distances, seed, splits, and the same
distance-only, constant-mass and population fits) and adds two variants that use the same model code
(``gravity_population.fit_population``) with income as the mass::

    income_metro        origin and destination CBSA median household income
    income_wider_area   origin and destination wider-area median household income (see ``income``)

``passengers = scale * (inc_a * inc_b) ** alpha * miles ** -decay``, fitted on the training pairs.
Each income variant is scored on the held-out pairs that have population and both income values at
both ends; the distance-only baseline and the population variant are scored on exactly those pairs,
so the three models are compared on the same pairs. MSE and MAE come from
``aero_vector.market_size.metrics``. A gain that is null or negative is a result, written to the
file; it is never an error.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from aero_vector import gravity_baseline as gb
from aero_vector import gravity_population as gp
from aero_vector import income as inc
from aero_vector import population as pop
from aero_vector.fetch_db1b import DEFAULT_YEAR, FetchError
from aero_vector.market_size import (
    CBSA_HOLDOUT_FRACTION,
    DEFAULT_OUT_DIR,
    DEFAULT_SEED,
    METRIC_NAMES,
    TEST_FRACTION,
    Pair,
    cbsa_holdout_split,
    random_split,
)

Incomes = dict[str, dict[str, int]]  # CBSA -> {"metro": n, "wider": n}
VARIANT_KEYS = {"income_metro": "metro", "income_wider_area": "wider"}


def has_income(pair: Pair, incomes: Incomes) -> bool:
    return pair[0] in incomes and pair[1] in incomes


def _gain(base: float, own: float) -> dict:
    """Error drop from ``base`` to ``own``, absolute and percent of ``base`` (positive = better)."""
    absolute = base - own
    return {"absolute": absolute, "percent": 100.0 * absolute / base if base else None}


def _gains(base: dict, own: dict) -> dict:
    return {name: _gain(base[name], own[name]) for name in METRIC_NAMES}


def income_blocks(
    inputs: gb.Inputs, pops: gp.Population, incomes: Incomes, train: list[Pair], test: list[Pair]
) -> dict[str, dict]:
    """Each income variant on one split, with the baseline and population on the same pairs."""
    scored = [p for p in test if gp.has_population(p, pops) and has_income(p, incomes)]
    if not scored:
        raise gb.GravityError("no held-out pair has population and income at both ends")
    _, baseline_predict = gb.fit_distance_only(inputs, train)
    _, population_predict = gp.fit_population(inputs, pops, train)
    base = gp._scores(inputs, baseline_predict, scored)
    population = gp._scores(inputs, population_predict, scored)
    blocks = {}
    for name, key in VARIANT_KEYS.items():
        params, predict = gp.fit_population(
            inputs, {c: v[key] for c, v in incomes.items()}, train
        )
        own = gp._scores(inputs, predict, scored)
        blocks[name] = {
            "parameters": params,
            **own,
            "heldout_pairs": len(scored),
            "heldout_pairs_without_income": len(test) - len(scored),
            "distance_only_same_pairs": base,
            "population_same_pairs": population,
            "gain_over_distance_only": _gains(base, own),
            "gain_over_population": _gains(population, own),
            "beats_distance_only": {n: own[n] < base[n] for n in METRIC_NAMES},
            "beats_population": {n: own[n] < population[n] for n in METRIC_NAMES},
        }
    return blocks


def run_fit(
    inputs: gb.Inputs,
    pops: gp.Population,
    incomes: Incomes,
    seed: int = DEFAULT_SEED,
    test_fraction: float = TEST_FRACTION,
    holdout_fraction: float = CBSA_HOLDOUT_FRACTION,
) -> dict:
    """The population results plus the income variants, on the random split and the CBSA split."""
    results = gp.run_fit(inputs, pops, seed, test_fraction, holdout_fraction)
    train, test = random_split(sorted(inputs), random.Random(seed), test_fraction)
    results["variants"].update(income_blocks(inputs, pops, incomes, train, test))
    holdout = results["holdout_cbsas"]
    if holdout["variants"] is not None:
        h_train, h_test = cbsa_holdout_split(
            sorted(inputs), random.Random(seed), holdout_fraction
        )
        holdout["variants"].update(income_blocks(inputs, pops, incomes, h_train, h_test))
    return results


def run(
    year: int = DEFAULT_YEAR,
    seed: int = DEFAULT_SEED,
    target_path: Path | None = None,
    distance_path: Path = gb.DEFAULT_DISTANCE_PATH,
    out_dir: Path = DEFAULT_OUT_DIR,
    population_pins: Path = pop.DEFAULT_PINS,
    population_raw: Path = pop.DEFAULT_RAW_DIR,
    income_pins: Path = inc.DEFAULT_PINS,
    income_raw: Path = inc.DEFAULT_RAW_DIR,
    geography_pins: Path = pop.DEFAULT_GEOGRAPHY_PINS,
    delineation_path: Path = inc.DEFAULT_DELINEATION,
) -> dict:
    """Read the inputs, fit all variants, write the results file and both exclusion reports."""
    target_path = target_path or out_dir / f"market_size_target_{year}.csv"
    inputs = gb.assemble_inputs(gb.load_target(target_path), gb.load_distances(distance_path))
    cbsas = {c for pair in inputs for c in pair}

    population, pop_provenance = pop.load_population(
        population_pins, population_raw, geography_pins
    )
    pops, pop_excluded = pop.join_population(cbsas, population)
    pop_report = pop.exclusion_report(cbsas, pop_excluded, pop_provenance)
    pop.write_exclusion_report(out_dir / f"population_exclusions_{year}.json", pop_report)

    cbsa_income, csa_income, membership, inc_provenance = inc.load_income(
        income_pins, income_raw, geography_pins, delineation_path
    )
    incomes, inc_excluded = inc.join_income(cbsas, cbsa_income, csa_income, membership)
    inc_report = inc.exclusion_report(cbsas, inc_excluded, inc_provenance)
    inc.write_exclusion_report(out_dir / f"income_exclusions_{year}.json", inc_report)

    results = {
        "year": year,
        "target_file": target_path.name,
        **run_fit(inputs, pops, incomes, seed),
        "population_input": {
            **pop_provenance,
            "cbsas_in_universe": pop_report["cbsas_in_universe"],
            "cbsas_excluded": pop_report["cbsas_excluded"],
            "exclusion_report": f"population_exclusions_{year}.json",
            "pairs_without_population": sum(1 for p in inputs if not gp.has_population(p, pops)),
        },
        "income_input": {
            **inc_provenance,
            "cbsas_in_universe": inc_report["cbsas_in_universe"],
            "cbsas_excluded": inc_report["cbsas_excluded"],
            "exclusion_report": f"income_exclusions_{year}.json",
            "pairs_without_income": sum(1 for p in inputs if not has_income(p, incomes)),
        },
    }
    (out_dir / f"gravity_baseline_{year}.json").write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n"
    )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--year", type=int, default=DEFAULT_YEAR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--target", type=Path, default=None)
    parser.add_argument("--distances", type=Path, default=gb.DEFAULT_DISTANCE_PATH)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)
    try:
        run(args.year, args.seed, args.target, args.distances, args.out_dir)
    except (
        gb.GravityError,
        pop.PopulationError,
        inc.IncomeError,
        FetchError,
        FileNotFoundError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
