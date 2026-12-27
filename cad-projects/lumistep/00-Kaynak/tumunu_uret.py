"""olculer.py değişince her şeyi yeniden üretir (~2 dk). Gerekenler: cadquery, numpy, matplotlib, pillow, openpyxl, pytest; node; Edge; sim için three + esbuild (sim_uret.py içindeki NM yolu)."""
import json, os, re, subprocess, sys
from pathlib import Path
H = Path(__file__).resolve().parent; env = {**os.environ, "PYTHONIOENCODING": "utf8", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
def r(*a): print(">", *a, flush=True); subprocess.run(a, cwd=H, check=True, env=env)
def test():
    q = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(H.parent / "05-Yazilim/test")], capture_output=True, text=True, env=env); print(q.stdout[-300:])
    g, b = (int(m.group(1)) if (m := re.search(rf"(\d+) {k}", q.stdout)) else 0 for k in ("passed", "failed")); assert g, q.stdout + q.stderr
    (H.parent / "04-Dogrulama/test.json").write_text(json.dumps({"gecen": g, "toplam": g + b}))
if __name__ == "__main__":
    if "--cad-yok" not in sys.argv: r(sys.executable, "cad_model.py"); r(sys.executable, "muhendislik.py")
    test(); r(sys.executable, "sim_uret.py"); r("node", "yakala.mjs", "yuruyus.mjs"); r("node", "yakala.mjs", "gorseller.mjs"); r(sys.executable, "rapor_uret.py")
