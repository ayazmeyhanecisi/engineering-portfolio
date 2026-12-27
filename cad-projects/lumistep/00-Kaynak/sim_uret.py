"""three.js + çekirdek + CAD ağları -> tek dosyalık çevrimdışı HTML"""
import json, os, subprocess, tempfile
from pathlib import Path
import olculer as o
H = Path(__file__).resolve().parent; NM = H / "node_modules"   # npm install three esbuild
out = Path(tempfile.gettempdir()) / "lumistep_bundle.js"
subprocess.run(["node", str(NM / "esbuild/bin/esbuild"), str(H / "sim_main.js"), "--bundle", "--minify", "--format=iife", f"--outfile={out}", "--log-level=warning"],
               check=True, env={**os.environ, "NODE_PATH": str(NM)})
data = {k: getattr(o, k) for k in "N W D T R G LAND_D LAND_W SX SZ TILT FOV POD LED_L LED_Y0 LED_X PROF KAN BOX BOX_X BOX_Z".split()}
sf = lambda s: s.replace("</script", "<\\/script")
t = (H / "sim_sablon.html").read_text(encoding="utf8")
t = t.replace("/*DATA*/", f"window.OLCU={json.dumps(data)};window.MESH={(H/'mesh.json').read_text(encoding='utf8')}")
t = t.replace("/*CORE*/", sf((H.parent / "06-Simulasyon/lumistep_core.js").read_text(encoding="utf8"))).replace("/*MAIN*/", sf(out.read_text(encoding="utf8")))
f = H.parent / "06-Simulasyon" / "Lumistep-Simulasyon.html"; f.write_text(t, encoding="utf8"); print(f.name, round(f.stat().st_size / 1e6, 2), "MB")
