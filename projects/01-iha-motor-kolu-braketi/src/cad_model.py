"""CadQuery ile parametrik motor kolu braketi → STEP + STL.

Koordinatlar: x kol ekseni (x=0 kök yüzeyi, x=L motor merkezi), y yanal, z yukarı (itki yönü).
Kök bloğu x∈[-L_root,0] alt yüzeyinden (z=0) gövde plakasına 2×M3 ile cıvatalanır.
"""
from __future__ import annotations
import math
from pathlib import Path

import cadquery as cq

from beam_model import geometry_marks, t_pad_eff
from params import GEOM


def build(w, t, b, h, tp, g=GEOM):
    H = t + h
    tpe = t_pad_eff(t, tp)
    w_root = max(w, g.w_root_min)

    body = (cq.Workplane("XY").box(g.L_root, w_root, H, centered=(False, True, False))
            .translate((-g.L_root, 0, 0)))
    mk = geometry_marks(t, h, tp, g)
    fl = [(0, 0), (g.L, 0), (g.L, tpe)]
    fl += [(mk["Lb"], tpe), (mk["flange_ramp_start"], t)] if tpe > t + 1e-9 else []
    fl += [(0, t)]
    body = body.union(cq.Workplane("XZ").polyline(fl).close().extrude(w / 2, both=True))
    if h > 0:
        x_end, x1 = mk["rib_end"], mk["rib_taper_start"]
        prof = [(0, t), (x_end, t), (x_end, tpe), (x1, t + h), (0, t + h)]
        rib = cq.Workplane("XZ").polyline(prof).close().extrude(b / 2, both=True)
        body = body.union(rib)
    body = body.union(cq.Workplane("XY").center(g.L, 0).circle(g.D_pad / 2).extrude(tpe))

    pts = []
    for d, ang in ((g.motor_bolt_a, 45), (g.motor_bolt_b, 135)):
        r = d / 2
        for s in (1, -1):
            pts.append((g.L + s * r * math.cos(math.radians(ang)), s * r * math.sin(math.radians(ang))))
    cut_h = H + 10
    tool = (cq.Workplane("XY").pushPoints(pts).circle(g.d_bolt / 2).extrude(cut_h)
            .union(cq.Workplane("XY").center(g.L, 0).circle(g.d_shaft / 2).extrude(cut_h)))
    xr = -g.L_root / 2
    root_pts = [(xr - g.root_bolt_pitch / 2, 0), (xr + g.root_bolt_pitch / 2, 0)]
    tool = tool.union(cq.Workplane("XY").pushPoints(root_pts).circle(g.d_bolt / 2).extrude(cut_h))
    body = body.cut(tool.translate((0, 0, -5)))
    return body, {"motor_bolt_xy": pts, "root_bolt_xy": root_pts, "t_pad": tpe}


def export(body, stem: Path):
    stem.parent.mkdir(parents=True, exist_ok=True)
    cq.exporters.export(body, str(stem.with_suffix(".step")))
    cq.exporters.export(body, str(stem.with_suffix(".stl")), tolerance=0.02, angularTolerance=0.1)
    return body.val().Volume()
