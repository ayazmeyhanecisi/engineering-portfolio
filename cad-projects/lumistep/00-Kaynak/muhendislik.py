"""Sensör görüş geometrisi (ışın izleme + rastgele ayak), elektrik, kablo, ısı ve I2C zaman hesapları -> 04-Dogrulama/hesap.json"""
import json, math
from pathlib import Path
import numpy as np
from olculer import *
from cad_model import trunk_z
ROOT = Path(__file__).resolve().parents[1]
rng = np.random.default_rng(3)
RANGE, MARJ = 900.0, 60.0


def isinlar(fov, tilt, n=9):
    """koni içinde n halka; yön +y (duvardan serbest uca)"""
    h = math.radians(fov / 2); d = [(0, 0)]
    for r in range(1, n + 1):
        for k in range(6 * r):
            d.append((h * r / n * math.cos(2 * math.pi * k / (6 * r)), h * r / n * math.sin(2 * math.pi * k / (6 * r))))
    a = np.array(d); t = math.radians(tilt)
    v = np.stack([np.tan(a[:, 0]), np.ones(len(a)), np.tan(a[:, 1])], 1)
    y, z = v[:, 1] * math.cos(t) - v[:, 2] * math.sin(t), v[:, 1] * math.sin(t) + v[:, 2] * math.cos(t)
    v = np.stack([v[:, 0], y, z], 1); return v / np.linalg.norm(v, axis=1)[:, None]


def vur(o, d, kutular):
    """her ışının en yakın kutuya mesafesi (inf = yok)"""
    best = np.full(len(d), np.inf)
    with np.errstate(divide="ignore", invalid="ignore"):
        for lo, hi in kutular:
            t1, t2 = (np.array(lo) - o) / d, (np.array(hi) - o) / d
            a = np.nanmax(np.minimum(t1, t2), 1); b = np.nanmin(np.maximum(t1, t2), 1)
            ok = (b >= a) & (b > 0); best = np.where(ok & (a > 0) & (a < best), a, best)
    return best


def olcum(o, d, sabit, hareketli):
    """ToF: konideki ışınların en az %5'i aynı yakın bölgeden dönüyorsa o mesafe okunur (basitleştirilmiş sinyal eşiği)"""
    t = np.sort(vur(o, d, sabit + hareketli)); k = max(1, int(.05 * len(d)))
    return t[k - 1]


def basamaklar():
    return [((x0(i), 0, top(i) - T), (x0(i) + depth(i), width(i), top(i))) for i in range(N)]


def ayak(i, burun_payi, y, inis):
    """ayakkabı 280x100x90 + bacak 110x110; çıkışta topuk, inişte burun basamaktan taşabilir"""
    a = x0(i) + burun_payi; z = top(i)
    ayk = ((a, y - 50, z), (a + 280, y + 50, z + 90))
    bx = a + (170 if inis else 20)       # bilek: topuk tarafı
    return [ayk, ((bx, y - 55, z + 90), (bx + 100, y + 55, z + 450))]


def geometri():
    S = basamaklar(); sonuc = {}
    for ad, fov, tilt in (("VL53L1X 15° (seçilen)", FOV, TILT), ("VL53L0X 25° (ucuz seçenek)", 25.0, TILT)):
        d = isinlar(fov, tilt); i = 4
        o = np.array([x0(i) + SX, POD[1] - 6.0, top(i) + SZ])
        bos = olcum(o, d, S, []); esik = min(bos - MARJ, RANGE); n = 3000
        kendi = komsu_u = komsu_a = 0
        for _ in range(n):
            inis = rng.random() < .5; pay = rng.uniform(-60, 20); y = rng.uniform(150, W - 80)
            kendi += olcum(o, d, S, ayak(i, pay, y, inis)) < esik
            komsu_u += olcum(o, d, S, ayak(i + 1, pay, y, inis)) < esik
            komsu_a += olcum(o, d, S, ayak(i - 1, pay, y, inis)) < esik
        sonuc[ad] = dict(bos_olcum=None if not np.isfinite(bos) else round(float(bos)), esik=round(float(esik)), algilama=100 * kendi / n,
                         ust_komsu=100 * komsu_u / n, alt_komsu=100 * komsu_a / n, n=n)
    return sonuc


def main():
    g = geometri()
    # --- elektrik
    wm, V = 10.0, 24.0; p1 = wm * LED_L / 1000; i1 = p1 / V
    xb = BOX_X + BOX[0] / 2
    boy = []
    for i in range(N):
        xr = x0(i) + D
        yol = (xr - x0(i) - SX) / 1000 + abs(xr - xb) / math.cos(math.atan2(R, G)) / 1000 + (trunk_z(xb) - BOX_Z - BOX[1]) / 1000 + .35
        boy.append(dict(sensor=yol + T / 1000 + .1, led=yol + (SX - LED_X) / 1000 + .05))
    rho = .0175 * 1.1
    dv = [2 * b["led"] * rho / .50 * i1 for b in boy]
    dv33 = [2 * b["sensor"] * rho / .22 * .040 for b in boy]
    kap = max(b["sensor"] for b in boy) * 100                     # ~100 pF/m yassı kablo
    tr_max = 1000.0; rp = 2200.0                                    # ns, ohm
    kap_lim = tr_max / (.8473 * rp) * 1000
    psu = 108.0; p_all = p1 * N
    alan_kablo = max(sum(1 for b in range(N) if x0(b) + D < xb), sum(1 for b in range(N) if x0(b) + D >= xb)) * (4.8 * 1.4 + 5.0 * 2.5)
    A = 2 * (BOX[0] * BOX[2] + BOX[1] * BOX[2]) / 1e6 + BOX[0] * BOX[1] / 1e6
    isi_max = p_all / .88 - p_all + 2.0; isi_tipik = 3 * p1 * .12 / .88 + 2.0
    bit = 9 / 100000                                              # s / byte @100 kHz
    t_poll = (2 * 2 + 5) * bit; t_read = (2 * 2 + 5 + 3 + 1 + 17 + 4) * bit
    tur = N * (t_poll + .5 * t_read)
    # --- gecikme: ayak rastgele anda basar; 50 ms ölçüm, 2 ölçüm onayı, sorgu turu
    gec = rng.uniform(0, 50, 20000) + 33 + 50 + rng.uniform(0, tur * 1000, 20000) + rng.uniform(0, 10, 20000)
    J = dict(geometri=g, elektrik=dict(serit_W_m=wm, basamak_W=p1, basamak_mA=1000 * i1, toplam_W=p_all, psu_W=psu, psu_yuk=100 * p_all / psu, max_W_m=.9 * psu / (N * LED_L / 1000),
             dv_max=max(dv), dv_max_yuzde=100 * max(dv) / V, dv33_max=max(dv33), bekleme_W=round((.1 * 5 + .4 * 3.3) / .85, 1)),
             kablo=dict(sensor_toplam=sum(b["sensor"] for b in boy), led_toplam=sum(b["led"] for b in boy), sensor_max=max(b["sensor"] for b in boy), led_max=max(b["led"] for b in boy),
                        kanal=(N * (D - 10) + (N - 1) * math.hypot(R, G) + trunk_z(xb) - BOX_Z - BOX[1]) / 1000, doluluk=100 * alan_kablo / ((KAN[0] - 2.4) * (KAN[1] - 2.4))),
             i2c=dict(kapasite_pF=kap, sinir_pF=kap_lim, tur_ms=1000 * tur),
             gecikme=dict(ort=float(gec.mean()), p95=float(np.percentile(gec, 95)), maks=float(gec.max())),
             isi=dict(alan=A, max_W=isi_max, dT_max=isi_max / (6 * A), dT_tipik=isi_tipik / (6 * A)), boy=boy)
    (ROOT / "04-Dogrulama" / "hesap.json").write_text(json.dumps(J, ensure_ascii=False, indent=1), encoding="utf8")
    print(json.dumps({k: v for k, v in J.items() if k != "boy"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
