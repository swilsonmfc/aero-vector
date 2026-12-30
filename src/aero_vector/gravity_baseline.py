"""Gravity baseline: distance-only and constant-mass fits against the market-size target.

Usage (from the repo root, after ``market_size`` and ``geography --build``)::

    uv run python -m aero_vector.gravity_baseline --year 2023 --seed 0

The run joins the target (``results/market_size_target_<year>.csv``) with the CBSA distances
(``data/geography/cbsa_distance.csv``), splits the pairs into train and held-out with a fixed
seed, fits both variants on the training pairs, and writes ``results/gravity_baseline_<year>.json``.
The layout of that file is in ``docs/index.md``.

Variants (both closed-form least squares, so no numerical dependency and fully deterministic)
    distance-only
        ``passengers = intercept + slope * ln(miles)``, ordinary least squares in passengers.
    constant-mass
        ``passengers = scale * miles ** -decay``: every CBSA mass is held constant and folded
        into ``scale``; ``decay`` is the fitted distance-decay. Fitted by least squares of
        ``ln(passengers)`` on ``ln(miles)`` over training pairs with passengers > 0 (a zero cannot
        be logged; the number of pairs used is recorded).

MSE and MAE come from ``aero_vector.market_size.metrics``.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from collections.abc import Callable
from pathlib import Path

from aero_vector.fetch_db1b import DEFAULT_YEAR
from aero_vector.market_size import (
    DEFAULT_OUT_DIR,
    DEFAULT_SEED,
    TEST_FRACTION,
    Pair,
    metrics,
    random_split,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DISTANCE_PATH = ROOT / "data" / "geography" / "cbsa_distance.csv"

SCHEMA_VERSION = 1
Inputs = dict[Pair, tuple[float, float]]  # pair -> (miles, passengers)


class GravityError(Exception):
    """A required input is missing or malformed, or a fit is not possible."""


def load_target(path: Path) -> dict[Pair, float]:
    if not path.exists():
        raise GravityError(f"missing target file {path} (run market_size)")
    with path.open(newline="") as handle:
        return {(r["cbsa_a"], r["cbsa_b"]): float(r["passengers"]) for r in csv.DictReader(handle)}


def load_distances(path: Path) -> dict[Pair, float]:
    if not path.exists():
        raise GravityError(f"missing distance file {path} (run geography --build)")
    with path.open(newline="") as handle:
        return {(r["cbsa_a"], r["cbsa_b"]): float(r["miles"]) for r in csv.DictReader(handle)}


def assemble_inputs(target: dict[Pair, float], distances: dict[Pair, float]) -> Inputs:
    """Per CBSA pair of the target: its distance in miles and its market size."""
    if not target:
        raise GravityError("the market-size target is empty")
    missing = sorted(p for p in target if p not in distances)
    if missing:
        raise GravityError(
            f"{len(missing)} target pairs have no distance, e.g. {missing[:3]} "
            "(rebuild geography and the target from the same CBSA set)"
        )
    bad = sorted(p for p in target if distances[p] <= 0)
    if bad:
        raise GravityError(f"non-positive distance for pairs, e.g. {bad[:3]}")
    return {p: (distances[p], target[p]) for p in sorted(target)}


def _ols(xs: list[float], ys: list[float]) -> tuple[float, float]:
    """Intercept and slope of the least-squares line; needs two distinct x values."""
    n = len(xs)
    if n < 2:
        raise GravityError("a fit needs at least two training pairs")
    mean_x, mean_y = math.fsum(xs) / n, math.fsum(ys) / n
    sxx = math.fsum((x - mean_x) ** 2 for x in xs)
    if sxx == 0:
        raise GravityError("a fit needs training pairs at more than one distance")
    slope = math.fsum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)) / sxx
    return mean_y - slope * mean_x, slope


def fit_distance_only(inputs: Inputs, train: list[Pair]) -> tuple[dict, Callable[[Pair], float]]:
    intercept, slope = _ols(
        [math.log(inputs[p][0]) for p in train], [inputs[p][1] for p in train]
    )
    params = {"intercept": intercept, "slope": slope, "train_pairs": len(train)}
    return params, lambda p: intercept + slope * math.log(inputs[p][0])


def fit_constant_mass(inputs: Inputs, train: list[Pair]) -> tuple[dict, Callable[[Pair], float]]:
    positive = [p for p in train if inputs[p][1] > 0]
    log_scale, slope = _ols(
        [math.log(inputs[p][0]) for p in positive], [math.log(inputs[p][1]) for p in positive]
    )
    scale, decay = math.exp(log_scale), -slope
    params = {
        "scale": scale,
        "decay": decay,
        "train_pairs": len(train),
        "train_pairs_fitted": len(positive),
    }
    return params, lambda p: scale * inputs[p][0] ** -decay


VARIANTS = {"distance_only": fit_distance_only, "constant_mass": fit_constant_mass}


def run_fit(inputs: Inputs, seed: int = DEFAULT_SEED, test_fraction: float = TEST_FRACTION) -> dict:
    """Fit both variants on one seeded split and score them on the held-out pairs."""
    train, test = random_split(sorted(inputs), random.Random(seed), test_fraction)
    variants = {}
    for name, fit in VARIANTS.items():
        params, predict = fit(inputs, train)
        scores = metrics([inputs[p][1] for p in test], [predict(p) for p in test])
        variants[name] = {
            "parameters": params,
            "mse": scores["mse"],
            "mae": scores["mae"],
            "log_mse": scores["log_mse"],
            "log_mae": scores["log_mae"],
            "heldout_pairs": len(test),
        }
    return {
        "schema_version": SCHEMA_VERSION,
        "seed": seed,
        "test_fraction": test_fraction,
        "pairs": len(inputs),
        "train_pairs": len(train),
        "heldout_pairs": len(test),
        "variants": variants,
    }


def run(
    year: int = DEFAULT_YEAR,
    seed: int = DEFAULT_SEED,
    target_path: Path | None = None,
    distance_path: Path = DEFAULT_DISTANCE_PATH,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> dict:
    """Read the inputs, fit, and write ``gravity_baseline_<year>.json`` to ``out_dir``."""
    target_path = target_path or out_dir / f"market_size_target_{year}.csv"
    inputs = assemble_inputs(load_target(target_path), load_distances(distance_path))
    results = {"year": year, "target_file": target_path.name, **run_fit(inputs, seed)}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"gravity_baseline_{year}.json").write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n"
    )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--year", type=int, default=DEFAULT_YEAR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--target", type=Path, default=None)
    parser.add_argument("--distances", type=Path, default=DEFAULT_DISTANCE_PATH)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)
    try:
        run(args.year, args.seed, args.target, args.distances, args.out_dir)
    except GravityError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
