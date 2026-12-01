"""Run every method on the same building and score it on the five usage problems.

    uv run --project simulation --with scikit-learn python report/compare/run_comparison.py [--quick]

Train seeds 101-105 (supervised models), validation seeds 151-153 (alarm levels and the v2 switch
floor), test seeds 201-220 (scores),
long clean runs: 14 days on seeds 601-605 (false alarms over a long time).
Writes report/compare/results/summary.json and alerts.csv.
"""
import csv
import json
import multiprocessing as mp
import os
import sys
import time
import tracemalloc

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench  # noqa: E402
import methods as M  # noqa: E402

QUICK = "--quick" in sys.argv
TRAIN = (101, 102) if QUICK else (101, 102, 103, 104, 105)
VAL = (151,) if QUICK else (151, 152, 153)
TEST = (201, 202) if QUICK else tuple(range(201, 221))
LONG = (601,) if QUICK else (601, 602, 603, 604, 605)
LONG_H = 14 * 24
OUTAGE_LEAD, OUTAGE_MIN = 30, 210      # cloud variant: the internet is down from 30 min before onset, 3.5 h
WINDOW_AFTER = 60                      # an alert counts if it starts between onset and 60 min after the end
METHODS = []


def run_seed(args):
    seed, hours, variant = args
    rows = []
    for c in bench.cases([seed], hours, variant):
        if variant != "main" and c["scen"] == "normal":
            continue                      # the shifted set reuses the main set's clean days
        if hours > 72 and c["scen"] != "normal":
            continue
        for meth in METHODS:
            for t, lab in meth.detect(c):
                rows.append((variant, meth.name, seed, c["flat"], c["scen"], c["start"], c["end"], t, lab))
    return rows


def tune_v2(train_cases):
    """Lowest switch-count floor with no irregular-use alarm on the clean training days."""
    normal = [c for c in train_cases if c["scen"] == "normal"]
    for floor in range(8, 61, 2):
        M.SwitchRateDetector.SW_FLOOR = floor
        meth = M.Streaming("x", M.SwitchRateDetector, "", "", "")
        if not any(lab == "IRREGULAR" for c in normal for _, lab in meth.detect(c)):
            return floor
    return 60


def score(rows, meths, n_test_cases, normal_days, long_days):
    by = {}
    for r in rows:
        by.setdefault((r[0], r[1], r[2], r[3]), []).append(r)
    out = {}
    for meth in meths:
        res = {"paper": meth.paper, "where": meth.where, "note": meth.note,
               "names_category": meth.names_category, "cats": {}}
        fp = tp = 0
        for cat in bench.CATS:
            hit_any = hit_named = 0
            lat = []
            for (seed, flat, start, end) in n_test_cases[cat]:
                al = by.get((meth.name, seed, flat, cat), [])
                fp += sum(1 for a in al if a[6] < start)
                win = [a for a in al if start <= a[6] <= end + WINDOW_AFTER]
                named = [a for a in win if a[7] == cat]
                if win:
                    hit_any += 1
                    lat.append(min(a[6] for a in win) - start)
                if named:
                    hit_named += 1
            n = len(n_test_cases[cat])
            tp += hit_any
            res["cats"][cat] = {"n": n, "recall_any": hit_any / n,
                                "recall_named": hit_named / n if meth.names_category else None,
                                "median_latency_min": float(np.median(lat)) if lat else None}
        nfp = sum(1 for r in rows if r[0] == meth.name and r[3] == "normal" and r[1] in TEST)
        lfp = sum(1 for r in rows if r[0] == meth.name and r[3] == "normal" and r[1] in LONG)
        fp += nfp
        res["false_alarms_test_normal"] = nfp
        res["fp_per_flat_day"] = nfp / normal_days
        res["long_false_alarms"] = lfp
        res["long_fp_per_flat_day"] = lfp / long_days
        res["precision"] = tp / (tp + fp) if tp + fp else 0.0
        rec = np.mean([res["cats"][c]["recall_any"] for c in bench.CATS])
        res["mean_recall_any"] = float(rec)
        res["f1_any"] = 2 * res["precision"] * rec / (res["precision"] + rec) if res["precision"] + rec else 0.0
        if meth.names_category:
            rn = np.mean([res["cats"][c]["recall_named"] for c in bench.CATS])
            res["mean_recall_named"] = float(rn)
        out[meth.name] = res
    return out


def cloud_variant(rows, name="aqua_edge"):
    """Same detector at a cloud server: alerts raised while the internet is down arrive when it is back."""
    out = []
    for r in rows:
        if r[0] != name or r[1] not in TEST:
            continue
        t = r[6]
        if r[4] is not None:
            o0 = r[4] - OUTAGE_LEAD
            if o0 <= t < o0 + OUTAGE_MIN:
                t = o0 + OUTAGE_MIN
        out.append(("cloud_aqua_edge_outage",) + r[1:6] + (t, r[7]))
    return out


def resources(meths, case):
    res = {}
    for meth in meths:
        tracemalloc.start()
        t0 = time.perf_counter()
        meth.detect(case)
        dt = time.perf_counter() - t0
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        res[meth.name] = {"us_per_minute": dt / len(case["flow"]) * 1e6, "peak_kb": peak / 1024,
                          "model_bytes": meth.size_bytes() if hasattr(meth, "size_bytes") else None}
    return res


def main():
    global METHODS
    t0 = time.time()
    print("simulating training seeds", TRAIN, flush=True)
    train = list(bench.cases(TRAIN))
    val = list(bench.cases(VAL))
    meths = M.all_methods()
    M.SwitchRateDetector.SW_FLOOR = tune_v2(val)
    print("v2 switch floor", M.SwitchRateDetector.SW_FLOOR, flush=True)
    for meth in meths:
        t1 = time.time()
        if hasattr(meth, "fit"):
            meth.fit(train)
        if hasattr(meth, "tune"):
            meth.tune(val)
        print(f"fit {meth.name} {time.time() - t1:.0f}s thr={getattr(meth, 'thr', '-')}", flush=True)
    METHODS = meths
    jobs = ([(s, 72, "main") for s in TEST] + [(s, 72, "shifted") for s in TEST]
            + [(s, LONG_H, "main") for s in LONG])
    with mp.get_context("fork").Pool(min(len(jobs), os.cpu_count() - 1)) as pool:
        allrows = [r for part in pool.imap_unordered(run_seed, jobs) for r in part]
    print(f"ran {len(jobs)} seed jobs, {len(allrows)} alerts, {time.time() - t0:.0f}s", flush=True)
    clean = [r[1:] for r in allrows if r[4] == "normal"]
    rows_by = {}
    for variant in ("main", "shifted"):
        rows = clean + [r[1:] for r in allrows if r[0] == variant and r[4] != "normal"]
        rows_by[variant] = rows + cloud_variant(rows)
    nflats = len(bench.flats())
    normal_days = len(TEST) * nflats * 2
    long_days = len(LONG) * nflats * (LONG_H / 24 - 1)

    class Cloud:
        name, paper, where, note, names_category = ("cloud_aqua_edge_outage", "Cloud baseline",
                                                    "cloud, 3.5 h outage at onset", "same rules at a server", True)
    summaries = {}
    for variant in ("main", "shifted"):
        n_test = {cat: [] for cat in bench.CATS}
        for seed in TEST:
            for i, f in enumerate(bench.flats()):
                for j, cat in enumerate(bench.CATS, start=1):
                    rng = np.random.default_rng([seed, i, j])
                    _, s, e = bench.inject(np.zeros(72 * 60), cat, rng, variant)
                    n_test[cat].append((seed, f, s, e))
        summaries[variant] = score(rows_by[variant], meths + [Cloud()], n_test, normal_days, long_days)
    summary = summaries["main"]
    one = next(c for c in bench.cases([TEST[0]]) if c["scen"] == "normal")
    rs = resources(meths, one)
    for k, v in rs.items():
        for sm in summaries.values():
            sm[k]["resources"] = v
    meta = {"train_seeds": TRAIN, "validation_seeds": VAL, "test_seeds": TEST, "long_seeds": LONG, "long_days_each": LONG_H / 24,
            "flats": nflats, "events_per_category": len(n_test["HIGH"]), "test_normal_flat_days": normal_days,
            "long_normal_flat_days": long_days, "target_fp_for_tuning": M.TARGET_FP,
            "v2_switch_floor": M.SwitchRateDetector.SW_FLOOR, "runtime_s": round(time.time() - t0)}
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    tag = "_quick" if QUICK else ""
    with open(os.path.join(HERE, "results", f"summary{tag}.json"), "w") as f:
        json.dump({"meta": meta, "methods": summaries["main"], "shifted": summaries["shifted"]}, f, indent=1)
    with open(os.path.join(HERE, "results", f"alerts{tag}.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["variant", "method", "seed", "flat", "scenario", "start_min", "end_min", "alert_min", "label"])
        w.writerows(allrows)
    for variant, summary in summaries.items():
        print(f"\n[{variant}]\n{'method':24s} {'P':>5s} {'FP/d':>6s} {'longFP/d':>8s} "
              + " ".join(f"{c[:5]:>11s}" for c in bench.CATS))
        for k, v in summary.items():
            cells = []
            for c in bench.CATS:
                d = v["cats"][c]
                named = f"/{d['recall_named']:.2f}" if d["recall_named"] is not None else "     "
                cells.append(f"{d['recall_any']:.2f}{named}")
            print(f"{k:24s} {v['precision']:5.2f} {v['fp_per_flat_day']:6.3f} {v['long_fp_per_flat_day']:8.3f} "
                  + " ".join(f"{x:>11s}" for x in cells))
    print("meta", meta)


if __name__ == "__main__":
    main()
