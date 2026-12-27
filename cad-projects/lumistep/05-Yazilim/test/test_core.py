"""Beyin yazılımının karar çekirdeği testleri: gerçek C dosyası derlenir (lcc64/gcc/clang/cl), senaryolar oynatılır."""
import os, random, shutil, subprocess, tempfile
from pathlib import Path
import pytest
H = Path(__file__).resolve().parent
LCC = Path(r"C:\Program Files\MATLAB\R2023a\sys\lcc64\lcc64")
D = dict(n=10, mode=0, range=900, margin=60, hit=2, miss=3, hold=1200, fin=150, fout=900, level=1000, night=0, stuck=300000, fault=10, led=333, limit=3600)


def _build():
    t = Path(tempfile.mkdtemp(prefix="lumistep_")); exe = t / "core.exe"
    src = [H / "driver.c", H.parent / "Lumistep" / "lumistep_core.c"]
    gcc = shutil.which("gcc") or shutil.which("clang")
    if gcc:
        subprocess.run([gcc, "-Wall", "-O1", "-o", exe, *src], check=True)
    else:
        objs = []
        for s in src:
            o = t / (s.stem + ".obj")
            r = subprocess.run([LCC / "bin/lcc64.exe", f"-I{LCC/'include64'}", f"-Fo{o}", s], capture_output=True, text=True, cwd=t)
            assert o.exists(), r.stdout + r.stderr
            objs.append(o)
        r = subprocess.run([LCC / "bin/lcclnk64.exe", "-s", f"-L{LCC/'lib64'}", "-o", exe, *objs], capture_output=True, text=True, cwd=t)
        assert exe.exists(), r.stdout + r.stderr
    return exe


@pytest.fixture(scope="session")
def exe():
    return _build()


def cfg(**k):
    d = {**D, **k}
    return "C " + " ".join(str(v) for v in d.values())


def oyna(cmd, metin):
    r = subprocess.run(cmd, input=metin, capture_output=True, text=True, timeout=60); assert r.returncode == 0, r.stderr
    out = []
    for l in r.stdout.splitlines():
        a = [int(x) for x in l.split()]
        out.append((a[0], [dict(pwm=v % 10000, occ=v // 10000 % 10, fault=v // 100000) for v in a[1:]]))
    return out


def senaryo(f, sure, **k):
    """f(i,t)->mm ; sensör 50 ms, tick 10 ms"""
    L = [cfg(**k)]
    for t in range(0, sure, 10):
        if t % 50 == 0:
            L += [f"S {i} {f(i, t)} {t}" for i in range(k.get('n', 10))]
        L.append(f"T {t}")
    return "\n".join(L) + "\n"


def test_yalniz_basilan_yanar(exe):
    r = oyna([exe], senaryo(lambda i, t: 350 if i == 3 and 500 <= t < 1500 else 2000, 5000))
    at = lambda t: r[t // 10][1]
    assert all(s["pwm"] == 0 for s in at(490))
    assert at(1000)[3]["pwm"] == 4095 and all(s["pwm"] == 0 for i, s in enumerate(at(1000)) if i != 3)
    assert at(2500)[3]["pwm"] == 4095, "bekleme süresinde yanık kalmalı"
    assert at(4000)[3]["pwm"] == 0


def test_tepki_suresi(exe):
    r = oyna([exe], senaryo(lambda i, t: 350 if t >= 500 else 2000, 1500))
    ilk = next(k * 10 for k, x in enumerate(r) if x[1][0]["pwm"] > 0); tam = next(k * 10 for k, x in enumerate(r) if x[1][0]["pwm"] >= 4095 * .9)
    assert ilk - 500 <= 100 and tam - 500 <= 250


def test_tek_hatali_olcum_yakmaz(exe):
    r = oyna([exe], senaryo(lambda i, t: 300 if i == 2 and t in (500, 700, 900) else 2000, 2000))
    assert max(s["pwm"] for x in r for s in x[1]) == 0


def test_uzak_hedef_ve_marj(exe):
    r = oyna([exe], senaryo(lambda i, t: 905 if i == 0 else 2000, 1000)); assert max(x[1][0]["pwm"] for x in r) == 0


def test_kalibrasyon_sabit_cisim(exe):
    L = senaryo(lambda i, t: 600 if t < 1000 else (300 if t < 2000 else 600), 2500).splitlines(); L.insert(1, "K 0 600")
    r = oyna([exe], "\n".join(L)); assert r[90][1][0]["pwm"] == 0 and r[150][1][0]["pwm"] == 4095


def test_birakilan_esya_soner_sonra_tekrar_calisir(exe):
    f = lambda i, t: 2000 if i else (400 if t < 9000 else (2000 if t < 11000 else (500 if t < 12000 else 2000)))
    r = oyna([exe], senaryo(f, 12000, stuck=5000))
    assert r[850][1][0]["pwm"] == 0 and r[1150][1][0]["pwm"] == 4095


def test_arizali_sensor_komsuyla_yanar(exe):
    r = oyna([exe], senaryo(lambda i, t: -1 if i == 4 else (300 if i == 5 and t > 1500 else 2000), 2500))
    assert r[100][1][4]["fault"] == 1 and r[100][1][4]["pwm"] == 0 and r[240][1][4]["pwm"] == 4095


def test_modlar(exe):
    f = lambda i, t: 300 if i == 5 else 2000
    r1 = oyna([exe], senaryo(f, 1000, mode=1))[-1][1]; r2 = oyna([exe], senaryo(f, 1000, mode=2))[-1][1]
    assert [i for i, s in enumerate(r1) if s["pwm"]] == [4, 5, 6] and all(s["pwm"] for s in r2)


def test_akim_siniri(exe):
    r = oyna([exe], senaryo(lambda i, t: 300, 1500, led=600)); assert max(x[0] for x in r) <= 3600
    r = oyna([exe], senaryo(lambda i, t: 300, 1500)); assert r[-1][0] == 3330


def test_c_ile_simulasyon_js_birebir(exe):
    rnd = random.Random(7); L = []
    for _ in range(25):
        n = rnd.randint(1, 16)
        L.append(cfg(n=n, mode=rnd.randint(0, 2), margin=rnd.randint(20, 120), hit=rnd.randint(1, 4), miss=rnd.randint(1, 5), hold=rnd.randint(0, 2000),
                     fin=rnd.randint(0, 400), fout=rnd.randint(0, 1500), level=rnd.randint(100, 1000), night=rnd.randint(0, 80), stuck=rnd.randint(500, 9000),
                     fault=rnd.randint(1, 12), led=rnd.randint(100, 700), limit=rnd.randint(500, 4000)))
        L += [f"K {i} {rnd.choice([-1, 700, 1200, 2000])}" for i in range(n)]; t = 0; durum = [2000] * n
        for _ in range(1200):
            t += rnd.choice([5, 10, 10, 20, 130]); i = rnd.randrange(n)
            if rnd.random() < .08: durum[i] = rnd.choice([-1, 200, 450, 850, 1100, 2000])
            for i in range(n): L.append(f"S {i} {durum[i] if durum[i] < 0 else max(0, durum[i] + rnd.randint(-8, 8))} {t}")
            L.append(f"T {t}")
    m = "\n".join(L) + "\n"; a = oyna([exe], m); b = oyna(["node", str(H / "driver.js")], m)
    assert len(a) == 30000 and a == b
