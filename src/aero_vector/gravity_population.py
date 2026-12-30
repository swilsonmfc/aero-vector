"""Population variant of the gravity baseline, re-measured against the distance-only baseline.

Usage (from the repo root, after ``gravity_baseline`` inputs exist and ``population --fetch``)::

    uv run python -m aero_vector.gravity_population --year 2023 --seed 0

The run does what ``gravity_baseline`` does (same target, distances, seed and train/held-out split,
same fits for the two baseline variants) and adds

    population
        ``passengers = scale * (pop_a * pop_b) ** alpha * miles ** -decay``: origin and destination
        population are the masses. Fitted by least squares of ``ln(passengers)`` on
        ``ln(pop_a * pop_b)`` and ``ln(miles)`` over training pairs with passengers > 0 and a
        population at both ends (closed form, deterministic, no numerical dependency).

It writes the same ``results/gravity_baseline_<year>.json`` with the extra fields described in
``docs/index.md``, and ``results/population_exclusions_<year>.json`` for CBSAs with no population.
A pair with an excluded CBSA is not scored by the population variant; the distance-only baseline is
scored on exactly the pairs the population variant is scored on, and the gain is measured there.
MSE and MAE come from ``aero_vector.market_size.metrics``.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections.abc import Callable
from pathlib import Path

from aero_vector import gravity_baseline as gb
from aero_vector.fetch_db1b import DEFAULT_YEAR, FetchError
from aero_vector.market_size import (
    CBSA_HOLDOUT_FRACTION,
    DEFAULT_OUT_DIR,
    DEFAULT_SEED,
    METRIC_NAMES,
    TEST_FRACTION,
    Pair,
    cbsa_holdout_split,
    metrics,
    random_split,
)
from aero_vector.population import (
    DEFAULT_GEOGRAPHY_PINS,
    DEFAULT_PINS,
    DEFAULT_RAW_DIR,
    PopulationError,
    exclusion_report,
    join_population,
    load_population,
    write_exclusion_report,
)

Population = dict[str, int]


def _solve3(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Solve a 3x3 linear system by Gaussian elimination with partial pivoting."""
    a = [row[:] + [r] for row, r in zip(matrix, rhs, strict=True)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise gb.GravityError("the population fit is degenerate (collinear or constant inputs)")
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(col + 1, 3):
            factor = a[r][col] / a[col][col]
            for c in range(col, 4):
                a[r][c] -= factor * a[col][c]
    x = [0.0] * 3
    for r in (2, 1, 0):
        x[r] = (a[r][3] - sum(a[r][c] * x[c] for c in range(r + 1, 3))) / a[r][r]
    return x


def _ols2(x1: list[float], x2: list[float], y: list[float]) -> tuple[float, float, float]:
    """Intercept and the two slopes of ``y ~ 1 + x1 + x2`` by the normal equations."""
    n = len(y)
    if n < 3:
        raise gb.GravityError("the population fit needs at least three training pairs")
    cols = [[1.0] * n, x1, x2]
    gram = [[math.fsum(a * b for a, b in zip(u, v, strict=True)) for v in cols] for u in cols]
    rhs = [math.fsum(a * b for a, b in zip(u, y, strict=True)) for u in cols]
    c, a, b = _solve3(gram, rhs)
    return c, a, b


def has_population(pair: Pair, pops: Population) -> bool:
    return pair[0] in pops and pair[1] in pops


def fit_population(
    inputs: gb.Inputs, pops: Population, train: list[Pair]
) -> tuple[dict, Callable[[Pair], float]]:
    usable = [p for p in train if has_population(p, pops)]
    positive = [p for p in usable if inputs[p][1] > 0]
    mass = {p: math.log(pops[p[0]] * pops[p[1]]) for p in usable}
    log_scale, alpha, slope = _ols2(
        [mass[p] for p in positive],
        [math.log(inputs[p][0]) for p in positive],
        [math.log(inputs[p][1]) for p in positive],
    )
    scale, decay = math.exp(log_scale), -slope
    params = {
        "scale": scale,
        "alpha": alpha,
        "decay": decay,
        "train_pairs": len(train),
        "train_pairs_with_population": len(usable),
        "train_pairs_fitted": len(positive),
    }

    def predict(p: Pair) -> float:
        return scale * (pops[p[0]] * pops[p[1]]) ** alpha * inputs[p][0] ** -decay

    return params, predict


def _scores(inputs: gb.Inputs, predict: Callable[[Pair], float], test: list[Pair]) -> dict:
    return metrics([inputs[p][1] for p in test], [predict(p) for p in test])


def population_block(
    inputs: gb.Inputs, pops: Population, train: list[Pair], test: list[Pair]
) -> dict:
    """The population variant on one split, with the distance-only baseline on the same pairs."""
    scored = [p for p in test if has_population(p, pops)]
    if not scored:
        raise gb.GravityError("no held-out pair has population at both ends")
    params, predict = fit_population(inputs, pops, train)
    _, baseline_predict = gb.fit_distance_only(inputs, train)
    own = _scores(inputs, predict, scored)
    base = _scores(inputs, baseline_predict, scored)
    return {
        "parameters": params,
        **own,
        "heldout_pairs": len(scored),
        "heldout_pairs_without_population": len(test) - len(scored),
        "distance_only_same_pairs": base,
        "gain_over_distance_only": {name: base[name] - own[name] for name in METRIC_NAMES},
        "beats_distance_only": {name: own[name] < base[name] for name in METRIC_NAMES},
    }


def baseline_block(
    inputs: gb.Inputs, fit: Callable, train: list[Pair], test: list[Pair]
) -> dict:
    params, predict = fit(inputs, train)
    return {"parameters": params, **_scores(inputs, predict, test), "heldout_pairs": len(test)}


def run_fit(
    inputs: gb.Inputs,
    pops: Population,
    seed: int = DEFAULT_SEED,
    test_fraction: float = TEST_FRACTION,
    holdout_fraction: float = CBSA_HOLDOUT_FRACTION,
) -> dict:
    """The baseline results plus the population variant, on the random split and the CBSA split."""
    results = gb.run_fit(inputs, seed, test_fraction)
    train, test = random_split(sorted(inputs), random.Random(seed), test_fraction)
    results["variants"]["population"] = population_block(inputs, pops, train, test)

    h_train, h_test = cbsa_holdout_split(
        sorted(inputs), random.Random(seed), holdout_fraction
    )
    holdout: dict = {
        "holdout_fraction": holdout_fraction,
        "train_pairs": len(h_train),
        "heldout_pairs": len(h_test),
        "variants": None,
    }
    if h_test:
        holdout["variants"] = {
            name: baseline_block(inputs, fit, h_train, h_test) for name, fit in gb.VARIANTS.items()
        }
        holdout["variants"]["population"] = population_block(inputs, pops, h_train, h_test)
    results["holdout_cbsas"] = holdout
    return results


def run(
    year: int = DEFAULT_YEAR,
    seed: int = DEFAULT_SEED,
    target_path: Path | None = None,
    distance_path: Path = gb.DEFAULT_DISTANCE_PATH,
    out_dir: Path = DEFAULT_OUT_DIR,
    pins_path: Path = DEFAULT_PINS,
    raw_dir: Path = DEFAULT_RAW_DIR,
    geography_pins_path: Path = DEFAULT_GEOGRAPHY_PINS,
) -> dict:
    """Read the inputs, fit all variants, write the results file and the exclusion report."""
    target_path = target_path or out_dir / f"market_size_target_{year}.csv"
    inputs = gb.assemble_inputs(gb.load_target(target_path), gb.load_distances(distance_path))
    population, provenance = load_population(pins_path, raw_dir, geography_pins_path)
    cbsas = {c for pair in inputs for c in pair}
    pops, excluded = join_population(cbsas, population)
    report = exclusion_report(cbsas, excluded, provenance)
    write_exclusion_report(out_dir / f"population_exclusions_{year}.json", report)

    results = {
        "year": year,
        "target_file": target_path.name,
        **run_fit(inputs, pops, seed),
        "population_input": {
            **provenance,
            "cbsas_in_universe": report["cbsas_in_universe"],
            "cbsas_excluded": report["cbsas_excluded"],
            "exclusion_report": f"population_exclusions_{year}.json",
            "pairs_without_population": sum(1 for p in inputs if not has_population(p, pops)),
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
    parser.add_argument("--pins", type=Path, default=DEFAULT_PINS)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    args = parser.parse_args(argv)
    try:
        run(
            args.year, args.seed, args.target, args.distances, args.out_dir, args.pins,
            args.raw_dir,
        )
    except (gb.GravityError, PopulationError, FetchError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
