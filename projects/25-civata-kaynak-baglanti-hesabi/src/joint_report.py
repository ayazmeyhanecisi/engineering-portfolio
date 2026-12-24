"""JSON girdi → cıvata + kaynak hesap föyü (PDF). Kullanım: python src/joint_report.py examples/ornek.json --out outputs/reports"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / "tools"))
import joints as j  # noqa: E402
import portkit as pk  # noqa: E402
from portkit import tr  # noqa: E402

OK, NO = "UYGUN", "UYGUN DEĞİL"


def build(spec: dict, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    name = spec.get("name", "hesap")
    res = {"name": name}
    rp = pk.Report(out_dir / f"Hesap_Foyu_{name}.pdf", spec.get("title", "Bağlantı Hesap Föyü"),
                   "VDI 2230 Kısım 1 yaklaşımı (cıvata) · EN 1993-1-8 + FAT S–N (kaynak) · otomatik üretildi", "Bağlantı Hesap Föyü")
    if "bolt" in spec:
        c = j.BoltCase(**spec["bolt"]); r = j.analyse_bolt(c); res["bolt"] = r
        rp.h1(f"Cıvata: M{c.d} – {c.grade}")
        rp.table([["Girdi", "Değer", "Girdi", "Değer"],
                  ["Sıkıştırma boyu l_K", f"{tr(c.l_K, 0)} mm", "Eşdeğer dış çap D_A", f"{tr(c.D_A, 0)} mm"],
                  ["İşletme yükü F_A", f"{tr(c.F_A_min/1e3, 1)} … {tr(c.F_A_max/1e3, 1)} kN", "Gerekli sıkıştırma F_Kerf", f"{tr(c.F_Kerf/1e3, 1)} kN"],
                  ["Sıkma katsayısı α_A", tr(c.alpha_A, 1), "Sürtünme μ_G / μ_K", f"{tr(c.mu_G, 2)} / {tr(c.mu_K, 2)}"],
                  ["Yük giriş faktörü n", tr(c.n_load, 2), "Sınır yüzey basıncı p_G", f"{tr(c.p_G, 0)} MPa"]])
        rp.table([["Ara sonuç", "Değer", "Ara sonuç", "Değer"],
                  ["Cıvata esnekliği δ_S", f"{tr(r['delta_S']*1e6, 3)} µm/kN", "Parça esnekliği δ_P", f"{tr(r['delta_P']*1e6, 3)} µm/kN"],
                  ["Yük faktörü Φ_K / Φ", f"{tr(r['Phi_K'], 3)} / {tr(r['Phi'], 3)}", "Oturma kaybı F_Z", f"{tr(r['F_Z']/1e3, 2)} kN ({tr(r['f_Z_um'], 1)} µm)"],
                  ["Gerekli F_M,min / F_M,max", f"{tr(r['F_Mmin_req']/1e3, 1)} / {tr(r['F_Mmax_req']/1e3, 1)} kN", "İzin verilen F_M,zul", f"{tr(r['F_Mzul']/1e3, 1)} kN"],
                  ["Sıkma torku M_A", f"{tr(r['M_A_Nm'], 0)} N·m", "Kalan sıkıştırma F_KR", f"{tr(r['F_KR']/1e3, 1)} kN"],
                  ["İşletme gerilmesi σ_red,B", f"{tr(r['sigma_red_B'], 0)} MPa (S_F {tr(r['S_F'], 2)})", "Genlik σ_a / σ_ASV", f"{tr(r['sigma_a'], 1)} / {tr(r['sigma_ASV'], 1)} MPa (S_D {tr(r['S_D'], 1)})"],
                  ["Baş altı basıncı p_max", f"{tr(r['p_max'], 0)} MPa (S_p {tr(r['S_p'], 2)})", "", ""]])
        rp.table([["Kontrol", "Sonuç"]] + [[k, OK if v else NO] for k, v in r["checks"].items()])
        rp.p(f"<b>Sonuç: {'cıvata tüm kontrolleri sağlıyor' if r['ok'] else 'cıvata en az bir kontrolü sağlamıyor'}.</b>")
    if "weld" in spec:
        g = j.WeldGroup(**spec["weld"]); w = j.weld_required_throat(g); res["weld"] = w
        rp.h1("Kaynak grubu: iki düşey köşe kaynağı")
        rp.table([["Girdi", "Değer", "Girdi", "Değer"],
                  ["Kaynak boyu h / aralık b", f"{tr(g.h, 0)} / {tr(g.b, 0)} mm", "Dış merkezlik e", f"{tr(g.e, 0)} mm"],
                  ["Yük P", f"{tr(g.P_min/1e3, 1)} … {tr(g.P_max/1e3, 1)} kN", "Çevrim sayısı N", f"{g.N:.0e}".replace("e+0", "·10^")],
                  ["Malzeme f_u / β_w", f"{tr(g.fu, 0)} MPa / {tr(g.beta_w, 2)}", "FAT / m", f"{tr(g.FAT, 0)} MPa / {tr(g.m, 0)}"]])
        rp.table([["Sonuç", "Değer"],
                  ["Tasarım kayma dayanımı f_vw,d", f"{tr(w['f_vw'], 0)} MPa"],
                  ["Statik gereken boğaz (γ_F = %s)" % tr(g.gamma_F, 2), f"{tr(w['a_static'], 2)} mm"],
                  ["Yorulma dayanımı Δσ_R (N, γ_Mf)", f"{tr(w['d_sigma_R'], 1)} MPa"],
                  ["Yorulma için gereken boğaz", f"{tr(w['a_fatigue'], 2)} mm"],
                  ["Gereken boğaz a (belirleyici)", f"{tr(w['a_req'], 2)} mm ({w['governing']})"]])
    res["pages"] = rp.build()
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec"); ap.add_argument("--out", default="outputs/reports")
    a = ap.parse_args()
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    r = build(spec, Path(a.out))
    print(r["name"], "bolt ok" if r.get("bolt", {}).get("ok") else "bolt fail/none", "pages", r["pages"])


if __name__ == "__main__":
    main()
