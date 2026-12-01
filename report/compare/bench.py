"""Shared test bench: the same apartment building, the same water use, the same injected problems.

Every method in methods.py is run on exactly these series, so the comparison is fair.

Building: building B of simulation/scripts/build_society.py (rooftop tank, gravity down pipe,
ground + 4 floors, 4 flats per floor = 20 flats), simulated in EPANET (WNTR) at 1-minute steps.
Each flat gets its own bursty routine (make_bursty_pattern) from a seed.
Day 1 is the learning day for every method; problems are injected on day 2.
"""
import os
import sys
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # local copy of build_society.py
import build_society as S  # noqa: E402

CATS = ("HIGH", "NIGHT", "ZERO", "SUDDEN", "IRREGULAR")
CAT_LONG = {"HIGH": "UNUSUAL_HIGH_CONSUMPTION", "NIGHT": "UNUSUAL_NIGHT_CONSUMPTION",
            "ZERO": "PROLONGED_ZERO_FLOW", "SUDDEN": "SUDDEN_CONSUMPTION_CHANGE",
            "IRREGULAR": "IRREGULAR_BURST_PATTERN"}
LONG_CAT = {v: k for k, v in CAT_LONG.items()}
FLOORS = S.FLOORS


def flats():
    return [S.flat_name("B", f, k) for f in range(S.FLOORS) for k in range(1, S.FLATS_PER_FLOOR + 1)]


def floor_of(flat):
    c = flat.split("-")[1][0]
    return 0 if c == "G" else int(c)


def simulate(seed, hours=72):
    """Building B for `hours` at 1-minute steps. Returns {flat: L/s array}, {floor: L/s into that floor}."""
    S.BUILDINGS = ["B"]
    wn = S.build(leak=False, bursty=True)
    rng = np.random.default_rng(seed)
    days = (hours + 23) // 24 + 1
    for f in flats():
        wn.get_pattern(f).multipliers = np.array(S.make_bursty_pattern(rng, days=days, step_min=5))
    wn.options.time.duration = hours * 3600 - 60
    wn.options.time.hydraulic_timestep = 60
    wn.options.time.report_timestep = 60
    import wntr
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        res = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=os.path.join(td, "sim"))
    q = res.link["flowrate"]
    flow = {f: np.clip(q[f"{f}-P"].values * 1000.0, 0, None) for f in flats()}
    # Down pipe DT{f} feeds floor f and every floor below it, so floor f's own intake is the difference.
    dt = {f: q[f"B-DT{f}"].values * 1000.0 for f in range(FLOORS)}
    floor_in = {f: dt[f] - (dt[f - 1] if f > 0 else 0.0) for f in range(FLOORS)}
    return flow, floor_in


def inject(arr, cat, rng, variant="main"):
    """Add one problem on day 2. Same kinds as the team's eval_building_b.py, but onset, length and size
    are drawn at random around the team's values so no method can be tuned to one fixed case."""
    out = arr.copy()
    D = 1440
    if variant == "shifted":
        return inject_shifted(out, cat, rng)
    if cat == "HIGH":          # team: 10:00, 75 min, +0.18 L/s
        s = D + int(rng.integers(9 * 60, 16 * 60)); e = s + int(rng.integers(70, 121))
        out[s:e] += rng.uniform(0.14, 0.24)
    elif cat == "NIGHT":       # team: 02:00, 25 min, +0.12 L/s
        s = D + int(rng.integers(90, 210)); e = s + int(rng.integers(20, 36))
        out[s:e] += rng.uniform(0.09, 0.15)
    elif cat == "ZERO":        # team: 25 h from midnight
        s = D + int(rng.integers(0, 240)); e = s + int(rng.integers(25 * 60, 28 * 60))
        out[s:e] = 0.0
    elif cat == "SUDDEN":      # team: 07:00-19:00, x2.5 + 0.025 L/s
        s = D + int(rng.integers(6 * 60, 9 * 60)); e = s + int(rng.integers(10 * 60, 13 * 60))
        out[s:e] = out[s:e] * rng.uniform(2.2, 3.0) + 0.025
    elif cat == "IRREGULAR":   # team: 13:00-16:00, random fixture switching every minute
        s = D + int(rng.integers(11 * 60, 16 * 60)); e = s + int(rng.integers(150, 211))
        out[s:e] = rng.choice([0.0, 0.04, 0.12, 0.28], size=e - s, p=[0.30, 0.30, 0.25, 0.15])
    else:
        raise ValueError(cat)
    return out, s, e


def inject_shifted(out, cat, rng):
    """The same five problems in forms no method was trained or tuned on (generalisation test)."""
    D = 1440
    if cat == "HIGH":          # garden hose left on in the evening: smaller but longer
        s = D + int(rng.integers(16 * 60, 19 * 60)); e = s + int(rng.integers(120, 241))
        out[s:e] += rng.uniform(0.09, 0.13)
    elif cat == "NIGHT":       # a long, gentler night use (e.g. a washing machine run)
        s = D + int(rng.integers(60, 210)); e = s + int(rng.integers(40, 61))
        out[s:e] += rng.uniform(0.07, 0.10)
    elif cat == "ZERO":        # a longer shut-off or a stuck meter
        s = D + int(rng.integers(0, 360)); e = s + int(rng.integers(30 * 60, 40 * 60))
        out[s:e] = 0.0
    elif cat == "SUDDEN":      # guests staying: smaller rise, most of the day
        s = D + int(rng.integers(5 * 60, 7 * 60)); e = s + int(rng.integers(16 * 60, 19 * 60))
        out[s:e] = out[s:e] * rng.uniform(1.8, 2.2) + 0.015
    elif cat == "IRREGULAR":   # erratic switching every 2 minutes between other levels
        s = D + int(rng.integers(9 * 60, 17 * 60)); e = s + int(rng.integers(90, 151))
        lv = rng.choice([0.0, 0.02, 0.08, 0.20], size=(e - s + 1) // 2, p=[0.35, 0.25, 0.25, 0.15])
        out[s:e] = np.repeat(lv, 2)[:e - s]
    else:
        raise ValueError(cat)
    return out, s, e


def cases(seeds, hours=72, variant="main"):
    """Every (seed, flat, scenario) case: flow, the flat's floor intake with the same change, onset, end."""
    for seed in seeds:
        flow, floor_in = simulate(seed, hours)
        for i, f in enumerate(flats()):
            base = flow[f]
            for j, scen in enumerate(("normal",) + CATS):
                if scen == "normal":
                    arr, s, e = base, None, None
                else:
                    arr, s, e = inject(base, scen, np.random.default_rng([seed, i, j]), variant)
                yield {"seed": seed, "flat": f, "scen": scen, "flow": arr, "start": s, "end": e,
                       "floor_in": floor_in[floor_of(f)] + (arr - base),
                       "floor_out": sum(flow[g] for g in flats() if floor_of(g) == floor_of(f)) + (arr - base)}
