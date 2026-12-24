"""Mil tasarım hesabı: statik yükler, eğilme momenti diyagramı, DE-Goodman yorulma, Marin faktörleri, rulman L10.

Yöntem Shigley, Mechanical Engineering Design (10. baskı) bölüm 6–7 ve 11'deki standart denklemlerle uyumludur.
Tüm formüller açık yazılmıştır; test dosyası her birini bağımsız el hesabıyla karşılaştırır.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import math

import numpy as np


@dataclass
class Material:
    name: str
    Sut: float      # MPa
    Sy: float       # MPa
    surface: str = "machined"   # ground | machined | hot-rolled | as-forged


@dataclass
class Load:
    x: float          # mm (sol yataktan)
    Fy: float = 0.0   # N
    Fz: float = 0.0   # N
    name: str = ""


@dataclass
class Section:
    x: float          # mm – kontrol edilecek kesit
    d: float          # mm – küçük çap
    Kt: float = 1.0   # eğilme gerilme yığılması
    Kts: float = 1.0  # burulma gerilme yığılması
    r_notch: float = 1.0   # mm, çentik yarıçapı (Neuber)
    name: str = ""


@dataclass
class ShaftInput:
    name: str
    L: float                  # mm, yataklar arası (yatak A x=0, yatak B x=L)
    loads: list[Load]
    torque: float             # N·mm (sabit, ortalama)
    sections: list[Section]
    material: Material
    rpm: float = 1000.0
    reliability: float = 0.99
    temp_C: float = 20.0
    bearing_C10_kN: float = 0.0     # katalog dinamik yük sayısı (ör. tablo değeri) – kullanıcı girdisi
    bearing_life_req_h: float = 20000.0
    n_target: float = 2.0
    meta: dict = field(default_factory=dict)


# ---------------------------------------------------------------- Marin faktörleri
SURFACE = {"ground": (1.58, -0.085), "machined": (4.51, -0.265), "cold-drawn": (4.51, -0.265),
           "hot-rolled": (57.7, -0.718), "as-forged": (272.0, -0.995)}
RELIAB_Z = {0.50: 0.0, 0.90: 1.288, 0.95: 1.645, 0.99: 2.326, 0.999: 3.091, 0.9999: 3.719}


def ka(Sut, surface):
    a, b = SURFACE[surface]
    return a * Sut ** b


def kb(d):
    if d <= 51:
        return 1.24 * d ** -0.107 if d >= 2.79 else 1.0
    if d <= 254:
        return 1.51 * d ** -0.157
    raise ValueError("d > 254 mm")


def kd(T):
    TF = T * 9 / 5 + 32
    return (0.975 + 0.432e-3 * TF - 0.115e-5 * TF**2 + 0.104e-8 * TF**3 - 0.595e-12 * TF**4)


def ke(R):
    return 1 - 0.08 * RELIAB_Z[R]


def Se_prime(Sut):
    return 0.5 * Sut if Sut <= 1400 else 700.0


def neuber_q(Sut, r, torsion=False):
    """Kuhn–Hardrath / Neuber: sqrt(a) polinomları (Shigley Eş. 6-35a,b), Sut MPa→kpsi, r mm→in."""
    S = Sut / 6.894757 + (20 if torsion else 0)
    sa = 0.246 - 3.08e-3 * S + 1.51e-5 * S**2 - 2.67e-8 * S**3   # sqrt(in)
    r_in = r / 25.4
    return 1 / (1 + sa / math.sqrt(r_in))


# ---------------------------------------------------------------- statik
def reactions(inp: ShaftInput):
    """Basit mesnetli mil, iki düzlem. Dönüş: RA, RB (y,z bileşenleri)."""
    out = {}
    for ax in ("Fy", "Fz"):
        F = [getattr(l, ax) for l in inp.loads]
        X = [l.x for l in inp.loads]
        RB = -sum(f * x for f, x in zip(F, X)) / inp.L
        RA = -sum(F) - RB
        out[ax] = (RA, RB)
    return out


def moment(inp: ShaftInput, x):
    """x noktasında Mx_y, Mx_z ve bileşke moment [N·mm] (soldan kesim)."""
    x = np.atleast_1d(np.asarray(x, float))
    R = reactions(inp)
    My = R["Fy"][0] * x
    Mz = R["Fz"][0] * x
    for l in inp.loads:
        My = My + l.Fy * np.clip(x - l.x, 0, None)
        Mz = Mz + l.Fz * np.clip(x - l.x, 0, None)
    return My, Mz, np.hypot(My, Mz)


# ---------------------------------------------------------------- yorulma
def section_check(inp: ShaftInput, s: Section):
    m = inp.material
    _, _, M = moment(inp, s.x)
    Ma = float(M[0])          # dönen milde eğilme tamamen değişken
    Tm = inp.torque           # sabit burulma
    q = neuber_q(m.Sut, s.r_notch); qs = neuber_q(m.Sut, s.r_notch, torsion=True)
    Kf = 1 + q * (s.Kt - 1); Kfs = 1 + qs * (s.Kts - 1)
    f = {"ka": ka(m.Sut, m.surface), "kb": kb(s.d), "kc": 1.0, "kd": kd(inp.temp_C), "ke": ke(inp.reliability)}
    Se = f["ka"] * f["kb"] * f["kc"] * f["kd"] * f["ke"] * Se_prime(m.Sut)
    d = s.d
    sig_a = 32 * Kf * Ma / (math.pi * d**3)          # MPa (N·mm / mm³)
    tau_m = 16 * Kfs * Tm / (math.pi * d**3)
    sig_a_vm = sig_a
    sig_m_vm = math.sqrt(3) * tau_m
    n_goodman = 1 / (sig_a_vm / Se + sig_m_vm / m.Sut)
    sig_max = math.sqrt(sig_a**2 + 3 * tau_m**2)     # Kf'li konservatif tepe
    n_yield = m.Sy / sig_max
    # DE-Goodman ile gerekli en küçük çap (n_target için)
    A = 2 * Kf * Ma; B = math.sqrt(3) * Kfs * Tm
    d_req = (16 * inp.n_target / math.pi * (A / Se + B / m.Sut)) ** (1 / 3)
    return {"name": s.name, "x": s.x, "d": d, "M": Ma, "T": Tm, "q": q, "qs": qs, "Kf": Kf, "Kfs": Kfs, **f,
            "Se_prime": Se_prime(m.Sut), "Se": Se, "sig_a": sig_a, "tau_m": tau_m,
            "n_goodman": n_goodman, "n_yield": n_yield, "d_req_DE_Goodman": d_req,
            "ok": n_goodman >= inp.n_target and n_yield >= inp.n_target}


def bearing_life(inp: ShaftInput):
    if inp.bearing_C10_kN <= 0:
        return None
    R = reactions(inp)
    FA = math.hypot(R["Fy"][0], R["Fz"][0]); FB = math.hypot(R["Fy"][1], R["Fz"][1])
    out = {}
    for name, F in (("A", FA), ("B", FB)):
        L10_rev = (inp.bearing_C10_kN * 1e3 / F) ** 3 * 1e6
        L10_h = L10_rev / (60 * inp.rpm)
        out[name] = {"F_N": F, "L10_rev": L10_rev, "L10_h": L10_h, "ok": L10_h >= inp.bearing_life_req_h}
    return out


def analyse(inp: ShaftInput):
    xs = np.linspace(0, inp.L, 401)
    My, Mz, M = moment(inp, xs)
    secs = [section_check(inp, s) for s in inp.sections]
    crit = min(secs, key=lambda r: r["n_goodman"])
    return {"name": inp.name, "reactions": reactions(inp), "x": xs, "My": My, "Mz": Mz, "M": M,
            "sections": secs, "critical": crit["name"], "n_min": crit["n_goodman"],
            "bearings": bearing_life(inp), "ok": all(s["ok"] for s in secs) and
            (bearing_life(inp) is None or all(b["ok"] for b in bearing_life(inp).values()))}


def from_dict(d):
    return ShaftInput(name=d["name"], L=d["L"], loads=[Load(**l) for l in d["loads"]], torque=d["torque"],
                      sections=[Section(**s) for s in d["sections"]], material=Material(**d["material"]),
                      **{k: d[k] for k in ("rpm", "reliability", "temp_C", "bearing_C10_kN", "bearing_life_req_h", "n_target") if k in d},
                      meta=d.get("meta", {}))
