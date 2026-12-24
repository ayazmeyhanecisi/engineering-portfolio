"""Evolvent profilli düz dişli 3D modeli (CadQuery) → STEP/STL. Profil: evolvent yanak + kök dairesi, standart 20° tam derinlik."""
from __future__ import annotations
import math
from pathlib import Path

import numpy as np


def involute_profile(m, z, phi_deg=20.0, n_inv=12):
    phi = math.radians(phi_deg)
    rp = m * z / 2; rb = rp * math.cos(phi); ra = rp + m; rf = max(rp - 1.25 * m, 0.5 * rb)
    inv = lambda a: math.tan(a) - a
    # diş kalınlığı açısı (taban dairesinde yarım açı)
    half_tooth = math.pi / (2 * z) + inv(phi)
    pts = []
    r_start = max(rb, rf)
    for k in range(z):
        c = 2 * math.pi * k / z
        flank = []
        for r in np.linspace(r_start, ra, n_inv):
            a = math.acos(min(rb / r, 1.0)); th = inv(a)
            flank.append((r, half_tooth - th))
        right = [(r * math.cos(c - t), r * math.sin(c - t)) for r, t in flank]
        left = [(r * math.cos(c + t), r * math.sin(c + t)) for r, t in reversed(flank)]
        # kök: diş boşluğunun ortası kök dairesi üzerinde
        pts.append((rf * math.cos(c - math.pi / z), rf * math.sin(c - math.pi / z)))
        if r_start > rf:
            pts.append((rf * math.cos(c - half_tooth), rf * math.sin(c - half_tooth)))
        pts += right + left
        if r_start > rf:
            pts.append((rf * math.cos(c + half_tooth), rf * math.sin(c + half_tooth)))
    return pts


def build(m, z, F, bore, out_dir: Path, name: str):
    import cadquery as cq
    pts = involute_profile(m, z)
    gear = cq.Workplane("XY").polyline(pts).close().extrude(F)
    gear = gear.faces(">Z").workplane().hole(bore)
    out_dir.mkdir(parents=True, exist_ok=True)
    step = out_dir / f"{name}.step"; stl = out_dir / f"{name}.stl"
    cq.exporters.export(gear, str(step)); cq.exporters.export(gear, str(stl), tolerance=0.02, angularTolerance=0.2)
    return {"step": step, "stl": stl, "volume_mm3": gear.val().Volume()}
