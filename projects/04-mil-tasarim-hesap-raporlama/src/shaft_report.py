"""Komut satırı aracı: JSON girdi → mil hesabı → PDF hesap raporu + Excel hesap tablosu + PNG diyagram.

Kullanım:  python src/shaft_report.py examples/redüktör_ara_mil.json --out outputs/reports
"""
from __future__ import annotations
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / "tools"))
import shaftcalc as sc  # noqa: E402
import portkit as pk  # noqa: E402
from portkit import tr  # noqa: E402


def diagram(res, inp, path):
    import matplotlib.pyplot as plt
    pk.use_style()
    fig, (a0, a1) = plt.subplots(2, 1, figsize=(6.6, 4.2), sharex=True, gridspec_kw={"height_ratios": [1, 2]})
    # şematik
    a0.plot([0, inp.L], [0, 0], color=pk.INK, lw=6, solid_capstyle="butt")
    for xb in (0, inp.L):
        a0.plot(xb, -0.35, marker="^", ms=12, color=pk.INK2)
    for l in inp.loads:
        a0.annotate("", (l.x, 0.05), (l.x, 0.8), arrowprops=dict(arrowstyle="->", color=pk.S2, lw=2))
        a0.text(l.x, 0.9, l.name or "F", ha="center", fontsize=8, color=pk.INK)
    for s in inp.sections:
        a0.plot(s.x, 0, marker="o", ms=7, color=pk.S1, mec="white")
        a0.text(s.x, -0.75, s.name, ha="center", fontsize=7.5, color=pk.S1)
    a0.set_ylim(-1.1, 1.2); a0.axis("off"); a0.set_title(f"{inp.name}: yükleme şeması ve bileşke eğilme momenti")
    a1.plot(res["x"], res["My"] / 1e3, color=pk.S1, lw=1.4, label="M (y-düzlemi)")
    a1.plot(res["x"], res["Mz"] / 1e3, color=pk.S3, lw=1.4, label="M (z-düzlemi)")
    a1.plot(res["x"], res["M"] / 1e3, color=pk.S2, lw=2.2, label="Bileşke |M|")
    for s in res["sections"]:
        a1.plot(s["x"], s["M"] / 1e3, marker="o", color=pk.S1, ms=6, mec="white")
    a1.set_xlabel("Eksen boyunca konum x [mm]"); a1.set_ylabel("Moment [N·m]"); a1.legend(fontsize=8)
    return pk.save(fig, path)


def write_xlsx(res, inp, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook(); ws = wb.active; ws.title = "Girdiler"
    hdr = Font(bold=True, color="FFFFFF"); fill = PatternFill("solid", fgColor="0F3D7A")
    rows = [("Parametre", "Değer", "Birim"), ("Mil", inp.name, ""), ("Yatak aralığı L", inp.L, "mm"), ("Tork T", inp.torque, "N·mm"),
            ("Malzeme", inp.material.name, ""), ("Sut", inp.material.Sut, "MPa"), ("Sy", inp.material.Sy, "MPa"),
            ("Yüzey", inp.material.surface, ""), ("Devir", inp.rpm, "dev/dk"), ("Güvenilirlik", inp.reliability, ""),
            ("Sıcaklık", inp.temp_C, "°C"), ("Hedef emniyet katsayısı", inp.n_target, "")]
    for r in rows:
        ws.append(r)
    ws.append(()); ws.append(("Yük", "x [mm]", "Fy [N]", "Fz [N]"))
    for l in inp.loads:
        ws.append((l.name, l.x, l.Fy, l.Fz))
    ws2 = wb.create_sheet("Kesit_Kontrolu")
    keys = [("name", "Kesit"), ("x", "x [mm]"), ("d", "d [mm]"), ("M", "M [N·mm]"), ("T", "T [N·mm]"), ("Kf", "Kf"), ("Kfs", "Kfs"),
            ("ka", "ka"), ("kb", "kb"), ("kd", "kd"), ("ke", "ke"), ("Se", "Se [MPa]"), ("sig_a", "σa [MPa]"), ("tau_m", "τm [MPa]"),
            ("n_goodman", "n (DE-Goodman)"), ("n_yield", "n (akma)"), ("d_req_DE_Goodman", "d gerekli [mm]"), ("ok", "Uygun")]
    ws2.append([k[1] for k in keys])
    for s in res["sections"]:
        ws2.append([round(s[k], 4) if isinstance(s[k], float) else s[k] for k, _ in keys])
    if res["bearings"]:
        ws3 = wb.create_sheet("Rulman_L10")
        ws3.append(("Yatak", "F [N]", "L10 [dev]", "L10 [saat]", "Uygun"))
        for n, b in res["bearings"].items():
            ws3.append((n, round(b["F_N"], 1), round(b["L10_rev"]), round(b["L10_h"]), b["ok"]))
    for w in wb.worksheets:
        for c in w[1]:
            c.font, c.fill = hdr, fill
        for col in w.columns:
            w.column_dimensions[col[0].column_letter].width = max(12, max(len(str(c.value or "")) for c in col) + 2)
    wb.save(path)


def write_pdf(res, inp, png, path):
    rp = pk.Report(path, f"Mil Hesap Raporu – {inp.name}",
                   f"Otomatik üretildi: shaft_report.py · {time.strftime('%Y-%m-%d %H:%M')} · Yöntem: DE-Goodman, Marin faktörleri, L10",
                   f"Mil Hesap Raporu – {inp.name}")
    c = next(s for s in res["sections"] if s["name"] == res["critical"])
    verdict = "UYGUN" if res["ok"] else "UYGUN DEĞİL"
    rp.kpis([(verdict, "genel sonuç"), (tr(res["n_min"], 2), f"en küçük yorulma emniyeti<br/>({res['critical']})"),
             (f"{tr(c['d_req_DE_Goodman'], 1)} mm", f"kritik kesitte gerekli çap<br/>(n = {tr(inp.n_target, 1)})"),
             (f"{tr(min(b['L10_h'] for b in res['bearings'].values()), 0)} h" if res["bearings"] else "–", "en kısa rulman ömrü L10")])
    rp.h1("1. Girdiler")
    m = inp.material
    rp.table([["Parametre", "Değer"], ["Malzeme", f"{m.name} (S<sub>ut</sub> = {tr(m.Sut, 0)} MPa, S<sub>y</sub> = {tr(m.Sy, 0)} MPa, {m.surface})"],
              ["Yatak aralığı / tork", f"{tr(inp.L, 0)} mm / {tr(inp.torque/1e3, 1)} N·m"],
              ["Devir / güvenilirlik / sıcaklık", f"{tr(inp.rpm, 0)} dev/dk / {inp.reliability} / {tr(inp.temp_C, 0)} °C"],
              ["Yükler", "; ".join(f"{l.name}: x={tr(l.x, 0)} mm, F<sub>y</sub>={tr(l.Fy, 0)} N, F<sub>z</sub>={tr(l.Fz, 0)} N" for l in inp.loads)]],
             [0.32, 0.68])
    if inp.meta.get("note"):
        rp.p(inp.meta["note"], "small")
    rp.h1("2. Mesnet tepkileri ve moment diyagramı")
    R = res["reactions"]
    rp.p(f"R<sub>A</sub> = ({tr(R['Fy'][0], 1)}, {tr(R['Fz'][0], 1)}) N, R<sub>B</sub> = ({tr(R['Fy'][1], 1)}, {tr(R['Fz'][1], 1)}) N  (y, z bileşenleri; ΣF = 0, ΣM = 0).")
    rp.img(png, 0.72)
    rp.h1("3. Kesit kontrolleri (DE-Goodman)")
    rp.p("σ<sub>a</sub> = 32K<sub>f</sub>M<sub>a</sub>/(πd³), τ<sub>m</sub> = 16K<sub>fs</sub>T<sub>m</sub>/(πd³), 1/n = σ<sub>a</sub>/S<sub>e</sub> + √3·τ<sub>m</sub>/S<sub>ut</sub>; "
         "S<sub>e</sub> = k<sub>a</sub>k<sub>b</sub>k<sub>c</sub>k<sub>d</sub>k<sub>e</sub>·S<sub>e</sub>'; K<sub>f</sub> = 1 + q(K<sub>t</sub> − 1), q Neuber/Kuhn–Hardrath.", "small")
    s0 = res["sections"][0]
    rp.p(f"Ortak Marin faktörleri: k<sub>a</sub> = {tr(s0['ka'], 3)} ({m.surface}), k<sub>c</sub> = 1 (eğilme), k<sub>d</sub> = {tr(s0['kd'], 3)} "
         f"({tr(inp.temp_C, 0)} °C), k<sub>e</sub> = {tr(s0['ke'], 3)} (R = {inp.reliability}), S<sub>e</sub>' = {tr(s0['Se_prime'], 0)} MPa; "
         "k<sub>b</sub> kesit çapına bağlıdır.", "small")
    rp.table([["Kesit", "d [mm]", "M [N·m]", "K<sub>f</sub> / K<sub>fs</sub>", "k<sub>b</sub>", "S<sub>e</sub> [MPa]",
               "σ<sub>a</sub> / τ<sub>m</sub> [MPa]", "n<sub>f</sub>", "n<sub>y</sub>", "d<sub>ger</sub>"]] +
             [[s["name"], tr(s["d"], 0), tr(s["M"] / 1e3, 1), f"{tr(s['Kf'], 2)} / {tr(s['Kfs'], 2)}",
               tr(s["kb"], 3), tr(s["Se"], 0),
               f"{tr(s['sig_a'], 1)} / {tr(s['tau_m'], 1)}", tr(s["n_goodman"], 2), tr(s["n_yield"], 2), tr(s["d_req_DE_Goodman"], 1)]
              for s in res["sections"]])
    if res["bearings"]:
        rp.h1("4. Rulman ömrü")
        rp.p(f"L<sub>10</sub> = (C<sub>10</sub>/F)³·10⁶ devir, C<sub>10</sub> = {tr(inp.bearing_C10_kN, 1)} kN (kullanıcı girdisi), gerekli {tr(inp.bearing_life_req_h, 0)} h. " +
             "; ".join(f"Yatak {n}: F = {tr(b['F_N'], 0)} N → L<sub>10</sub> = {tr(b['L10_h'], 0)} h ({'uygun' if b['ok'] else 'yetersiz'})"
                       for n, b in res["bearings"].items()))
    rp.p("Not: Bu rapor bir ön tasarım hesabıdır; çentik faktörleri (K<sub>t</sub>) kullanıcı girdisidir, eksenel yük, darbe faktörü ve "
         "mil sehimi/eğimi bu sürümde kontrol edilmez.", "small")
    return rp.build()


def run(json_path, out_dir):
    t0 = time.perf_counter()
    d = json.loads(Path(json_path).read_text(encoding="utf-8"))
    inp = sc.from_dict(d)
    res = sc.analyse(inp)
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(json_path).stem
    png = diagram(res, inp, out_dir / f"{stem}_diyagram.png")
    write_xlsx(res, inp, out_dir / f"{stem}_hesap.xlsx")
    pages = write_pdf(res, inp, png, out_dir / f"{stem}_rapor.pdf")
    return res, {"pdf_pages": pages, "seconds": time.perf_counter() - t0, "stem": stem}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Mil hesap raporu üretici")
    ap.add_argument("json"); ap.add_argument("--out", default="outputs/reports")
    a = ap.parse_args()
    res, info = run(a.json, a.out)
    print(f"{res['name']}: n_min = {res['n_min']:.2f} ({res['critical']}), {'UYGUN' if res['ok'] else 'UYGUN DEĞİL'} "
          f"→ {info['stem']}_rapor.pdf ({info['pdf_pages']} s), {info['seconds']:.2f} s")
