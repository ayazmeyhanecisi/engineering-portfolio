"""Ortam doğrulama: her kütüphaneyi içe aktarır ve küçük bir gerçek işlem yaptırır.
Çalıştır:  python tools/verify_env.py
Çıktı:     tools/_env_check/ altında STEP, STL, PNG, PDF, XLSX dosyaları + env_report.json
"""
import importlib, json, platform, sys, traceback
from pathlib import Path

OUT = Path(__file__).parent / "_env_check"
OUT.mkdir(exist_ok=True)
results = {}


def check(name, fn):
    try:
        info = fn()
        results[name] = {"ok": True, "info": info}
        print(f"[OK]   {name}: {info}")
    except Exception as e:  # noqa: BLE001
        results[name] = {"ok": False, "error": repr(e)}
        print(f"[FAIL] {name}: {e!r}")
        traceback.print_exc()


def ver(mod):
    m = importlib.import_module(mod)
    return getattr(m, "__version__", "?")


def t_numpy_scipy():
    import numpy as np
    from scipy import integrate
    val, _ = integrate.quad(lambda x: x**2, 0, 3)  # = 9
    assert abs(val - 9) < 1e-9
    return f"numpy {np.__version__}, scipy {ver('scipy')}, ∫x²dx(0..3)={val:.6f}"


def t_matplotlib():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    x = np.linspace(0, 2 * np.pi, 200)
    fig, ax = plt.subplots(figsize=(4, 3), dpi=150)
    ax.plot(x, np.sin(x)); ax.set_title("env check")
    fig.savefig(OUT / "plot.png"); plt.close(fig)
    return f"matplotlib {matplotlib.__version__}, plot.png yazıldı"


def t_cadquery():
    import cadquery as cq
    part = cq.Workplane("XY").box(40, 20, 5).faces(">Z").workplane().hole(6)
    cq.exporters.export(part, str(OUT / "test_plate.step"))
    cq.exporters.export(part, str(OUT / "test_plate.stl"))
    vol = part.val().Volume()
    return f"cadquery {cq.__version__}, hacim={vol:.1f} mm³, STEP+STL yazıldı"


def t_trimesh():
    import trimesh
    m = trimesh.load(OUT / "test_plate.stl")
    return f"trimesh {trimesh.__version__}, watertight={m.is_watertight}, hacim={m.volume:.1f} mm³"


def t_control():
    import control as ct
    G = ct.tf([1], [1, 2, 1])
    C = ct.tf([2, 1], [1, 0])  # PI
    T = ct.feedback(C * G)
    info = ct.step_info(T)
    return f"control {ct.__version__}, PI kapalı çevrim yerleşme={info['SettlingTime']:.2f}s"


def t_opencv():
    import cv2, numpy as np
    img = np.zeros((100, 100), np.uint8); cv2.circle(img, (50, 50), 20, 255, -1)
    cnts, _ = cv2.findContours(img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return f"opencv {cv2.__version__}, kontur={len(cnts)}, alan={cv2.contourArea(cnts[0]):.0f}px"


def t_sklearn():
    from sklearn.ensemble import IsolationForest
    import numpy as np
    X = np.random.default_rng(0).normal(size=(200, 3))
    IsolationForest(random_state=0).fit(X)
    return f"scikit-learn {ver('sklearn')}, skimage {ver('skimage')}"


def t_reportlab():
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Image
    from reportlab.lib.styles import getSampleStyleSheet
    doc = SimpleDocTemplate(str(OUT / "test_report.pdf"), pagesize=A4)
    s = getSampleStyleSheet()
    doc.build([Paragraph("Ortam testi", s["Title"]), Image(str(OUT / "plot.png"), 300, 225)])
    from pypdf import PdfReader
    n = len(PdfReader(OUT / "test_report.pdf").pages)
    return f"reportlab {ver('reportlab')}, pypdf {ver('pypdf')}, {n} sayfa PDF"


def t_openpyxl():
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["Parça", "Adet", "Birim ₺", "Toplam"]); ws.append(["M3 cıvata", 8, 2.5, "=B2*C2"])
    wb.save(OUT / "test_bom.xlsx")
    return f"openpyxl {openpyxl.__version__}, test_bom.xlsx yazıldı"


def t_misc():
    return ", ".join(f"{m} {ver(m)}" for m in ["pandas", "sympy", "plotly", "streamlit", "jinja2", "pytest"])


for n, f in [("numpy+scipy", t_numpy_scipy), ("matplotlib", t_matplotlib), ("cadquery", t_cadquery),
             ("trimesh", t_trimesh), ("control", t_control), ("opencv", t_opencv),
             ("sklearn+skimage", t_sklearn), ("reportlab+pypdf", t_reportlab),
             ("openpyxl", t_openpyxl), ("diğer", t_misc)]:
    check(n, f)

summary = {"python": sys.version, "platform": platform.platform(), "results": results}
(OUT / "env_report.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
ok = sum(r["ok"] for r in results.values())
print(f"\n{ok}/{len(results)} kontrol başarılı")
sys.exit(0 if ok == len(results) else 1)
