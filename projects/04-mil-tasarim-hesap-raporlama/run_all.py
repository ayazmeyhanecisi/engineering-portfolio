"""Örnek girdileri çalıştırır: Rev A kontrolü → standart çaplara otomatik revizyon (Rev B) → raporlar, grafikler, results.json."""
from __future__ import annotations
import copy
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import shaftcalc as sc  # noqa: E402
import shaft_report as sr  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

STD_D = [20, 22, 25, 28, 30, 32, 35, 38, 40, 42, 45, 48, 50, 55, 60, 63, 65, 70, 75, 80, 85, 90, 95, 100]   # mm (R20 tabanlı)
REP = ROOT / "outputs" / "reports"; GEN = ROOT / "outputs" / "generated_inputs"; FIG = ROOT / "outputs" / "figures"


def revise(d):
    """Uygun olmayan her kesiti, DE-Goodman şartını sağlayan en küçük standart çapa büyütür (kb çapa bağlı → yinelemeli)."""
    d = copy.deepcopy(d); changes = []
    n_target = d.get("n_target", 2.0)
    for s in d["sections"]:
        while True:
            inp = sc.from_dict(d)
            r = sc.section_check(inp, next(x for x in inp.sections if x.name == s["name"]))
            if r["n_goodman"] >= n_target and r["n_yield"] >= n_target:
                break
            bigger = [v for v in STD_D if v > s["d"]]
            old = s["d"]; s["d"] = float(bigger[0])
            changes.append((s["name"], old, s["d"]))
    d["name"] = d["name"].replace("(örnek)", "(Rev B)")
    return d, changes


def main():
    pk.use_style(); t0 = time.time()
    GEN.mkdir(parents=True, exist_ok=True)
    cases = []
    for jf in sorted((ROOT / "examples").glob("*.json")):
        dA = json.loads(jf.read_text(encoding="utf-8"))
        resA, infoA = sr.run(jf, REP)
        dB, ch = revise(dA)
        jB = GEN / f"{jf.stem}_revB.json"
        jB.write_text(json.dumps(dB, ensure_ascii=False, indent=2), encoding="utf-8")
        resB, infoB = sr.run(jB, REP)
        # kütle değişimi (yaklaşık: kesit çaplarının kare ortalaması orantısı)
        sA = sum(s["d"] ** 2 for s in dA["sections"]); sB = sum(s["d"] ** 2 for s in dB["sections"])
        cases.append({"file": jf.name, "name": dA["name"], "revA": {"n_min": resA["n_min"], "critical": resA["critical"], "ok": resA["ok"],
                      "sections": [{k: s[k] for k in ("name", "d", "n_goodman", "n_yield", "d_req_DE_Goodman", "Kf", "Se", "M")} for s in resA["sections"]],
                      "bearings": resA["bearings"], "seconds": infoA["seconds"], "pages": infoA["pdf_pages"]},
                      "revB": {"n_min": resB["n_min"], "critical": resB["critical"], "ok": resB["ok"],
                               "sections": [{k: s[k] for k in ("name", "d", "n_goodman", "n_yield")} for s in resB["sections"]],
                               "seconds": infoB["seconds"]},
                      "changes": ch, "area_sum_increase_pct": 100 * (sB / sA - 1)})
        print(jf.stem, resA["n_min"], "->", resB["n_min"], ch)

    # vitrin grafiği: Rev A ↔ Rev B emniyet katsayıları
    fig, axs = plt.subplots(1, len(cases), figsize=(7.4, 3.2), sharey=True)
    for ax, c in zip(axs, cases):
        names = [s["name"] for s in c["revA"]["sections"]]
        import numpy as np
        xi = np.arange(len(names))
        ax.bar(xi - 0.2, [s["n_goodman"] for s in c["revA"]["sections"]], 0.38, color=pk.S2, label="Rev A")
        ax.bar(xi + 0.2, [s["n_goodman"] for s in c["revB"]["sections"]], 0.38, color=pk.S1, label="Rev B (otomatik)")
        ax.axhline(2.0, color=pk.INK, ls="--", lw=1)
        ax.set_xticks(xi, names, rotation=30, ha="right", fontsize=8)
        ax.set_title(c["name"].replace(" (örnek)", ""), fontsize=9.5); ax.grid(axis="x", visible=False)
    axs[0].set_ylabel("Yorulma emniyeti n (DE-Goodman)"); axs[0].legend(fontsize=8)
    fig.text(0.5, 0.99, "Kesit bazında emniyet katsayısı – kesikli çizgi: hedef n = 2", ha="center", va="top", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    showcase = pk.save(fig, FIG / "01_revA_revB.png")

    pk.write_results(ROOT, {"generated": time.strftime("%Y-%m-%d %H:%M"), "cases": cases, "std_diameters": STD_D,
                            "figures": {"showcase": str(Path(showcase).relative_to(ROOT)).replace("\\", "/"),
                                        **{f"diagram_{c['file'][:-5]}": f"outputs/reports/{c['file'][:-5]}_diyagram.png" for c in cases}},
                            "runtime_s": round(time.time() - t0, 1)})


if __name__ == "__main__":
    main()
