"""Control market size per CBSA pair from DB1C, error metrics, and the split report.

Usage (from the repo root, after ``fetch_db1b`` and ``geography --build``)::

    uv run python -m aero_vector.market_size --year 2023 --seed 0

The run reads the pinned DB1C coupon files in ``data/raw/`` and the geography files in
``data/geography/``, and writes two files to ``results/``: the target
(``market_size_target_<year>.csv``) and the report (``market_size_report_<year>.json``). The
choices below are explained in ``docs/market_size.md``.

The market-size target
    A *market* is one ``(ItinID, MktID)`` of DB1C: its origin is the first coupon's origin and
    its destination the last coupon's destination. Each end airport maps to a CBSA through
    ``airport_cbsa.csv``; a market with an end airport in no CBSA (rural, territory) is dropped.
    Pairs are **undirected** (``cbsa_a < cbsa_b``) and **between two different CBSAs**. The pair
    universe is every such pair of the CBSAs in ``cbsa_distance.csv``. Passengers are the DB1C
    counts divided by the sampling rate (``SAMPLE_RATE`` 0.1: a 10% sample is multiplied by 10).
    The zero rule: a pair in the universe with no DB1C passengers has target 0, never a
    missing row.

Metrics
    MSE and MAE in passengers, and MSE and MAE on ``log1p`` scale. ``log1p`` keeps a zero target
    at zero; predictions are floored at 0 before the log, so a negative prediction cannot fail.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import random
import statistics
import sys
import zipfile
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from aero_vector.fetch_db1b import (
    CHUNK_SIZE,
    DEFAULT_PINS,
    DEFAULT_YEAR,
    FetchError,
    check_year,
    load_pins,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RAW_DIR = ROOT / "data" / "raw"
DEFAULT_GEOGRAPHY_DIR = ROOT / "data" / "geography"
DEFAULT_OUT_DIR = ROOT / "results"

SCHEMA_VERSION = 1
SAMPLE_RATE = 0.1
DEFAULT_SEED = 0
DEFAULT_REPEATS = 10
TEST_FRACTION = 0.2
CBSA_HOLDOUT_FRACTION = 0.3
NO_CBSA = "NONE"
METRIC_NAMES = ("mse", "mae", "log_mse", "log_mae")

Pair = tuple[str, str]
Fit = Callable[[dict[Pair, float]], Callable[[Pair], float]]


class MarketSizeError(Exception):
    """An input is missing or malformed."""


def _zip_csv(path: Path) -> io.TextIOWrapper:
    archive = zipfile.ZipFile(path)
    names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
    if not names:
        raise MarketSizeError(f"{path.name} has no csv member")
    return io.TextIOWrapper(archive.open(names[0]), encoding="utf-8-sig", newline="")


def read_markets(path: Path) -> Iterator[tuple[str, str, float]]:
    """Yield ``(origin, dest, passengers)`` for each market of one DB1C coupon file.

    Coupons are grouped by ``(ItinID, MktID)`` and ordered by ``SeqNum``. Rows of one
    itinerary all sit in one quarter file, so grouping per file is complete.
    """
    markets: dict[tuple[str, str], list] = {}
    with _zip_csv(path) as handle:
        for row in csv.DictReader(handle):
            key = (row["ItinID"].strip(), row["MktID"].strip())
            seq = int(float(row["SeqNum"]))
            coupons = markets.setdefault(key, [])
            coupons.append(
                (seq, row["Origin"].strip(), row["Dest"].strip(), float(row["Passengers"]))
            )
    for coupons in markets.values():
        coupons.sort()
        yield coupons[0][1], coupons[-1][2], coupons[0][3]


def load_crosswalk(path: Path) -> dict[str, str]:
    """Airport code to CBSA code from ``airport_cbsa.csv``; airports in no CBSA are left out."""
    with path.open(newline="") as handle:
        return {
            r["airport"]: r["cbsa"] for r in csv.DictReader(handle) if r["cbsa"] != NO_CBSA
        }


def universe_pairs(distance_path: Path) -> list[Pair]:
    """Every undirected pair of two different CBSAs in ``cbsa_distance.csv``, sorted."""
    with distance_path.open(newline="") as handle:
        pairs = {
            (r["cbsa_a"], r["cbsa_b"]) for r in csv.DictReader(handle) if r["cbsa_a"] != r["cbsa_b"]
        }
    return sorted(pairs)


def pair_key(a: str, b: str) -> Pair:
    return (a, b) if a <= b else (b, a)


def count_pairs(
    markets: Iterable[tuple[str, str, float]], crosswalk: dict[str, str]
) -> dict[Pair, float]:
    """Sampled passengers per undirected CBSA pair; markets that leave no pair are dropped."""
    counts: dict[Pair, float] = {}
    for origin, dest, passengers in markets:
        a, b = crosswalk.get(origin), crosswalk.get(dest)
        if a is None or b is None or a == b:
            continue
        key = pair_key(a, b)
        counts[key] = counts.get(key, 0.0) + passengers
    return counts


def build_target(
    counts: dict[Pair, float], universe: Iterable[Pair], sample_rate: float = SAMPLE_RATE
) -> dict[Pair, float]:
    """Control market size (passengers) for every pair of ``universe``.

    A sampled count is scaled up by ``1 / sample_rate`` (a 10% sample is multiplied by 10).
    A pair with no passengers gets 0, so the result has one entry per universe pair.
    """
    if not 0 < sample_rate <= 1:
        raise MarketSizeError(f"sample rate must be in (0, 1], got {sample_rate}")
    scale = 1 / sample_rate
    return {pair: counts.get(pair, 0.0) * scale for pair in universe}


def metrics(y_true: list[float], y_pred: list[float]) -> dict[str, float]:
    """MSE and MAE in passengers, and MSE and MAE on ``log1p`` scale (predictions floored at 0)."""
    if len(y_true) != len(y_pred) or not y_true:
        raise MarketSizeError("metrics need equal-length, non-empty lists")
    n = len(y_true)
    err = [p - t for t, p in zip(y_true, y_pred, strict=True)]
    log_err = [
        math.log1p(max(p, 0.0)) - math.log1p(t) for t, p in zip(y_true, y_pred, strict=True)
    ]
    return {
        "mse": sum(e * e for e in err) / n,
        "mae": sum(abs(e) for e in err) / n,
        "log_mse": sum(e * e for e in log_err) / n,
        "log_mae": sum(abs(e) for e in log_err) / n,
    }


def random_split(
    pairs: list[Pair], rng: random.Random, test_fraction: float = TEST_FRACTION
) -> tuple[list[Pair], list[Pair]]:
    shuffled = list(pairs)
    rng.shuffle(shuffled)
    n_test = max(1, round(len(shuffled) * test_fraction))
    return sorted(shuffled[n_test:]), sorted(shuffled[:n_test])


def cbsa_holdout_split(
    pairs: list[Pair], rng: random.Random, holdout_fraction: float = CBSA_HOLDOUT_FRACTION
) -> tuple[list[Pair], list[Pair]]:
    """Hold out whole CBSAs: test pairs have both ends held out, train pairs neither.

    A pair with exactly one held-out CBSA is in neither set, so no held-out CBSA appears in
    any training pair.
    """
    cbsas = sorted({c for pair in pairs for c in pair})
    n_hold = max(2, round(len(cbsas) * holdout_fraction))
    held = set(rng.sample(cbsas, n_hold))
    train = [p for p in pairs if p[0] not in held and p[1] not in held]
    test = [p for p in pairs if p[0] in held and p[1] in held]
    return train, test


def train_mean(train: dict[Pair, float]) -> Callable[[Pair], float]:
    """Reference predictor: the mean training target for every pair (not a gravity fit)."""
    mean = sum(train.values()) / len(train)
    return lambda pair: mean


def evaluate(
    target: dict[Pair, float], splits: list[tuple[list[Pair], list[Pair]]], fit: Fit = train_mean
) -> list[dict[str, float]]:
    results = []
    for train, test in splits:
        predict = fit({p: target[p] for p in train})
        results.append(
            metrics([target[p] for p in test], [predict(p) for p in test])
        )
    return results


def summarize(results: list[dict[str, float]]) -> dict[str, dict[str, float]]:
    """Mean and standard deviation of each metric over the repeats."""
    return {
        name: {
            "mean": statistics.fmean(r[name] for r in results),
            "std": statistics.stdev(r[name] for r in results) if len(results) > 1 else 0.0,
        }
        for name in METRIC_NAMES
    }


def run_report(
    target: dict[Pair, float],
    seed: int = DEFAULT_SEED,
    repeats: int = DEFAULT_REPEATS,
    test_fraction: float = TEST_FRACTION,
    holdout_fraction: float = CBSA_HOLDOUT_FRACTION,
    fit: Fit = train_mean,
) -> dict:
    """The metric report: repeated random splits, and one split holding out whole CBSAs.

    The same ``seed`` always gives the same splits and so the same numbers.
    """
    if repeats < 10:
        raise MarketSizeError("at least 10 repeats are required")
    pairs = sorted(target)
    rng = random.Random(seed)
    random_splits = [random_split(pairs, rng, test_fraction) for _ in range(repeats)]
    holdout = cbsa_holdout_split(pairs, rng, holdout_fraction)
    return {
        "predictor": fit.__name__,
        "random_pairs": {
            "repeats": repeats,
            "test_fraction": test_fraction,
            "train_pairs": [len(t) for t, _ in random_splits],
            "test_pairs": [len(t) for _, t in random_splits],
            "metrics": summarize(evaluate(target, random_splits, fit)),
        },
        "holdout_cbsas": {
            "holdout_fraction": holdout_fraction,
            "train_pairs": len(holdout[0]),
            "test_pairs": len(holdout[1]),
            "metrics": evaluate(target, [holdout], fit)[0] if holdout[1] else None,
        },
    }


def write_target(path: Path, target: dict[Pair, float]) -> str:
    """Write the target sorted by pair; return its SHA-256."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["cbsa_a", "cbsa_b", "passengers"])
        for (a, b), value in sorted(target.items()):
            writer.writerow([a, b, f"{value:.3f}"])
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_all(
    year: int = DEFAULT_YEAR,
    seed: int = DEFAULT_SEED,
    repeats: int = DEFAULT_REPEATS,
    sample_rate: float = SAMPLE_RATE,
    pins_path: Path = DEFAULT_PINS,
    raw_dir: Path = DEFAULT_RAW_DIR,
    geography_dir: Path = DEFAULT_GEOGRAPHY_DIR,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> dict:
    """Build the target for ``year`` and write the target file and the report file."""
    pins = load_pins(pins_path)
    check_year(pins, year)
    files = [raw_dir / f["name"] for f in pins["files"] if "DB1BCoupon" in f["name"]]
    for path in files:
        if not path.exists():
            raise MarketSizeError(f"missing input {path} (run fetch_db1b)")
    crosswalk = load_crosswalk(geography_dir / "airport_cbsa.csv")
    universe = universe_pairs(geography_dir / "cbsa_distance.csv")
    counts: dict[Pair, float] = {}
    for path in files:
        for pair, value in count_pairs(read_markets(path), crosswalk).items():
            counts[pair] = counts.get(pair, 0.0) + value
    target = build_target(counts, universe, sample_rate)

    target_path = out_dir / f"market_size_target_{year}.csv"
    target_sha = write_target(target_path, target)
    report = {
        "schema_version": SCHEMA_VERSION,
        "year": year,
        "seed": seed,
        "sample_rate": sample_rate,
        "pins_vintage": pins.get("vintage"),
        "pair_universe": {
            "directed": False,
            "pairs": len(universe),
            "pairs_with_passengers": sum(1 for v in target.values() if v > 0),
            "pairs_zero": sum(1 for v in target.values() if v == 0),
        },
        "target_file": target_path.name,
        "target_sha256": target_sha,
        **run_report(target, seed, repeats),
    }
    (out_dir / f"market_size_report_{year}.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--year", type=int, default=DEFAULT_YEAR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--repeats", type=int, default=DEFAULT_REPEATS)
    parser.add_argument("--sample-rate", type=float, default=SAMPLE_RATE)
    parser.add_argument("--pins", type=Path, default=DEFAULT_PINS)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--geography-dir", type=Path, default=DEFAULT_GEOGRAPHY_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)
    try:
        build_all(
            args.year, args.seed, args.repeats, args.sample_rate,
            args.pins, args.raw_dir, args.geography_dir, args.out_dir,
        )
    except (MarketSizeError, FetchError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
