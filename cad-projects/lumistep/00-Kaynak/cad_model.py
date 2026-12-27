"""LUMISTEP CAD: her parça montaj konumunda ayrı STEP + renkli tam montaj STEP + baskı STL + çakışma testi + simülasyon mesh'i."""
from __future__ import annotations
import base64, json, math, re, sys
from pathlib import Path
import cadquery as cq
import numpy as np
from olculer import *

ROOT = Path(__file__).resolve().parents[1]
KAYIN, ANTR, TUR, GRI, ALU, OPAL, LEDC, PCBG, PCBB, SIYAH, DUVAR, ZEMIN, CEL = (
    (.80, .60, .43), (.15, .16, .18), (.91, .42, .09), (.62, .64, .66), (.78, .79, .81), (.96, .96, .93), (1, .85, .55),
    (.05, .35, .20), (.08, .16, .42), (.05, .05, .055), (.86, .84, .80), (.80, .82, .80), (.70, .71, .73))


def box(x, y, z, dx, dy, dz):  # köşeden
    return cq.Workplane("XY").box(dx, dy, dz, centered=False).translate((x, y, z))


# ------------------------------------------------------------------ parça üreticileri (yerel koordinat)
def tread(i):
    d, w = depth(i), width(i)
    b = cq.Workplane("XY").box(d, w, T, centered=False).edges("|Z or >Z").chamfer(1.5)
    b = b.cut(cq.Workplane("XY").center(SX, 13).circle(4.5).extrude(T))
    for sx in (SX - 24.5, SX + 24.5):   # sensör kutusu vidaları, kılavuz delik
        b = b.cut(cq.Workplane("XY").workplane(offset=T - 14).center(sx, 12).circle(1.25).extrude(14))
    cx = LED_X + PROF[0] / 2
    for yy in CLIP_Y:                   # klips vidaları: kılavuz + havşa
        b = b.cut(cq.Workplane("XY").center(cx, yy).circle(1.25).extrude(16))
        b = b.cut(cq.Workplane("XY").center(cx, yy).circle(3.8).workplane(offset=2.6).circle(1.6).loft())
    return b


CLIP_Y = (LED_Y0 + 120, LED_Y0 + LED_L - 120)


def post():
    p = cq.Workplane("XY").rect(POST, POST).rect(POST - 6, POST - 6).extrude(POST_H).edges("|Z").fillet(1)
    k = 0
    z = 170.0
    while z < POST_H - 60:              # fotoğraftaki baklava + daire dizisi
        w = cq.Workplane("YZ").workplane(offset=-POST).center(0, z)
        p = p.cut((w.polyline([(0, 30), (12, 0), (0, -30), (-12, 0)]).close() if k % 2 == 0 else w.circle(11)).extrude(POST))
        z += 72; k += 1
    return p


def profil():
    a, h = PROF; w = (a - PROF_IN) / 2
    s = cq.Workplane("XY").box(a, LED_L, h, centered=(True, False, False))
    s = s.cut(cq.Workplane("XY").box(PROF_IN, LED_L, h - 1.2, centered=(True, False, False)))
    return s


def difuzor():
    return cq.Workplane("XY").box(PROF_IN - .2, LED_L, 1.0, centered=(True, False, False))


def cob():
    return cq.Workplane("XY").box(8, LED_L - 4, 1.6, centered=(True, False, False)).translate((0, 2, 0))


def klips():  # U yay klips: taban profilin sırtında, iki kulak yanlarda
    a, h = PROF; t = .8
    c = cq.Workplane("XY").box(a + 2 * t, 12, t, centered=(True, True, False)).translate((0, 0, h))
    for s in (-1, 1):
        c = c.union(cq.Workplane("XY").box(t, 12, 5, centered=(True, True, False)).translate((s * (a + t) / 2, 0, h - 5)))
    return c.cut(cq.Workplane("XY").workplane(offset=h - 1).circle(3.9).extrude(4))


def vida35x16():  # DIN 7505 benzeri, eksen +Z yukarı, baş altta z=0
    return (cq.Workplane("XY").circle(3.5).workplane(offset=2.4).circle(1.4).loft()
            .union(cq.Workplane("XY").workplane(offset=2.4).circle(1.25).extrude(13.6))
            .cut(cq.Workplane("XY").polygon(4, 2.4).extrude(1.4)))


# --- sensör kutusu (yerel: x ortalı, y=0 duvar, z=0 basamak üstü)
def _tilt(w):  # sensör eksen noktasında +y yönünü yukarı TILT kadar çevir
    return w.rotate((0, 0, 0), (1, 0, 0), TILT).translate((0, POD[1] - 8.0, SZ))


def pod():
    X, Y, Z = POD
    b = cq.Workplane("XY").box(X, Y, Z, centered=(True, False, False)).edges("|Z and >Y").fillet(5).edges(">Z").fillet(1.5)
    b = b.union(cq.Workplane("XY").box(X + 22, Y, 4, centered=(True, False, False)).edges("|Z and >Y").fillet(6))
    b = b.cut(box(-X / 2 + 2.5, -1, 4, X - 5, Y - 8.5, Z - 6.5))                     # iç boşluk, arkası açık
    b = b.cut(box(-X / 2 + 1.2, -1, 2.8, X - 2.4, 3.1, Z - 4.1))                    # kapak yuvası
    b = b.cut(cq.Workplane("XY").center(0, 13).circle(4.5).extrude(6))               # kablo
    px, pz, pt = PCB
    b = b.cut(_tilt(cq.Workplane("XY").box(px + .6, 20, pz + .6, centered=(True, False, True)).translate((0, -20 + pt + .2, 0))))
    cone = (cq.Workplane("XZ").rect(9.6, 7.0).workplane(offset=-14).rect(16.5, 14).loft())  # -> +y yönüne açılan pencere
    b = b.cut(_tilt(cone.translate((0, pt, 0))))
    for s in (-1, 1):
        b = b.cut(cq.Workplane("XY").center(s * 24.5, 12).circle(1.9).extrude(4))
        b = b.cut(cq.Workplane("XY").workplane(offset=1.6).center(s * 24.5, 12).circle(1.9).workplane(offset=2.4).circle(3.8).loft())
    return b


def pod_kapak():
    X, Y, Z = POD
    k = cq.Workplane("XY").box(X - 2.8, 1.9, Z - 4.5, centered=(True, False, False)).translate((0, .1, 3.0))
    r = _tilt(cq.Workplane("XY").box(14, 20, 8, centered=(True, False, True)).translate((0, -20 - .1, 0)))     # kartı öne bastıran takoz
    r = r.intersect(box(-X, 1.5, 0, 2 * X, Y, Z))
    r = r.cut(box(-3, 3, 0, 6, 40, Z))                                               # kablo lehimleri için oluk
    return k.union(r)


def sensor_pcb():
    px, pz, pt = PCB
    s = cq.Workplane("XY").box(px, pt, pz, centered=(True, False, True))
    s = s.union(cq.Workplane("XY").box(4.9, 1.0, 2.5, centered=(True, False, True)).translate((0, pt, 0)))
    return _tilt(s)


# --- kanal, pano
def kanal(L):  # x boyunca L, y=0 duvar, z yukarı 16
    return cq.Workplane("XY").box(L, KAN[0], KAN[1], centered=False).cut(box(-1, 1.2, 1.2, L + 2, KAN[0] - 2.4, KAN[1] - 2.4))


def egik_kanal():
    a = math.degrees(math.atan2(R, G)); L = math.hypot(R, G) * (N - 1)
    s = cq.Workplane("XY").box(L, KAN[1], KAN[0], centered=False).cut(box(-1, 1.2, 1.2, L + 2, KAN[1] - 2.4, KAN[0] - 2.4))
    s = s.translate((0, 0, -KAN[0])).rotate((0, 0, 0), (0, 1, 0), -a)
    return s.translate((D, 0, top(0) - T - KAN[1]))


def trunk_z(x):
    """eğik kanalın alt yüzü"""
    a = math.atan2(R, G)
    return top(0) - T - KAN[1] + (x - D) * R / G - KAN[0] / math.cos(a)


def pano_govde():
    X, Z, Y = BOX
    b = cq.Workplane("XY").box(X, Y - 20, Z, centered=False).edges("|Y").fillet(6).cut(box(4, 4, 4, X - 8, Y, Z - 8))
    return b.cut(box(X / 2 - 12.5, 0, Z - 5, 25, 20, 10)).cut(cq.Workplane("XY").center(40, 50).circle(6.5).extrude(6))


def pano_kapak():
    X, Z, Y = BOX
    k = cq.Workplane("XY").box(X, 20, Z, centered=False).edges("|Y").fillet(6).cut(box(4, -1, 4, X - 8, 17, Z - 8))
    return k.cut(cq.Workplane("XZ").center(X - 40, 40).circle(6.1).extrude(-30)).cut(cq.Workplane("XZ").center(X - 75, 40).circle(3).extrude(-30))


# Elektronik plakası: u=x (200) , v=z (205), yüzey y=+
PL = (200.0, 205.0, 3.0)
MOS = [(u, 22 + 27 * r) for u in (22, 62) for r in range(5)]
YER = {"MOSFET": (MOS, (34, 17, 12)), "ESP32": ([(148, 126)], (55, 28, 12)), "TCA9548A": ([(106, 90), (152, 90)], (30.6, 17.6, 2.7)),
       "LM2596": ([(110, 45), (165, 45)], (43, 21, 13)), "KLEMENS": ([(16 + 33.2 * k, v) for v in (162, 189) for k in range(6)], (30, 18.5, 8.5))}


def plaka():
    b = cq.Workplane("XZ").box(PL[0], PL[1], PL[2], centered=False).mirror("XZ")
    b = b.edges("|Y").fillet(5)
    for u, v in ((7, 7), (193, 7), (7, 148), (193, 148)):
        b = b.union(cq.Workplane("XZ").center(u, v).circle(5).extrude(8)).cut(cq.Workplane("XZ").workplane(offset=8).center(u, v).circle(1.9).extrude(-20))
        b = b.cut(cq.Workplane('XZ').workplane(offset=-PL[2] - .05).center(u, v).circle(3.8).workplane(offset=2.6).circle(1.85).loft())
    for ad, (yer, (a, c, h)) in YER.items():
        for u, v in yer:
            rim = cq.Workplane("XZ").center(u, v).rect(a + 2.8, c + 2.8).rect(a + .6, c + .6).extrude(-2.5).translate((0, PL[2], 0))
            b = b.union(rim)
            for s in (-1, 1):  # kablo bağı yarıkları
                b = b.cut(cq.Workplane("XZ").center(u, v + s * (c / 2 + 3.0)).rect(4, 1.8).extrude(-12).translate((0, -1, 0)))
    return b


def _mod(a, c, h, pcb=1.6):
    return cq.Workplane("XZ").rect(a, c).extrude(-pcb)


def m_mosfet():
    b = _mod(34, 17, 12)
    b = b.union(cq.Workplane("XZ").center(-13, 0).rect(7.5, 15).extrude(-10).translate((0, 1.6, 0)))
    b = b.union(cq.Workplane("XZ").center(12.5, 0).rect(6, 8).extrude(-9).translate((0, 1.6, 0)))
    for s in (-1, 1):
        b = b.union(cq.Workplane("XZ").center(0, s * 4).rect(6.5, 6).extrude(-2.3).translate((0, 1.6, 0)))
    return b


def m_esp32():
    b = _mod(55, 28, 12).union(cq.Workplane("XZ").center(-10, 0).rect(25.5, 18).extrude(-3.2).translate((0, 1.6, 0)))
    b = b.union(cq.Workplane("XZ").center(24.4, 0).rect(6, 7.8).extrude(-2.8).translate((0, 1.6, 0)))
    for s in (-1, 1):
        b = b.union(cq.Workplane("XZ").center(0, s * 12.7).rect(48.3, 2.5).extrude(-8.5).translate((0, 1.6, 0)))
    return b


def m_tca():
    return _mod(30.6, 17.6, 2.7).union(cq.Workplane("XZ").rect(7.8, 4.4).extrude(-1.1).translate((0, 1.6, 0)))


def m_buck():
    b = _mod(43, 21, 13).union(cq.Workplane("XZ").center(3, 0).rect(12, 12).extrude(-7).translate((0, 1.6, 0)))
    for s in (-1, 1):
        b = b.union(cq.Workplane("XZ").center(s * 15.5, 4).circle(4).extrude(-11).translate((0, 1.6, 0)))
    return b


def m_klemens():
    b = cq.Workplane("XZ").rect(30, 18.5).extrude(-8.5)
    for k in range(5):
        b = b.cut(cq.Workplane("XZ").center(-12 + 6 * k, 5).rect(4.4, 6).extrude(-2).translate((0, 6.6, 0)))
    return b


def psu():  # Mean Well LRS-100-24: 129 x 97 x 30
    b = cq.Workplane("XZ").box(129, 97, 30, centered=False).mirror("XZ")
    b = b.cut(box(-1, 14, 8, 17, 30, 81))
    for k in range(7):
        b = b.cut(cq.Workplane("XZ").center(35 + 13 * k, 48).slot2D(60, 5, 90).extrude(-2).translate((0, 28.2, 0)))
    return b


def klemens_blok():  # güç kaynağının vida klemensi
    b = box(1, 14, 12, 14, 11, 73)
    for k in range(7):
        b = b.cut(cq.Workplane("XZ").center(8, 17 + 10.3 * k).circle(3).extrude(-3).translate((0, 23, 0)))
    return b


def buton():
    return (cq.Workplane("XZ").circle(7).extrude(-2).union(cq.Workplane("XZ").circle(5.9).extrude(22))
            .union(cq.Workplane("XZ").circle(4.4).extrude(-3)))


def isik_s():
    return cq.Workplane("XZ").rect(14, 14).extrude(1.6).union(cq.Workplane("XZ").rect(4, 2.6).extrude(-1))


# ------------------------------------------------------------------ montaj listesi: (tr ad, kod, şekil, renk, grup, basamak)
def parcalar():
    L = []

    def ek(tr_ad, kod, w, renk, grup, st=0):
        L.append(dict(tr=tr_ad, kod=kod, w=w, renk=renk, grup=grup, st=st))
    pro, dif, cb, kl, vd, pd, pk, sp = profil(), difuzor(), cob(), klips(), vida35x16(), pod(), pod_kapak(), sensor_pcb()
    cx = LED_X + PROF[0] / 2
    for i in range(N):
        s, xx, zt = i + 1, x0(i), top(i); zb = zt - T
        zp = zb - CLIP_T - PROF[1]
        ek("Basamak" if i < N - 1 else "Sahanlik-basamagi", f"Tread_{s:02d}", tread(i).translate((xx, 0, zb)), KAYIN, "bina", s)
        ek("LED-profili-17x8", f"LedProfile_{s:02d}", pro.translate((xx + cx, LED_Y0, zp)), ALU, "led", s)
        ek("COB-LED-serit-24V", f"LedStrip_{s:02d}", cb.translate((xx + cx, LED_Y0, zp + PROF[1] - 1.2 - 1.6)), LEDC, "led", s)
        ek("Opal-difuzor", f"Diffuser_{s:02d}", dif.translate((xx + cx, LED_Y0, zp)), OPAL, "led", s)
        for k, yy in enumerate(CLIP_Y):
            ek("Profil-klipsi", f"Clip_{s:02d}_{k+1}", kl.translate((xx + cx, yy, zp)), CEL, "led", s)
            ek("Sunta-vidasi-3.5x16", f"Screw_clip_{s:02d}_{k+1}", vd.translate((xx + cx, yy, zb)), CEL, "vida", s)
        ek("Sensor-kutusu", f"SensorPod_{s:02d}", pd.translate((xx + SX, 0, zt)), TUR, "baski", s)
        ek("Sensor-kutusu-kapagi", f"SensorPodLid_{s:02d}", pk.translate((xx + SX, 0, zt)), ANTR, "baski", s)
        ek("VL53L1X-sensor-karti", f"VL53L1X_{s:02d}", sp.translate((xx + SX, 0, zt)), PCBB, "elektronik", s)
        for k, sg in enumerate((-1, 1)):
            ek("Sunta-vidasi-3.5x16", f"Screw_pod_{s:02d}_{k+1}",
               vd.rotate((0, 0, 0), (1, 0, 0), 180).translate((xx + SX + sg * 24.5, 12, zt + 4)), CEL, "vida", s)
        ek("Kablo-kanali-25x16-yatay", f"Duct_{s:02d}", kanal(D - 10).translate((xx + 10, 0, zb - KAN[1])), GRI, "kanal", s)
    ek("Kablo-kanali-25x16-egik", "Trunk_main", egik_kanal(), GRI, "kanal")
    xs = BOX_X + BOX[0] / 2; zt = trunk_z(xs - 12.5)
    st = cq.Workplane("XY").box(25, 16, zt - BOX_Z - BOX[1], centered=False).cut(box(1.2, 1.2, -1, 22.6, 13.6, 999))
    ek("Kablo-kanali-25x16-inis", "Trunk_drop", st.translate((xs - 12.5, 0, BOX_Z + BOX[1])), GRI, "kanal")
    ek("Siyah-dikme-80x80", "Post", post().translate((-POST / 2 - 4, W, 0)), SIYAH, "bina")
    o = (BOX_X, 0, BOX_Z)
    ek("Pano-govdesi-230x318", "BrainBox", pano_govde().translate(o), GRI, "beyin")
    ek("Pano-kapagi", "BrainBoxLid", pano_kapak().translate((o[0], BOX[2] - 20, o[2])), GRI, "beyin")
    pl0 = (BOX_X + 15, 4 + 8, BOX_Z + 105)
    ek("Elektronik-plakasi", "BrainPlate", plaka().translate(pl0), TUR, "baski")
    uret = {"MOSFET": (m_mosfet, "MOSFET-modulu", PCBG), "ESP32": (m_esp32, "ESP32-beyin-karti", SIYAH), "TCA9548A": (m_tca, "TCA9548A-I2C-coklayici", PCBB),
            "LM2596": (m_buck, "LM2596-regulator", PCBB), "KLEMENS": (m_klemens, "Yayli-klemens-5li", TUR)}
    for ad, (f, tr_ad, renk) in uret.items():
        w = f()
        for k, (u, v) in enumerate(YER[ad][0]):
            ek(tr_ad, f"{ad}_{k+1:02d}", w.translate((pl0[0] + u, pl0[1] + PL[2], pl0[2] + v)), renk, "beyin")
    for k, (u, v) in enumerate(((7, 7), (193, 7), (7, 148), (193, 148))):
        ek("Plaka-vidasi-3.5x16", f"Screw_plate_{k+1}", vd.rotate((0, 0, 0), (1, 0, 0), 90).translate((pl0[0] + u, pl0[1] + PL[2] + .05, pl0[2] + v)), CEL, "vida")
    ps0 = (BOX_X + 45, 4.0, BOX_Z + 6)
    ek("Guc-kaynagi-LRS-100-24", "PSU", psu().translate(ps0), CEL, "beyin")
    ek("Guc-kaynagi-klemensi", "PSU_terminal", klemens_blok().translate(ps0), SIYAH, "beyin")
    ek("Mod-butonu-12mm", "ModeButton", buton().translate((BOX_X + BOX[0] - 40, BOX[2], BOX_Z + 40)), CEL, "beyin")
    ek("TEMT6000-isik-sensoru", "AmbientSensor", isik_s().translate((BOX_X + BOX[0] - 75, BOX[2] - 4.05, BOX_Z + 40)), PCBG, "beyin")
    for k, p in enumerate(L):
        p["no"] = k + 1
    return L


ascii_ = lambda s: re.sub(r"[^A-Za-z0-9_.()-]", "-", s)


def stl_uret(P):
    d = ROOT / "02-STL-Baski"
    [f.unlink() for f in d.glob("*.stl")]
    lay = lambda w: w.translate((0, 0, -w.val().BoundingBox().zmin))
    isler = [("Sensor-kutusu-(SensorPod)-10adet", lay(pod().rotate((0, 0, 0), (1, 0, 0), -90)), "10", "Turuncu", "Ön yüz (pencere) tablada; arka açık taraf yukarı"),
             ("Sensor-kutusu-kapagi-(SensorPodLid)-10adet", lay(pod_kapak().rotate((0, 0, 0), (1, 0, 0), 90)), "10", "Antrasit", "Düz duvar yüzü tablada; takoz yukarı"),
             ("Elektronik-plakasi-(BrainPlate)-1adet", lay(plaka().rotate((0, 0, 0), (1, 0, 0), 90)), "1", "Turuncu", "Ayaklar tablada; ayakların arası köprü olur, 'yalnız tabladan' destek açın")]
    out = []
    for k, (ad, w, adet, renk, nt) in enumerate(isler):
        f = d / f"{k+1:03d}-{ad}.stl"
        cq.exporters.export(w, str(f), tolerance=.05, angularTolerance=.2)
        bb = w.val().BoundingBox(); v = w.val().Volume()
        out.append(dict(dosya=f.name, adet=int(adet), renk=renk, olcu=[round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)],
                        gram=round(v / 1000 * 1.27 * .75, 1), nt=nt, solid=len(w.val().Solids()), valid=w.val().isValid()))
    return out


def cakisma(P):
    bbs = [p["w"].val().BoundingBox() for p in P]
    aday, temas = 0, []
    for i in range(len(P)):
        for j in range(i + 1, len(P)):
            a, b = bbs[i], bbs[j]
            if a.xmin < b.xmax - .01 and b.xmin < a.xmax - .01 and a.ymin < b.ymax - .01 and b.ymin < a.ymax - .01 and a.zmin < b.zmax - .01 and b.zmin < a.zmax - .01:
                aday += 1
                v = P[i]["w"].val().intersect(P[j]["w"].val()).Volume()
                if v > .5:
                    temas.append((P[i]["kod"], P[j]["kod"], round(v, 1)))
    return aday, temas


def mesh_json(P):
    """Simülasyon için: aynı grup+renk+basamak birleşik üçgen ağ (float32 base64)."""
    out = {}
    for p in P:
        if p["kod"].startswith("Tread"):
            continue      # basamaklar simülasyonda ahşap dokulu çizilir (aynı ölçüler)
        vs, ts = p["w"].val().tessellate(.25, .35)
        v = np.array([[q.x, q.y, q.z] for q in vs], np.float32); t = np.array(ts, np.int64)
        tri = v[t].reshape(-1, 3)
        key = (p["grup"], p["renk"], p["st"], re.sub(r"_?\d+(_\d+)?$", "", p["kod"]))
        out.setdefault(key, []).append(tri)
    return [dict(g=k[0], c=k[1], s=k[2], k=k[3], v=base64.b64encode(np.concatenate(a).astype("<f4").tobytes()).decode()) for k, a in out.items()]


def main():
    P = parcalar()
    d = ROOT / "01-STEP-Parcalar"
    [f.unlink() for f in d.glob("*.step")]
    asm = cq.Assembly(name="Alloydrive_Lumistep")
    gecersiz = []
    for p in P:
        s = p["w"].val()
        if not s.isValid() or s.Volume() <= 0:
            gecersiz.append(p["kod"])
        p["dosya"] = ascii_(f"{p['no']:03d}-{p['tr']}-({p['kod']})-K01-1adet.step")
        a = cq.Assembly(name=p["kod"]); a.add(p["w"], name=p["kod"] + "_kati", color=cq.Color(*p["renk"])); a.export(str(d / p["dosya"]))
        asm.add(p["w"], name=f"{p['no']:03d}_{ascii_(p['tr'])}_{p['kod']}", color=cq.Color(*p["renk"]))
    m = ROOT / "03-Montaj-STEP" / "Alloydrive-Lumistep-Tam-Montaj.step"
    asm.export(str(m))
    stl = stl_uret(P)
    aday, temas = cakisma(P)
    (ROOT / "00-Kaynak" / "mesh.json").write_text(json.dumps(mesh_json(P)), encoding="utf8")
    rapor = dict(parca=len(P), gecersiz=gecersiz, aday_cift=aday, temas=temas, stl=stl, montaj_MB=round(m.stat().st_size / 1e6, 1),
                 liste=[dict(no=p["no"], tr=p["tr"], kod=p["kod"], dosya=p["dosya"]) for p in P])
    (ROOT / "04-Dogrulama" / "cad.json").write_text(json.dumps(rapor, ensure_ascii=False, indent=1), encoding="utf8")
    print(len(P), "parça; geçersiz:", gecersiz, "; aday", aday, "; temas:", temas); print(stl)


if __name__ == "__main__":
    main()
