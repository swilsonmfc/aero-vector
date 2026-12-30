# Geography reference

Two files tie airports to the metro areas the demand model works in: which CBSA (Core Based
Statistical Area) each airport sits in, and how far apart any two of those CBSAs are. They are
built by `src/aero_vector/geography.py` into `data/geography/`:

- `airport_cbsa.csv`: `airport, state, cbsa, cbsa_title, treatment`, one row per airport.
- `cbsa_distance.csv`: `cbsa_a, cbsa_b, miles`, one row per unordered pair (`cbsa_a <= cbsa_b`),
  self pairs included.
- `provenance.json`: the delineation vintage, each input's URL and SHA-256, the rules below, and
  row counts.

## Vintage

One delineation, no other: **OMB Bulletin 23-01, July 2023**, as published in the Census
Bureau's `list1_2023.xlsx`. It is the vintage the Census 2023 Gazetteer files match. The date
and source are in `data/geography_pins.json` and copied into `provenance.json`. A different
vintage would change which counties belong to which CBSA, so the crosswalk and distances are
never mixed across vintages and no mapping between vintages is kept.

## Inputs

All public and free, pinned by URL and SHA-256 in `data/geography_pins.json`:

- FAA NASR `APT_BASE.csv`: public-use airports, their state and county.
- Census CBSA delineation file: which counties form each CBSA.
- Census Gazetteer, CBSAs: each CBSA's internal point (latitude, longitude) and land area.
- Census Gazetteer, counties: every county, so a county missing from the delineation is known
  to be rural and not a misspelling.

## Rebuilding

```sh
uv run python -m aero_vector.geography --pin    # first time: download, record SHA-256s
uv run python -m aero_vector.geography --fetch  # later: download and verify
uv run python -m aero_vector.geography --build  # no network; writes data/geography/
```

Raw downloads go to `data/raw/geography/`, which is git-ignored. `--build` is deterministic:
rows are sorted and miles have three decimals, so the same inputs give byte-identical files.
Review and commit the pins and `data/geography/` after `--pin` and `--build`.

## Rules

**Which airports.** Public-use airports with a three-letter FAA identifier. DB1B names airports
by three-letter codes, and private strips and heliports are never in it.

**Rural airports (treatment `rural`).** An airport in a county that belongs to no CBSA stays in
the crosswalk with `cbsa` = `NONE` and treatment `rural`. It is never dropped: a silent drop
would hide demand that exists, and the model can then choose to ignore it, or to give it its own
market, in one visible place. It has no row in the distance file, because it has no CBSA.

**Territories (treatment `territory`).** Airports in American Samoa, Guam, the Northern Mariana
Islands and the US Virgin Islands get `cbsa` = `NONE` and treatment `territory`, because OMB
delineates no CBSA there. They are kept and labelled apart from rural airports because the
reason differs: no delineation exists there, which is not the same as a county too small to
qualify. Puerto Rico is delineated by OMB, so its airports map to CBSAs like any state.

**Same-CBSA pairs.** The distance from a CBSA to itself, which is also the distance between two
airports in one CBSA, is `0.667 * sqrt(land_area / pi)` miles: two thirds of the radius of a
circle with the CBSA's land area. A zero would make a gravity model divide by zero and treat a
trip across town as free; a missing value would drop the market. This is the usual intra-zonal
distance in gravity models.

**Other pairs.** The great-circle distance in miles between the two CBSAs' Census internal
points, on a sphere of radius 3958.7613 miles. It is a straight-line measure, chosen because it
needs no routing data and matches how gravity models are usually fitted to air travel. The
distance file covers the CBSAs that hold at least one airport in the crosswalk, which keeps it
to a size that can be committed.
