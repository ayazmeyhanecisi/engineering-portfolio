"""Montaj hattı dengeleme (SALBP-1) + kesikli olay benzetimi (DES).

Dengeleme: RPW (sıralı konumsal ağırlık), LCR (en büyük aday kuralı), tam çözüm (MILP, HiGHS).
DES: seri hat, istasyonlar arası sonlu ara stok (blokaj: tamamlanan parça sonraki stok doluysa istasyonda bekler),
stokastik işlem süreleri (lognormal), istasyon arızaları (üstel MTBF / MTTR, işlem süresi içinde), sonsuz hammadde, sonsuz çıkış.
"""
from __future__ import annotations
from dataclasses import dataclass
import heapq
import math
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds


# ------------------------------------------------------------------ veri: elektrikli süpürge motor gövdesi montajı (temsilî, 20 iş elemanı)
TASKS = {
    # id: (süre s, öncüller, açıklama)
    1: (12, [], "Gövdeyi fikstüre yerleştir"),
    2: (18, [1], "Motor yatak burcunu pres"),
    3: (25, [2], "Rotoru yerleştir"),
    4: (15, [1], "Stator sargısını hazırla"),
    5: (30, [3, 4], "Statoru tak ve vidala"),
    6: (10, [5], "Fırça tutucuları tak"),
    7: (22, [5], "Fan çarkını mile pres"),
    8: (14, [6], "Kablo demetini bağla"),
    9: (20, [7], "Fan kapağını tak"),
    10: (16, [8], "Termik koruyucuyu lehimle"),
    11: (9, [8], "Kablo kanalına yerleştir"),
    12: (24, [9, 10], "Arka kapağı vidala (4×)"),
    13: (11, [11], "Etiket ve seri no."),
    14: (28, [12], "Elektrik güvenlik testi"),
    15: (13, [12, 13], "Titreşim takozlarını tak"),
    16: (19, [14], "Fonksiyon testi (yüksüz)"),
    17: (17, [15], "Hortum bağlantısını tak"),
    18: (21, [16, 17], "Dış gövde kapatma"),
    19: (8, [18], "Son görsel kontrol"),
    20: (15, [19], "Paketleme"),
}


def times(tasks=TASKS):
    return {k: v[0] for k, v in tasks.items()}


def preds(tasks=TASKS):
    return {k: list(v[1]) for k, v in tasks.items()}


def successors_all(tasks=TASKS):
    """Her görev için tüm (dolaylı) ardıllar kümesi."""
    P = preds(tasks)
    S = {k: set() for k in tasks}
    for k, ps in P.items():
        for p in ps:
            S[p].add(k)
    out = {}

    def dfs(k):
        if k in out:
            return out[k]
        acc = set()
        for s in S[k]:
            acc |= {s} | dfs(s)
        out[k] = acc
        return acc
    for k in tasks:
        dfs(k)
    return out


def lower_bound(c, tasks=TASKS):
    return math.ceil(sum(times(tasks).values()) / c)


def _greedy(c, order, tasks=TASKS):
    """Öncelik sırasına göre: istasyonu, sığan ve öncülleri atanmış en yüksek öncelikli görevle doldur."""
    t, P = times(tasks), preds(tasks)
    if max(t.values()) > c:
        raise ValueError("çevrim süresi en uzun görevden kısa")
    assigned, stations = set(), []
    while len(assigned) < len(t):
        load, st = 0.0, []
        while True:
            cand = [k for k in order if k not in assigned and all(p in assigned for p in P[k]) and load + t[k] <= c + 1e-9]
            if not cand:
                break
            k = cand[0]; st.append(k); assigned.add(k); load += t[k]
        stations.append(st)
    return stations


def rpw(c, tasks=TASKS):
    t = times(tasks); A = successors_all(tasks)
    pw = {k: t[k] + sum(t[s] for s in A[k]) for k in t}
    return _greedy(c, sorted(t, key=lambda k: -pw[k]), tasks), pw


def lcr(c, tasks=TASKS):
    t = times(tasks)
    return _greedy(c, sorted(t, key=lambda k: -t[k]), tasks)


def exact(c, tasks=TASKS, K=None, time_limit=60):
    """SALBP-1 MILP: x[i,k] ∈ {0,1}, y[k] istasyon açık; min Σ y_k. Öncelik: Σ k·x[i,k] ≤ Σ k·x[j,k] (i → j)."""
    t = times(tasks); P = preds(tasks); ids = list(t)
    K = K or len(rpw(c, tasks)[0])
    n = len(ids); nx = n * K; nv = nx + K
    X = lambda i, k: ids.index(i) * K + k
    cost = np.zeros(nv); cost[nx:] = 1 + np.arange(K) * 1e-3                   # simetri kırma: önce düşük numaralı istasyon
    rows, lo, hi = [], [], []
    for i in ids:                                                              # her görev bir kez
        r = np.zeros(nv); r[[X(i, k) for k in range(K)]] = 1; rows.append(r); lo.append(1); hi.append(1)
    for k in range(K):                                                         # kapasite
        r = np.zeros(nv)
        for i in ids:
            r[X(i, k)] = t[i]
        r[nx + k] = -c; rows.append(r); lo.append(-np.inf); hi.append(0)
    for j in ids:                                                              # öncelik
        for i in P[j]:
            r = np.zeros(nv)
            for k in range(K):
                r[X(i, k)] += k; r[X(j, k)] -= k
            rows.append(r); lo.append(-np.inf); hi.append(0)
    for k in range(K - 1):                                                     # y_k ≥ y_{k+1}
        r = np.zeros(nv); r[nx + k] = -1; r[nx + k + 1] = 1; rows.append(r); lo.append(-np.inf); hi.append(0)
    res = milp(cost, constraints=LinearConstraint(np.array(rows), lo, hi), integrality=np.ones(nv), bounds=Bounds(0, 1),
               options={"time_limit": time_limit})
    if res.x is None:
        raise RuntimeError(res.message)
    x = res.x
    stations = [[i for i in ids if x[X(i, k)] > 0.5] for k in range(K)]
    return [s for s in stations if s], res


def metrics(stations, c, tasks=TASKS):
    t = times(tasks)
    loads = [sum(t[i] for i in s) for s in stations]
    m = len(stations); T = sum(loads)
    return {"stations": m, "loads": loads, "efficiency": T / (m * c), "balance_delay": 1 - T / (m * c),
            "smoothness": math.sqrt(sum((max(loads) - L) ** 2 for L in loads)), "max_load": max(loads)}


def check_precedence(stations, tasks=TASKS):
    pos = {i: k for k, s in enumerate(stations) for i in s}
    return all(pos[p] <= pos[j] for j, ps in preds(tasks).items() for p in ps)


# ------------------------------------------------------------------ DES
@dataclass
class Station:
    mean: float
    cv: float = 0.2
    mtbf: float = math.inf        # s (işlem süresince geçen zamana göre)
    mttr: float = 0.0


def _lognormal(rng, mean, cv):
    if cv <= 0:
        return mean
    s2 = math.log(1 + cv**2)
    return rng.lognormal(math.log(mean) - s2 / 2, math.sqrt(s2))


PROC, FAIL, STARVED, BLOCKED = 0, 1, 2, 3


class _Line:
    """Durumlar: istasyon boş (aç), işliyor (+ arıza), ya da işi bitmiş parçayla bloke. Ara stok FIFO, kapasite B_k.
    Sıfır ara stokta parça, boşalan sonraki istasyona doğrudan aktarılır."""

    def __init__(self, stations, buffers, T_end, warmup, seed):
        self.st, self.B, self.T, self.W = stations, list(buffers), T_end, warmup
        self.n = len(stations); self.rng = np.random.default_rng(seed)
        self.part = [None] * self.n                     # istasyondaki parçanın hatta giriş zamanı (None: boş)
        self.state = [STARVED] * self.n; self.since = [0.0] * self.n
        self.buf = [[] for _ in range(self.n - 1)]
        self.acc = np.zeros((self.n, 4))
        self.ev = []; self.seq = 0
        self.to_fail = [self.rng.exponential(s.mtbf) if math.isfinite(s.mtbf) else math.inf for s in stations]
        self.wip = 0; self.wip_area = 0.0; self.t_wip = 0.0
        self.done = 0; self.flow = 0.0

    # --- muhasebe
    def _add(self, k, cat, a, b):
        a, b = max(a, self.W), min(b, self.T)
        if b > a:
            self.acc[k, cat] += b - a

    def _wip(self, d, now):
        a, b = max(self.t_wip, self.W), min(now, self.T)
        if b > a:
            self.wip_area += self.wip * (b - a)
        self.wip += d; self.t_wip = now

    def _wait(self, k, s, now):                         # aç/bloke durumuna geç
        self.state[k] = s; self.since[k] = now

    def _end_wait(self, k, now):
        if self.state[k] in (STARVED, BLOCKED):
            self._add(k, self.state[k], self.since[k], now)

    # --- olaylar
    def start(self, k, now, entry):
        self._end_wait(k, now)
        self.part[k] = entry
        s = self.st[k]
        p = _lognormal(self.rng, s.mean, s.cv); r = 0.0
        self.to_fail[k] -= p
        while self.to_fail[k] <= 0:                    # işleme süresi içinde gelen arızalar
            r += self.rng.exponential(s.mttr) if s.mttr > 0 else 0.0
            self.to_fail[k] += self.rng.exponential(s.mtbf)
        self._add(k, PROC, now, now + p); self._add(k, FAIL, now + p, now + p + r)
        self.state[k] = PROC
        self.seq += 1; heapq.heappush(self.ev, (now + p + r, self.seq, k))

    def pull(self, k, now):
        """Boş istasyon k yukarıdan parça almaya çalışır."""
        if self.part[k] is not None:
            return
        if k == 0:
            self._wip(+1, now); self.start(0, now, now); return
        if self.buf[k - 1]:
            entry = self.buf[k - 1].pop(0)
            self.start(k, now, entry)
            self.release(k - 1, now)                    # ara stokta yer açıldı
        elif self.state[k - 1] == BLOCKED:              # sıfır ara stok / doğrudan aktarım
            entry = self.part[k - 1]
            self._end_wait(k - 1, now); self.part[k - 1] = None; self._wait(k - 1, STARVED, now)
            self.start(k, now, entry)
            self.pull(k - 1, now)
        elif self.state[k] != STARVED:
            self._wait(k, STARVED, now)

    def release(self, k, now):
        """Ara stok k'da yer açıldı: bloke istasyon k parçasını bırakır ve yeniden başlar."""
        if self.state[k] == BLOCKED and len(self.buf[k]) < self.B[k]:
            self._end_wait(k, now)
            self.buf[k].append(self.part[k]); self.part[k] = None; self._wait(k, STARVED, now)
            self.pull(k, now)

    def finish(self, k, now):
        entry = self.part[k]
        if k == self.n - 1:
            self.part[k] = None; self._wip(-1, now)
            if now > self.W:
                self.done += 1; self.flow += now - entry
            self._wait(k, STARVED, now); self.pull(k, now); return
        nxt = k + 1
        if self.part[nxt] is None and not self.buf[k]:            # sonraki istasyon boş: doğrudan aktar
            self.part[k] = None; self._wait(k, STARVED, now)
            self.start(nxt, now, entry); self.pull(k, now)
        elif len(self.buf[k]) < self.B[k]:
            self.buf[k].append(entry); self.part[k] = None; self._wait(k, STARVED, now)
            self.pull(nxt, now); self.pull(k, now)
        else:
            self._wait(k, BLOCKED, now)

    def run(self):
        for k in range(self.n):
            self.pull(k, 0.0)
        while self.ev:
            now, _, k = heapq.heappop(self.ev)
            if now > self.T:
                break
            self.finish(k, now)
        for k in range(self.n):
            self._end_wait(k, self.T)
        self._wip(0, self.T)
        Tm = self.T - self.W
        th = self.done / Tm
        W = self.flow / max(self.done, 1)
        return {"throughput_h": th * 3600, "done": self.done, "state_frac": (self.acc / Tm).tolist(), "wip": self.wip_area / Tm,
                "flow_time": W, "little_wip": th * W}


def simulate_line(stations: list[Station], buffers: list[int], T_end=8 * 3600, warmup=3600, seed=0):
    """Seri hat DES. buffers[k]: k. ve (k+1). istasyon arası ara stok kapasitesi (uzunluk n−1).
    Dönüş: üretim hızı [adet/saat], istasyon durum oranları [işleme, arıza, aç, bloke], ortalama WIP, ortalama akış süresi, Little WIP."""
    return _Line(stations, buffers, T_end, warmup, seed).run()


