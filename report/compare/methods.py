"""Every detection method in the comparison, re-built so it runs on the same 1-minute flat meter data.

Each method: detect(case) -> list of (minute, label). label is one of bench.CATS when the method
names the problem, or "ANY" when it only says "something is wrong".

Fairness rules (the same for every method):
  * day 1 of each series is the only per-flat learning data (hour-of-day normal use);
  * supervised models train on separate seeds (never the test seeds);
  * methods with a free alarm level get it set on clean validation days (seeds used for nothing else),
    at the most sensitive level that gives at most TARGET_FP false alarms per flat-day there.
"""
from collections import deque
import math

import numpy as np

import team_detectors as TD
from bench import CATS, LONG_CAT

DAY = 1440
TARGET_FP = 0.1          # false alarms per flat-day allowed on the validation days when tuning a level
COOLDOWN = 60            # the same label is not repeated within 60 min (as in the team detectors)


# ---------------------------------------------------------------- shared helpers
def alarms(times, labels, k=1):
    """k evaluations in a row that are not normal -> an alarm with the current label, then a cooldown."""
    out, run, last = [], 0, {}
    for t, lab in zip(times, labels):
        run = run + 1 if lab else 0
        if run >= k and t - last.get(lab, -1e9) >= COOLDOWN:
            out.append((int(t), lab))
            last[lab] = t
    return out


def tune(score_series, k, target=TARGET_FP):
    """Lowest threshold whose alarms on clean training series stay at or below `target` per flat-day.
    score_series: list of (times, scores, flat_days)."""
    allv = np.concatenate([s for _, s, _ in score_series])
    days = sum(d for _, _, d in score_series)
    cands = np.unique(np.quantile(allv, np.linspace(0.90, 1.0, 400)))
    for thr in cands:
        n = sum(len(alarms(t, np.where(s > thr, "ANY", ""), k)) for t, s, _ in score_series)
        if n / days <= target:
            return float(thr)
    return float(allv.max()) + 1e-9


def rolling_mean(x, w):
    c = np.concatenate([[0.0], np.cumsum(x)])
    i = np.arange(1, len(x) + 1)
    lo = np.maximum(0, i - w)
    return (c[i] - c[lo]) / (i - lo)


def quantize(x):
    return np.digitize(x, [0.002, 0.02, 0.06, 0.15, 0.35], right=True)


def features(arr, step=1):
    """Causal features on data reported every `step` minutes (each value = mean over that step).
    Row t uses only data up to the end of step t. Returns (minute of each row, feature matrix)."""
    n = len(arr) // step
    x = arr[:n * step].reshape(n, step).mean(1)
    per_h = 60 // step
    hours = (np.arange(n) * step // 60) % 24
    d1 = DAY // step
    bm = np.array([x[:d1][hours[:d1] == h].mean() for h in range(24)])
    bs = np.array([x[:d1][hours[:d1] == h].std() for h in range(24)])
    w15, w60, w360 = max(1, 15 // step), per_h, 6 * per_h
    m15, m60, m360 = rolling_mean(x, w15), rolling_mean(x, w60), rolling_mean(x, w360)
    sq60 = rolling_mean(x * x, w60)
    zero60 = rolling_mean((x <= 0.002).astype(float), w60)
    q = quantize(x)
    sw = np.concatenate([[0], (np.diff(q) != 0).astype(float)])
    sw60 = rolling_mean(sw, w60) * w60
    since = np.zeros(n)
    c = 0.0
    for i in range(n):
        c = 0.0 if x[i] > 0.002 else c + step
        since[i] = c
    b6 = np.array([bm[(hours - j) % 24] for j in range(6)]).mean(0)
    ang = 2 * np.pi * hours / 24
    F = np.column_stack([
        10 * m15, 10 * m60, 10 * m360, 10 * bm[hours], 10 * b6,
        10 * (m60 - bm[hours]) / (bs[hours] + 0.01),
        zero60, np.log1p(since) / np.log(2000), sw60 / 30.0,
        10 * np.sqrt(np.maximum(sq60 - m60 ** 2, 0)),
        np.sin(ang), np.cos(ang), ((hours >= 1) & (hours < 5)).astype(float),
    ])
    minutes = (np.arange(n) + 1) * step - 1
    return minutes, F


def eval_rows(minutes, every=5):
    """Rows evaluated after the learning day, about every `every` minutes."""
    idx = np.where(minutes >= DAY)[0]
    stride = max(1, every // max(1, int(minutes[1] - minutes[0]) if len(minutes) > 1 else 1))
    return idx[::stride]


def labels_for(case, minutes):
    lab = np.zeros(len(minutes), dtype=int)
    if case["start"] is not None:
        inside = (minutes >= case["start"]) & (minutes < case["end"])
        lab[inside] = 1 + CATS.index(case["scen"])
    return lab


# ---------------------------------------------------------------- 1-2. Aqua Edge (team main) and v2
class SwitchRateDetector(TD.StatisticalZeroFlowDetector):
    """Aqua Edge + one new rule for irregular use: how often the flow jumps between levels
    (off, trickle, tap, shower, ...) in the last hour, against that hour's learned normal count."""
    name = "aqua_edge_v2"
    SW_FLOOR = 20                         # set in Runner from training seeds only

    def __init__(self, **kw):
        super().__init__(**kw)
        self.syms = deque(maxlen=61)
        self.learn_counts = [[] for _ in range(24)]
        self.sw_run = 0
        self.sw_lim = None

    def _count(self, flow):
        self.syms.append(TD.quantize_flow(flow))
        s = list(self.syms)
        return sum(a != b for a, b in zip(s, s[1:]))

    def _learn_extra(self, t_s, hour, flow_lps):
        super()._learn_extra(t_s, hour, flow_lps)
        self.learn_counts[hour].append(self._count(flow_lps))

    def _check(self, t_s, hour, flow_lps):
        out = super()._check(t_s, hour, flow_lps)
        if self.sw_lim is None:
            self.sw_lim = [max(np.mean(c) + 4 * np.std(c), self.SW_FLOOR) if c else self.SW_FLOOR
                           for c in self.learn_counts]
        n = self._count(flow_lps)
        self.sw_run = self.sw_run + 1 if n > self.sw_lim[hour] else 0
        if self.sw_run >= 15:
            ev = self._emit_once("IRREGULAR_BURST_PATTERN", t_s, cooldown_s=3600, switches=n)
            if ev:
                out.append(ev)
        return out


class Streaming:
    """Runs one of the team's minute-by-minute detectors over a case."""
    names_category = True

    def __init__(self, name, cls, paper, where, note):
        self.name, self.cls, self.paper, self.where, self.note = name, cls, paper, where, note

    def detect(self, case):
        det = self.cls()
        out = []
        for m, f in enumerate(case["flow"]):
            for ev, _ in det.step(m * 60.0, float(f)):
                out.append((m, LONG_CAT[ev]))
        return out


# ---------------------------------------------------------------- 3. Alghamdi et al. [2]
class FixedThreshold:
    """Alghamdi et al. [2]: the meter reports every 1800 s; any reading above one predetermined
    threshold is abnormal. One threshold for every flat (set on training days)."""
    name, paper, where, names_category = "alghamdi_fixed", "Alghamdi [2]", "server, 30-min readings", False
    note = "one fixed limit on the 30-min reading"

    def tune(self, val):
        ss = []
        for c in val:
            if c["scen"] == "normal":
                t, s = self.score(c)
                ss.append((t, s, (len(c["flow"]) - DAY) / DAY))
        self.thr = tune(ss, 1)

    def score(self, c):
        m, F = features(c["flow"], 30)
        r = m >= DAY
        return m[r], F[r, 0] / 10           # the 30-min reading itself

    def detect(self, c):
        t, s = self.score(c)
        return alarms(t, np.where(s > self.thr, "ANY", ""))


# ---------------------------------------------------------------- 4. Ali et al. [6]
class MassBalance:
    """Ali et al. [6]: water in vs water out; a difference above 10% means a leak. Applied per floor:
    the floor's intake from the down pipe against the sum of its flat meters (3 readings in a row)."""
    name, paper, where, names_category = "ali_mass_balance", "Ali [6]", "cloud (Firebase)", False
    note = "in vs out above 10%"

    def detect(self, c):
        fin, fout = c["floor_in"], c["floor_out"]
        bad = (fin > 0.01) & (np.abs(fin - fout) > 0.10 * fin)
        m = np.arange(len(fin))
        r = m >= DAY
        return alarms(m[r], np.where(bad[r], "ANY", ""), k=3)


# ---------------------------------------------------------------- classifiers (shared alarm logic)
class Classifier:
    """Alarm when the chance of "normal" drops below a level (tuned on validation days, like every
    other method), twice in a row; the alarm names the most likely problem."""
    k = 2

    def tune(self, val):
        ss = []
        for c in val:
            if c["scen"] == "normal":
                t, p = self.probs(c)
                ss.append((t, 1 - p[:, 0], (len(c["flow"]) - DAY) / DAY))
        self.thr = tune(ss, self.k)

    def probs(self, c):
        m, F = features(c["flow"], self.step)
        r = eval_rows(m)
        return m[r], self.proba(F[r])

    def detect(self, c):
        t, p = self.probs(c)
        lab = [CATS[int(np.argmax(q[1:]))] if 1 - q[0] > self.thr else "" for q in p]
        return alarms(t, lab, self.k)


# ---------------------------------------------------------------- 5. Sharma et al. [1] (MLP)
class MLP(Classifier):
    """Sharma et al. [1]: a small on-device neural network (they use 4-20-10-3 for water quality).
    Same shape here, two hidden layers of 20 and 10, trained to name the usage problem from
    1-minute features. Trained on separate seeds with injected problems."""
    name, paper, where, names_category = "sharma_mlp", "Sharma [1]", "on device", True
    note = "13-20-10-6 network, 1-min data"
    step = 1

    def fit(self, train, epochs=12, seed=0):
        X, Y = [], []
        for c in train:
            m, F = features(c["flow"], self.step)
            r = eval_rows(m)
            X.append(F[r]); Y.append(labels_for(c, m[r]))
        X, Y = np.vstack(X), np.concatenate(Y)
        self.mu, self.sd = X.mean(0), X.std(0) + 1e-6
        X = (X - self.mu) / self.sd
        rng = np.random.default_rng(seed)
        sizes = [X.shape[1], 20, 10, 1 + len(CATS)]
        self.W = [rng.normal(0, math.sqrt(2 / a), (a, b)) for a, b in zip(sizes, sizes[1:])]
        self.b = [np.zeros(b) for b in sizes[1:]]
        cw = np.bincount(Y, minlength=sizes[-1]).astype(float)
        cw = 1 / np.sqrt(cw / cw.sum())
        cw /= cw[Y].mean()
        mw = [np.zeros_like(w) for w in self.W] + [np.zeros_like(b) for b in self.b]
        vw = [np.zeros_like(p) for p in mw]
        lr, t = 3e-3, 0
        for _ in range(epochs):
            for bi in np.array_split(rng.permutation(len(X)), max(1, len(X) // 512)):
                acts = [X[bi]]
                for i, (w, b) in enumerate(zip(self.W, self.b)):
                    z = acts[-1] @ w + b
                    acts.append(np.maximum(z, 0) if i < 2 else z)
                p = np.exp(acts[-1] - acts[-1].max(1, keepdims=True)); p /= p.sum(1, keepdims=True)
                g = p.copy(); g[np.arange(len(bi)), Y[bi]] -= 1
                g *= cw[Y[bi]][:, None] / len(bi)
                grads_w, grads_b = [], []
                for i in (2, 1, 0):
                    grads_w.insert(0, acts[i].T @ g); grads_b.insert(0, g.sum(0))
                    if i:
                        g = (g @ self.W[i].T) * (acts[i] > 0)
                t += 1
                params = self.W + self.b
                for j, (pp, gg) in enumerate(zip(params, grads_w + grads_b)):
                    mw[j] = 0.9 * mw[j] + 0.1 * gg; vw[j] = 0.999 * vw[j] + 0.001 * gg * gg
                    pp -= lr * (mw[j] / (1 - 0.9 ** t)) / (np.sqrt(vw[j] / (1 - 0.999 ** t)) + 1e-8)

    def proba(self, F):
        a = (F - self.mu) / self.sd
        for i, (w, b) in enumerate(zip(self.W, self.b)):
            a = a @ w + b
            if i < 2:
                a = np.maximum(a, 0)
        p = np.exp(a - a.max(1, keepdims=True))
        return p / p.sum(1, keepdims=True)

    def size_bytes(self):
        return int(sum(w.size + b.size for w, b in zip(self.W, self.b)))   # int8 weights, 1 byte each



# ---------------------------------------------------------------- 6. Pagano et al. [5] (tree ensemble, 5-min)
class Forest(Classifier):
    """Pagano et al. [5] (SWI-FEED): meters report about every 5 minutes and machine learning models
    classify the readings. Here a random forest on the same features, computed from 5-minute data."""
    name, paper, where, names_category = "pagano_forest_5min", "Pagano [5]", "edge/server, 5-min readings", True
    note = "random forest, 60 trees, 5-min data"
    step = 5

    def fit(self, train):
        from sklearn.ensemble import RandomForestClassifier
        X, Y = [], []
        for c in train:
            m, F = features(c["flow"], self.step)
            r = eval_rows(m)
            X.append(F[r]); Y.append(labels_for(c, m[r]))
        self.rf = RandomForestClassifier(n_estimators=60, max_depth=14, min_samples_leaf=5,
                                         class_weight="balanced_subsample", random_state=0, n_jobs=4)
        self.rf.fit(np.vstack(X), np.concatenate(Y))
        self.rf.n_jobs = 1

    def size_bytes(self):
        return int(sum(e.tree_.node_count for e in self.rf.estimators_) * 12)

    def proba(self, F):
        return self.rf.predict_proba(F)


# ---------------------------------------------------------------- 7-11. common anomaly detectors
class ScoreMethod:
    """A score per evaluation; alarm when it passes a level tuned on clean training days."""
    names_category, k = False, 1

    def fit(self, train):
        self.fit_model([c for c in train if c["scen"] == "normal"])

    def tune(self, val):
        ss = []
        for c in val:
            if c["scen"] == "normal":
                t, s = self.score(c)
                ss.append((t, s, (len(c["flow"]) - DAY) / DAY))
        self.thr = tune(ss, self.k)

    def fit_model(self, normal):
        pass

    def detect(self, c):
        t, s = self.score(c)
        return alarms(t, np.where(s > self.thr, "ANY", ""), self.k)


def residual_z(arr, step=5):
    """5-min use minus that hour's learned normal, in units of that hour's spread (day 1)."""
    m, F = features(arr, step)
    n = len(arr) // step
    x = arr[:n * step].reshape(n, step).mean(1)
    hours = (np.arange(n) * step // 60) % 24
    d1 = DAY // step
    bm = np.array([x[:d1][hours[:d1] == h].mean() for h in range(24)])
    bs = np.array([x[:d1][hours[:d1] == h].std() for h in range(24)])
    return m, (x - bm[hours]) / (bs[hours] + 0.005)


class Cusum(ScoreMethod):
    """CUSUM change detection (Page 1954), two-sided, on 5-min residuals: the classic statistical test
    for a lasting shift in a meter series."""
    name, paper, where, note = "cusum", "CUSUM [Page]", "server, 5-min readings", "two-sided, k = 0.5"

    def run(self, c, h):
        """Standard CUSUM: both sums restart at zero after an alarm."""
        m, z = residual_z(c["flow"])
        sp = sn = 0.0
        out = []
        for t, v in zip(m, z):
            sp = max(0.0, sp + v - 0.5); sn = max(0.0, sn - v - 0.5)
            if t >= DAY and max(sp, sn) > h:
                out.append((int(t), "ANY"))
                sp = sn = 0.0
        return out

    def tune(self, val):
        normal = [c for c in val if c["scen"] == "normal"]
        days = sum((len(c["flow"]) - DAY) / DAY for c in normal)
        for h in np.arange(2, 400, 1.0):
            if sum(len(self.run(c, h)) for c in normal) / days <= TARGET_FP:
                self.thr = float(h)
                return

    def detect(self, c):
        return self.run(c, self.thr)


class Ewma(ScoreMethod):
    """EWMA control chart (Roberts 1959) on the same 5-min residuals, lambda = 0.1."""
    name, paper, where, note = "ewma", "EWMA chart [Roberts]", "server, 5-min readings", "lambda = 0.1"

    def score(self, c):
        m, z = residual_z(c["flow"])
        e, s = 0.0, np.zeros(len(z))
        for i, v in enumerate(z):
            e = 0.1 * v + 0.9 * e
            s[i] = abs(e)
        r = m >= DAY
        return m[r], s[r]


class NightFlow(ScoreMethod):
    """Minimum night flow, the standard utility check: average flow 02:00-04:00, judged at 04:00."""
    name, paper, where, note = "min_night_flow", "Minimum night flow", "server, daily", "02:00-04:00 average"

    def score(self, c):
        a = c["flow"]
        t = np.arange(DAY + 240, len(a), DAY)
        return t, np.array([a[i - 120:i].mean() for i in t])


class IForest(ScoreMethod):
    """Isolation forest (Liu et al. 2008), unsupervised, on the 5-min features; trained on clean days."""
    name, paper, where, note = "isolation_forest", "Isolation forest [Liu]", "cloud, 5-min readings", "100 trees"
    k = 3

    def fit_model(self, normal):
        from sklearn.ensemble import IsolationForest
        X = []
        for c in normal:
            m, F = features(c["flow"], 5)
            X.append(F[eval_rows(m)])
        self.m = IsolationForest(n_estimators=100, random_state=0).fit(np.vstack(X))

    def size_bytes(self):
        return int(sum(e.tree_.node_count for e in self.m.estimators_) * 12)

    def score(self, c):
        m, F = features(c["flow"], 5)
        r = eval_rows(m)
        return m[r], -self.m.score_samples(F[r])


class AutoEncoder(ScoreMethod):
    """Autoencoder on the last 2 hours of 5-min readings (the team's temporal model idea, applied to
    flow): trained to rebuild clean days; a large rebuild error is an anomaly."""
    name, paper, where, note = "autoencoder", "Autoencoder", "cloud, 5-min readings", "26-12-4-12-26 network"
    k = 3

    def windows(self, c):
        a = c["flow"]
        n = len(a) // 5
        x = a[:n * 5].reshape(n, 5).mean(1) / (a[:DAY].mean() + 1e-3)
        idx = np.arange(DAY // 5, n)
        W = np.stack([x[i - 23:i + 1] for i in idx])
        ang = 2 * np.pi * ((idx * 5 // 60) % 24) / 24
        return (idx + 1) * 5 - 1, np.column_stack([np.log1p(W), np.sin(ang), np.cos(ang)])

    def fit_model(self, normal):
        from sklearn.neural_network import MLPRegressor
        X = np.vstack([self.windows(c)[1] for c in normal])
        self.m = MLPRegressor(hidden_layer_sizes=(12, 4, 12), max_iter=60, random_state=0).fit(X, X)

    def size_bytes(self):
        return int(sum(w.size + b.size for w, b in zip(self.m.coefs_, self.m.intercepts_)))

    def score(self, c):
        t, X = self.windows(c)
        return t, ((self.m.predict(X) - X) ** 2).mean(1)


def all_methods():
    return [
        Streaming("aqua_edge", TD.StatisticalZeroFlowDetector, "Aqua Edge (ours)", "on device, 1-min",
                  "hour-of-day rules, team main"),
        Streaming("aqua_edge_v2", SwitchRateDetector, "Aqua Edge v2 (ours)", "on device, 1-min",
                  "+ switch-rate rule for irregular use"),
        Streaming("babazadeh_lz78", TD.LZCompressionDetector, "Babazadeh [3]", "on device, 1-min",
                  "LZ78 complexity of quantised flow"),
        FixedThreshold(), MassBalance(), MLP(), Forest(),
        Cusum(), Ewma(), NightFlow(), IForest(), AutoEncoder(),
    ]
