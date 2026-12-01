"""Figures for the Aqua Edge IEEE report.

Run from the repository root:  python3 report/make_figures.py [path/to/detection_trials.csv]
Numbers come from the team repository (riyaa42/aqua_edge, main f4817cc and branch cloud-baseline),
this repository's simulation results and the reference papers; each block names its source.
One theme for every figure: navy ink, teal = Aqua Edge, coral = cloud baseline / "before",
sand and slate = published systems.
"""
import csv
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figures")
os.makedirs(OUT, exist_ok=True)

INK, TEAL, AQUA = "#14213D", "#1B7F79", "#7CC6C1"
SAND, CORAL, SLATE, GRID = "#E3A857", "#C8553D", "#8D99AE", "#E4E8EE"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["TeX Gyre Termes", "Nimbus Roman", "Liberation Serif", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7,
    "axes.edgecolor": INK, "axes.labelcolor": INK, "text.color": INK,
    "xtick.color": INK, "ytick.color": INK, "axes.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "legend.frameon": False, "savefig.dpi": 300, "savefig.bbox": "tight",
    "savefig.pad_inches": 0.02, "hatch.linewidth": 0.5,
})
COL1, COL2 = 3.45, 7.1  # IEEE column / page widths, inches


def save(fig, name):
    fig.savefig(os.path.join(OUT, name + ".pdf"))
    fig.savefig(os.path.join(OUT, name + ".png"))
    plt.close(fig)


def label_bars(ax, bars, fmt="{:.2f}", dy=0.01, size=6.5):
    for b in bars:
        h = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, h + dy, fmt.format(h), ha="center", va="bottom",
                fontsize=size, color=INK)


def airtime_ms(pl, sf, bw=125e3, cr=1, preamble=8):
    """Semtech AN1200.13 time on air, explicit header, CRC on."""
    de = 1 if sf >= 11 else 0
    tsym = (2 ** sf) / bw
    n = 8 + max(math.ceil((8 * pl - 4 * sf + 28 + 16) / (4 * (sf - 2 * de))) * (cr + 4), 0)
    return ((preamble + 4.25) + n) * tsym * 1e3


# 1. Detection quality per module (experiments/results/tables/exp4_*; 870 controlled trials) ----
def fig_detection_f1():
    mods = ["Night\nflow", "Continuous\nflow", "Flow +\npressure", "Limit\ncheck", "Runoff\n(int8 NN)",
            "Chemical\n(int8 NN)", "Night\nuse", "Zero\nflow", "Sudden\nspike"]
    p = [1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 0.88, 0.97, 0.48]
    r = [1.00] * 9
    f = [1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 0.94, 0.98, 0.65]
    grp = [0, 0, 0, 1, 1, 1, 2, 2, 2]
    fig, ax = plt.subplots(figsize=(COL2, 2.05))
    x = np.arange(len(mods)) + np.array(grp) * 0.6
    w = 0.26
    ax.bar(x - w, p, w, color=AQUA, label="Precision", edgecolor=INK, linewidth=0.3)
    ax.bar(x, r, w, color=SLATE, label="Recall", edgecolor=INK, linewidth=0.3)
    b = ax.bar(x + w, f, w, color=TEAL, label="F1", edgecolor=INK, linewidth=0.3)
    label_bars(ax, b, dy=0.015, size=6)
    ax.set_xticks(x, mods)
    ax.set_ylim(0, 1.18)
    ax.set_ylabel("Score")
    for gx, name in [(x[1], "Leakage (flat node)"), (x[4], "Water quality (tank node)"),
                     (x[7], "Abnormal consumption (flat node)")]:
        ax.text(gx, 1.12, name, ha="center", fontsize=7.5, fontweight="bold", color=INK)
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.22))
    ax.grid(axis="x", visible=False)
    save(fig, "fig_detection_f1")


# 2. Detection delay distributions (detection_trials.csv) --------------------------------------
def fig_latency(csv_path):
    rows = list(csv.DictReader(open(csv_path)))
    want = [("wq_ph_low", "pH low"), ("wq_tds_high", "TDS high"), ("wq_turbidity_high", "Turbidity"),
            ("wq_runoff_like", "Runoff"), ("wq_chemical_like", "Chemical"),
            ("leak_flow_pressure_drop", "Leak, flow+pressure"), ("use_unusual_night", "Unusual night use"),
            ("use_sudden_spike", "Sudden spike"), ("leak_night_flow", "Leak, night flow"),
            ("leak_continuous_flow", "Leak, continuous flow")]
    data, names = [], []
    for key, name in want:
        d = [float(rw["delay_min"]) for rw in rows if rw["scenario"] == key and rw["delay_min"]]
        data.append(d)
        names.append(f"{name} (n={len(d)})")
    fig, ax = plt.subplots(figsize=(COL1, 2.6))
    y = np.arange(len(data))
    rng = np.random.default_rng(3)
    for i, d in enumerate(data):
        c = AQUA if i < 5 else TEAL
        ax.scatter(d, i + rng.uniform(-0.18, 0.18, len(d)), s=5, color=c, alpha=0.65, linewidths=0)
        ax.plot([np.median(d)] * 2, [i - 0.3, i + 0.3], color=INK, lw=1.2)
    ax.set_yticks(y, names)
    ax.set_xscale("log")
    ax.set_xlim(1, 400)
    ax.set_xlabel("Detection delay after onset (data minutes, log scale)")
    ax.axvline(15, color=CORAL, lw=0.8, ls="--")
    ax.text(16, len(data) - 0.6, "15 min", color=CORAL, fontsize=6.5)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    save(fig, "fig_latency")


# 3. Edge vs cloud on the same 21-node day (team branch cloud-baseline, README table) ------------
def fig_edge_cloud():
    fig, axs = plt.subplots(1, 3, figsize=(COL2, 1.85))
    specs = [
        ("Data sent in one day (kB)", ["Nodes", "Gateway"], [83, 297], [1368, 1060], "{:.0f}"),
        ("Shared channel busy (%)", ["Channel"], [1.3], [6.6], "{:.1f}"),
        ("Airtime (s per hour)", ["Per flat", "Gateway"], [0.34, 39], [5.6, 118], "{:g}"),
    ]
    for ax, (title, cats, e, c, fmt) in zip(axs, specs):
        x = np.arange(len(cats))
        w = 0.36
        b1 = ax.bar(x - w / 2, e, w, color=TEAL, edgecolor=INK, linewidth=0.3, label="Aqua Edge (edge)")
        b2 = ax.bar(x + w / 2, c, w, color=CORAL, edgecolor=INK, linewidth=0.3, label="Cloud baseline")
        top = max(e + c)
        label_bars(ax, b1, fmt, dy=top * 0.02, size=6)
        label_bars(ax, b2, fmt, dy=top * 0.02, size=6)
        ax.set_ylim(0, top * 1.2)
        ax.set_xticks(x, cats)
        ax.set_title(title)
        ax.grid(axis="x", visible=False)
    axs[1].legend(loc="upper left")
    fig.tight_layout(w_pad=1.2)
    save(fig, "fig_edge_cloud")


# 4. Protection delay vs uplink outage length (analytical model, Section VI-C) ----------------
def fig_outage():
    D = np.linspace(0, 24 * 60, 400)            # outage length, minutes
    demand = 20 * 540 / 1440                    # building draw, L/min (20 flats x 540 L/day)
    fig, axs = plt.subplots(1, 2, figsize=(COL2, 2.0))
    for d, name, ls in [(2, "contamination (limit check, 2 min)", "-"),
                        (9, "medium leak (flow+pressure, 9 min)", "--")]:
        u = np.linspace(0, 1, 2001)[None, :]
        cloud = np.maximum(d, D[:, None] * (1 - u)).mean(axis=1) + 0.05  # event at uniform time in outage
        cloud[D == 0] = d + 0.05
        axs[0].plot(D / 60, cloud, color=CORAL, ls=ls, lw=1.3, label=f"Cloud: {name}")
        axs[0].plot(D / 60, np.full_like(D, d), color=TEAL, ls=ls, lw=1.3, label=f"Edge: {name}")
        if d == 2:
            axs[1].plot(D / 60, cloud * demand, color=CORAL, lw=1.3, label="Cloud baseline")
            axs[1].plot(D / 60, np.full_like(D, d) * demand, color=TEAL, lw=1.3, label="Aqua Edge")
    axs[0].set_xlabel("Uplink outage length (h)")
    axs[0].set_ylabel("Mean time to protective action (min)")
    axs[0].set_yscale("log")
    axs[0].set_ylim(1, 3000)
    axs[0].legend(fontsize=5.8, loc="center right", bbox_to_anchor=(1.0, 0.42))
    axs[1].set_xlabel("Uplink outage length (h)")
    axs[1].set_ylabel("Contaminated water supplied (L)")
    axs[1].axvline(3.5, color=SLATE, lw=0.8, ls=":")
    axs[1].text(3.7, 3400, "3.5 h cut used\nin our tests", fontsize=6.3, color=SLATE)
    axs[1].legend(loc="upper left")
    for ax in axs:
        ax.set_xlim(0, 24)
    fig.tight_layout(w_pad=1.5)
    save(fig, "fig_outage")


# 5. Uplink messages per node per day across architectures -----------------------------------
def fig_messages():
    systems = [("Ali et al. [6]\n(cloud, 3 s stream)", 86400 / 3, SAND),
               ("Cloud baseline\n(1 min stream)", 1440, CORAL),
               ("Alghamdi et al. [2]\n(leak mode, 300 s)", 288, SAND),
               ("Alghamdi et al. [2]\n(normal, 1800 s)", 48, SAND),
               ("Aqua Edge\n(summaries + alerts)", 97, TEAL)]
    fig, ax = plt.subplots(figsize=(COL1, 2.1))
    y = np.arange(len(systems))
    vals = [s[1] for s in systems]
    bars = ax.barh(y, vals, color=[s[2] for s in systems], edgecolor=INK, linewidth=0.3)
    for b, v in zip(bars, vals):
        ax.text(v * 1.15, b.get_y() + b.get_height() / 2, f"{v:,.0f}", va="center", fontsize=6.5)
    ax.set_yticks(y, [s[0] for s in systems])
    ax.set_xscale("log")
    ax.set_xlim(10, 3e5)
    ax.set_xlabel("Uplink messages per node per day (log scale)")
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    save(fig, "fig_messages")


# 6. LoRa time on air per packet vs spreading factor -----------------------------------------
def fig_airtime():
    sfs = np.arange(7, 13)
    fig, ax = plt.subplots(figsize=(COL1, 2.0))
    for pl, name, c, m in [(14, "Beacon, 14 B (ours)", AQUA, "o"), (47, "Summary, 47 B (ours)", TEAL, "s"),
                           (75, "Summary as JSON, 75 B (dropped)", CORAL, "^"),
                           (51, "Leak packet, 51 B [2]", SAND, "D")]:
        ax.plot(sfs, [airtime_ms(pl, s) for s in sfs], marker=m, ms=3.2, color=c, lw=1.1, label=name)
    ax.set_yscale("log")
    ax.set_xlabel("Spreading factor (125 kHz, CR 4/5)")
    ax.set_ylabel("Time on air per packet (ms)")
    ax.axvspan(6.7, 7.3, color=AQUA, alpha=0.18, lw=0)
    ax.text(7.35, 1500, "all 21 nodes\nuse SF7 (ns-3)", fontsize=6.3, color=TEAL)
    ax.legend(loc="upper center", fontsize=6.2, ncol=2, bbox_to_anchor=(0.5, -0.22))
    save(fig, "fig_airtime")


# 7. Water-quality classifier vs Sharma et al. [1] (detection/quality/results.txt; [1] Table 2) --
def fig_quality_vs_sharma():
    fig, axs = plt.subplots(1, 3, figsize=(COL2, 1.9))
    names = ["Sharma et al. [1]", "Aqua Edge"]
    cols = [SAND, TEAL]
    b = axs[0].bar(names, [99.28, 98.39], color=cols, edgecolor=INK, linewidth=0.3, width=0.55)
    axs[0].errorbar([0, 1], [99.28, 98.39], yerr=[0.14, 0.13], fmt="none", ecolor=INK, capsize=2, lw=0.6)
    label_bars(axs[0], b, "{:.2f}%", dy=0.25, size=6.5)
    axs[0].set_ylim(95, 100.8)
    axs[0].set_title("5-fold CV accuracy (%)")
    b = axs[1].bar(names, [14.5 * 1024, 324], color=cols, edgecolor=INK, linewidth=0.3, width=0.55)
    axs[1].set_yscale("log")
    axs[1].set_ylim(100, 60000)
    for bb, t in zip(b, ["14.5 KB", "324 B"]):
        axs[1].text(bb.get_x() + bb.get_width() / 2, bb.get_height() * 1.25, t, ha="center", fontsize=6.5)
    axs[1].set_title("Model parameters (log)")
    ext = ["Kenya safe\nFPR", "IS-compliant\nGECCO FPR", "CSU ROSS\nFPR", "Kenya unsafe\nmiss rate"]
    v = [0.0, 0.0, 2.18, 0.02]
    b = axs[2].bar(ext, v, color=TEAL, edgecolor=INK, linewidth=0.3, width=0.55)
    label_bars(axs[2], b, "{:.2f}%", dy=0.06, size=6.2)
    axs[2].set_ylim(0, 2.8)
    axs[2].set_title("External data, error rate (%)")
    axs[2].tick_params(axis="x", labelsize=6)
    for ax in axs:
        ax.grid(axis="x", visible=False)
    fig.tight_layout(w_pad=1.2)
    save(fig, "fig_quality_vs_sharma")


# 8. Temporal anomaly detectors on GECCO 2019 (detection/quality/exp2_results.txt, exp1) -------
def fig_temporal():
    ae = [(0.198, 0.824, "q=.990,c=1"), (0.342, 0.754, "q=.995,c=1"), (0.419, 0.672, "q=.998,c=1"),
          (0.470, 0.649, "q=.999,c=1"), (0.540, 0.613, "q=.9995,c=1")]
    fig, axs = plt.subplots(1, 2, figsize=(COL2, 2.0), gridspec_kw={"width_ratios": [1.2, 1]})
    ax = axs[0]
    ax.plot([a[1] for a in ae], [a[0] for a in ae], color=TEAL, marker="o", ms=3, lw=1.1,
            label="Temporal int8 AE, confirm=1")
    ax.scatter([0.653, 0.569], [0.486, 0.642], color=TEAL, marker="*", s=40, zorder=3,
               label="Temporal int8 AE, confirm=3")
    ax.annotate("F1 = 0.604", (0.569, 0.642), (0.66, 0.74), fontsize=6.5,
                arrowprops=dict(arrowstyle="-", color=INK, lw=0.5))
    ax.scatter([0.074], [0.099], color=SAND, marker="s", s=16, label="EWMA residual")
    ax.scatter([0.004], [0.667], color=SLATE, marker="D", s=16, label="Fixed limits (TrinkwV)")
    ax.scatter([0.0], [0.0], color=CORAL, marker="x", s=18, label="CUSUM")
    ax.set_xlabel("Recall (event minutes)")
    ax.set_ylabel("Precision")
    ax.set_xlim(-0.03, 0.9)
    ax.set_ylim(-0.03, 0.8)
    ax.legend(fontsize=6, loc="lower left", bbox_to_anchor=(0.16, 0.0))
    ax = axs[1]
    det = ["Fixed limits", "CUSUM", "EWMA residual", "Static AE\n(exp. 1)", "Temporal AE\nq=.999, c=3",
           "Temporal AE\nq=.995, c=3"]
    ev = [1, 0, 9, 27, 21, 24]
    b = ax.barh(det, ev, color=[SLATE, CORAL, SAND, AQUA, TEAL, TEAL], edgecolor=INK, linewidth=0.3)
    for bb, v in zip(b, ev):
        ax.text(v + 0.4, bb.get_y() + bb.get_height() / 2, f"{v}/28", va="center", fontsize=6.3)
    ax.set_xlim(0, 32)
    ax.set_xlabel("GECCO events caught (of 28)")
    ax.invert_yaxis()
    ax.tick_params(axis="y", labelsize=6.3)
    ax.grid(axis="y", visible=False)
    fig.tight_layout(w_pad=1.2)
    save(fig, "fig_temporal")


# 9. Design iterations: what failed and what replaced it ----------------------------------------
def fig_iterations():
    items = [
        ("Packet collisions\n(48 h, 21 nodes)", 489, 0, "{:.0f}"),
        ("Leak false alarms\n(35-run benchmark)", 748, 0, "{:.0f}"),
        ("Small-leak delay\n(min)", 480, 179, "{:.0f}"),
        ("Runoff/chemical accuracy\nin overlap zone (%)", 62.6, 99.4, "{:.1f}"),
        ("Sudden-change\nprecision", 0.69, 1.00, "{:.2f}"),
        ("Uplink success, radio up\n(%)", 89.3, 100.0, "{:.1f}"),
        ("Bytes per summary\npacket", 75, 47, "{:.0f}"),
        ("Supply-cut recall\n(WNTR scenarios)", 0.0, 1.0, "{:.2f}"),
    ]
    fig, axs = plt.subplots(2, 4, figsize=(COL2, 3.0))
    for ax, (t, before, after, fmt) in zip(axs.flat, items):
        b = ax.bar(["Before", "After"], [before, after], color=[CORAL, TEAL], edgecolor=INK,
                   linewidth=0.3, width=0.6)
        top = max(before, after) or 1
        label_bars(ax, b, fmt, dy=top * 0.03, size=6.5)
        ax.set_ylim(0, top * 1.25)
        ax.set_title(t, fontsize=7)
        ax.tick_params(axis="y", labelsize=6)
        ax.grid(axis="x", visible=False)
    fig.tight_layout(h_pad=0.8, w_pad=0.8)
    save(fig, "fig_iterations")


# 10. Delivery ratio vs published LoRa water systems ------------------------------------------
def fig_pdr():
    sys_ = [("Alghamdi [2]\n1 km², normal", 100, SAND), ("Alghamdi [2]\n25 km², leak", 88, SAND),
            ("Mariadhason [4]\nLoRa/Wi-Fi", 99.8, SAND),
            ("Aqua Edge\nradio up", 100, TEAL), ("Aqua Edge,\nafter 3.5 h cut", 100, TEAL)]
    fig, ax = plt.subplots(figsize=(COL1, 1.9))
    b = ax.bar([s[0] for s in sys_], [s[1] for s in sys_], color=[s[2] for s in sys_], edgecolor=INK,
               linewidth=0.3, width=0.6)
    label_bars(ax, b, "{:.1f}%", dy=0.3, size=6.3)
    ax.set_ylim(80, 103)
    ax.set_ylabel("Delivered messages (%)")
    ax.tick_params(axis="x", labelsize=5.8)
    ax.grid(axis="x", visible=False)
    save(fig, "fig_pdr")


# 11. Consumption detectors on Building B incl. Babazadeh-style LZ78 (consumption validation) ---
def fig_consumption():
    cats = ["High use", "Night use", "Zero flow", "Sudden", "Irregular"]
    det = {"Statistical": [1, 1, 0, 1, 0], "Statistical +\nzero flow (ours)": [1, 1, 1, 1, 0],
           "LZ78 [3]": [0, 0, 0, 0, 0.21], "Combined": [0.60, 0.64, 1, 0.60, 0.21]}
    fp = {"Statistical": 0, "Statistical +\nzero flow (ours)": 0, "LZ78 [3]": 2.89, "Combined": 2.89}
    cols = [AQUA, TEAL, SAND, SLATE]
    fig, axs = plt.subplots(1, 2, figsize=(COL2, 1.9), gridspec_kw={"width_ratios": [2.4, 1]})
    x = np.arange(len(cats))
    w = 0.2
    for i, (k, v) in enumerate(det.items()):
        axs[0].bar(x + (i - 1.5) * w, v, w, color=cols[i], edgecolor=INK, linewidth=0.3,
                   label=k.replace("\n", " "))
    axs[0].set_xticks(x, cats)
    axs[0].set_ylabel("Event F1")
    axs[0].set_ylim(0, 1.15)
    axs[0].legend(ncol=4, fontsize=6, loc="upper center", bbox_to_anchor=(0.5, 1.16))
    b = axs[1].bar(list(fp), list(fp.values()), color=cols, edgecolor=INK, linewidth=0.3, width=0.6)
    label_bars(axs[1], b, "{:.2f}", dy=0.05, size=6.3)
    axs[1].set_ylabel("False alarms per flat-day")
    axs[1].set_ylim(0, 3.4)
    axs[1].tick_params(axis="x", labelsize=5.8)
    for ax in axs:
        ax.grid(axis="x", visible=False)
    fig.tight_layout(w_pad=1.2)
    save(fig, "fig_consumption")


# 12. Head-to-head on the same building (report/compare/run_comparison.py -> results/summary.json) --
CMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "compare", "results", "summary.json")
ORDER = [  # key, label, colour group
    ("aqua_edge_v2", "Aqua Edge v2 (ours)", "ours"), ("aqua_edge", "Aqua Edge (ours)", "ours"),
    ("cloud_aqua_edge_outage", "Cloud, 3.5 h outage", "cloud"),
    ("sharma_mlp", "Sharma [1]: MLP", "paper"), ("alghamdi_fixed", "Alghamdi [2]: fixed limit", "paper"),
    ("babazadeh_lz78", "Babazadeh [3]: LZ78", "paper"), ("pagano_forest_5min", "Pagano [5]: forest", "paper"),
    ("ali_mass_balance", "Ali [6]: mass balance", "paper"),
    ("isolation_forest", "Isolation forest", "generic"), ("autoencoder", "Autoencoder", "generic"),
    ("ewma", "EWMA chart", "generic"), ("cusum", "CUSUM", "generic"), ("min_night_flow", "Min. night flow", "generic"),
]
GROUP_COL = {"ours": TEAL, "cloud": CORAL, "paper": SAND, "generic": SLATE}
CAT_NAMES = ["High use", "Night use", "Zero flow", "Sudden", "Irregular"]


def fig_methods_heatmap():
    import json
    from matplotlib.colors import LinearSegmentedColormap
    d = json.load(open(CMP))
    cmap = LinearSegmentedColormap.from_list("aqua", ["#FFFFFF", AQUA, TEAL])
    fig, axs = plt.subplots(1, 2, figsize=(COL2, 2.85), sharey=True)
    for ax, key, title in zip(axs, ("methods", "shifted"), ("Main test (forms used for training)",
                                                           "Shifted test (unseen forms)")):
        S = d[key]
        M = np.array([[S[k]["cats"][c]["recall_any"] for c in ("HIGH", "NIGHT", "ZERO", "SUDDEN", "IRREGULAR")]
                      for k, _, _ in ORDER])
        ax.imshow(M, cmap=cmap, vmin=0, vmax=1, aspect="auto")
        for i, (k, _, _) in enumerate(ORDER):
            for j, c in enumerate(("HIGH", "NIGHT", "ZERO", "SUDDEN", "IRREGULAR")):
                v = S[k]["cats"][c]
                col = "white" if M[i, j] > 0.75 else INK
                ax.text(j, i - (0.13 if v["recall_named"] is not None else 0), f"{M[i, j]:.2f}",
                        ha="center", va="center", fontsize=6.3, color=col)
                if v["recall_named"] is not None:
                    ax.text(j, i + 0.28, f"named {v['recall_named']:.2f}", ha="center", va="center",
                            fontsize=4.6, color=col)
        ax.set_xticks(range(5), CAT_NAMES)
        ax.set_yticks(range(len(ORDER)), [lab for _, lab, _ in ORDER])
        ax.set_title(title)
        ax.grid(False)
        ax.tick_params(length=0)
        for sp in ax.spines.values():
            sp.set_visible(False)
        for tl, (_, _, g) in zip(ax.get_yticklabels(), ORDER):
            tl.set_color({"ours": TEAL, "cloud": CORAL, "paper": "#9A6A1E", "generic": INK}[g])
        ax.axhline(2.5, color=INK, lw=0.6); ax.axhline(7.5, color=INK, lw=0.6)
    fig.tight_layout(w_pad=0.8)
    save(fig, "fig_methods_heatmap")


def fig_methods_tradeoff():
    import json
    d = json.load(open(CMP))
    fig, ax = plt.subplots(figsize=(COL1, 2.35))
    offs = {"aqua_edge_v2": (6, 4), "aqua_edge": (7, 0), "sharma_mlp": (5, 3), "pagano_forest_5min": (-4, 6),
            "isolation_forest": (5, 2), "alghamdi_fixed": (6, 0), "autoencoder": (5, -3), "ewma": (-5, -4),
            "cusum": (5, -3), "babazadeh_lz78": (-6, 5), "min_night_flow": (5, 0)}
    short = {"aqua_edge_v2": "Aqua Edge v2", "aqua_edge": "Aqua Edge", "sharma_mlp": "Sharma [1]",
             "pagano_forest_5min": "Pagano [5]", "isolation_forest": "Isol. forest", "alghamdi_fixed": "Alghamdi [2]",
             "autoencoder": "Autoencoder", "ewma": "EWMA", "cusum": "CUSUM", "babazadeh_lz78": "Babazadeh [3]",
             "min_night_flow": "Min. night flow"}
    for k, _, g in ORDER:
        if k not in short:
            continue
        x = max(d["methods"][k]["long_fp_per_flat_day"], 1e-3)
        y = d["shifted"][k]["f1_any"]
        ax.scatter(x, y, s=34 if g == "ours" else 20, color=GROUP_COL[g], edgecolor=INK, linewidth=0.4, zorder=3)
        ha = "right" if offs[k][0] < 0 else "left"
        ax.annotate(short[k], (x, y), xytext=offs[k], textcoords="offset points", fontsize=5.8, ha=ha, va="center")
    ax.set_xscale("log")
    ax.set_xlim(0.02, 5)
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("False alarms per flat-day (14-day clean runs, log)")
    ax.set_ylabel("F1, shifted test")
    ax.fill_between([0.02, 0.06], 0.95, 1.05, color=AQUA, alpha=0.25, lw=0)
    save(fig, "fig_methods_tradeoff")


def fig_methods_latency():
    import json
    d = json.load(open(CMP))["methods"]
    keys = [("aqua_edge_v2", "Aqua Edge v2", TEAL, "o"), ("sharma_mlp", "Sharma [1]", SAND, "s"),
            ("pagano_forest_5min", "Pagano [5]", "#B9822E", "D"), ("alghamdi_fixed", "Alghamdi [2]", SLATE, "^"),
            ("isolation_forest", "Isolation forest", INK, "v"), ("cloud_aqua_edge_outage", "Cloud, outage", CORAL, "X")]
    cats = ("HIGH", "NIGHT", "SUDDEN", "IRREGULAR", "ZERO")
    fig, ax = plt.subplots(figsize=(COL1, 2.2))
    for i, (k, lab, col, mk) in enumerate(keys):
        xs, ys = [], []
        for j, c in enumerate(cats):
            v = d[k]["cats"][c]["median_latency_min"]
            if v is not None and d[k]["cats"][c]["recall_any"] >= 0.5:
                xs.append(max(v, 1)); ys.append(j + (i - 2.5) * 0.11)
        ax.scatter(xs, ys, color=col, marker=mk, s=18, edgecolor=INK, linewidth=0.3, label=lab, zorder=3)
    ax.set_xscale("log")
    ax.set_yticks(range(len(cats)), ["High use", "Night use", "Sudden", "Irregular", "Zero flow"])
    ax.invert_yaxis()
    ax.set_xlabel("Median minutes from onset to alert (log)")
    ax.legend(ncol=3, fontsize=5.6, loc="upper center", bbox_to_anchor=(0.45, 1.27), handletextpad=0.2,
              columnspacing=0.6)
    ax.grid(axis="y", visible=False)
    save(fig, "fig_methods_latency")


if __name__ == "__main__":
    trials = sys.argv[1] if len(sys.argv) > 1 else "experiments/results/detection_trials.csv"
    fig_detection_f1()
    fig_latency(trials)
    fig_edge_cloud()
    fig_outage()
    fig_messages()
    fig_airtime()
    fig_quality_vs_sharma()
    fig_temporal()
    fig_iterations()
    fig_pdr()
    fig_consumption()
    fig_methods_heatmap()
    fig_methods_tradeoff()
    fig_methods_latency()
    assert abs(airtime_ms(47, 7) - 92.4) < 0.5, "airtime formula drifted from the 92 ms in HANDOVER.md"
    print("figures written to", OUT)
