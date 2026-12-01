# Head-to-head comparison of usage-anomaly methods

This folder holds the code and results behind Section VIII-B ("Head-to-head on one building"),
Table IV and Figs. 5-7 of the report.

## What it does

All 12 methods (Aqua Edge, Aqua Edge v2, our versions of the methods in the five reference papers,
and five standard detectors) run on the same simulated building:

- Building B: rooftop tank, gravity down pipe, 5 floors x 4 flats = 20 flats, simulated in EPANET
  (WNTR) at 1-minute steps, with bursty water use for each flat.
- Day 1 is for learning, and one problem is injected on day 2 (high use, night use, zero flow,
  sudden change, irregular use).
- Seeds: 101-105 train, 151-153 validation (every alarm level is set here), 201-220 test,
  601-605 fourteen-day clean runs.
- Test size: 400 events per problem type, 800 clean test flat-days and 1,300 long-run flat-days,
  plus a "shifted" test with problem forms no method was tuned on.

## Files

| File | What it is |
|---|---|
| `bench.py` | the shared building, water use and injected problems |
| `methods.py` | all methods, the tuning rule and the scoring helpers |
| `team_detectors.py` | copy of `detection/consumption/detectors.py` (Aqua Edge and LZ78) |
| `build_society.py` | the building model with bursty water use |
| `run_comparison.py` | trains, tunes, runs every method and scores them |
| `results/summary.json` | the full results used in the report |

## How to run it

From the repository root:

```
uv run --project simulation --with scikit-learn python -W ignore report/compare/run_comparison.py          # full run
uv run --project simulation --with scikit-learn python -W ignore report/compare/run_comparison.py --quick  # about 1 minute
uv run --project simulation python report/make_figures.py                                                    # redraws all report figures
```

The full run writes `results/summary.json` (the numbers in Table IV) and `results/alerts.csv`
(every alert, not stored in git because it is large). Every seed is fixed, so a rerun gives the same
numbers.
