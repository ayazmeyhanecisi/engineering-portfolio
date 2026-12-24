"""Bağımsız 3D doğrusal-elastik FEM doğrulaması (gmsh ağ + scikit-fem P2 tetra + PARDISO).

Sınır şartları
- Kök bloğu alt yüzeyi (z=0, x<0) ankastre (gövde plakasına cıvatalı kabul).
- Tasarım itkisi F = n·T_max, 4 motor cıvata deliği yüzeyine +z yönünde düzgün yayılı yüzey yükü.
- Motor torku FEM'de yok; analitik model de karşılaştırma için Q=0 ile çalıştırılır.
Analitik modelden farklı olarak tabla esnek, kök bloğu esnek ve keskin köşeler gerçektir.
"""
from __future__ import annotations
import dataclasses
import math
import time
from pathlib import Path

import gmsh
import numpy as np
import pypardiso
from skfem import (MeshTet, ElementTetP2, ElementTetP1, ElementVector, Basis, FacetBasis,
                   asm, LinearForm, condense)
from skfem.models.elasticity import linear_elasticity, lame_parameters

from beam_model import evaluate, section, profile
from params import GEOM, LOADS


def mesh_step(step_path: Path, h: float) -> MeshTet:
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.occ.importShapes(str(step_path))
    gmsh.model.occ.synchronize()
    gmsh.option.setNumber("Mesh.MeshSizeMax", h)
    gmsh.option.setNumber("Mesh.MeshSizeMin", h / 3)
    gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 12)
    gmsh.model.mesh.generate(3)
    tags, coords, _ = gmsh.model.mesh.getNodes()
    etypes, _, enodes = gmsh.model.mesh.getElements(dim=3)
    gmsh.finalize()
    pts = coords.reshape(-1, 3)
    idx = -np.ones(int(tags.max()) + 1, int)
    idx[tags.astype(int)] = np.arange(len(tags))
    tet = np.vstack([idx[n.astype(int)].reshape(-1, 4) for et, n in zip(etypes, enodes) if et == 4])
    used = np.unique(tet)
    remap = -np.ones(len(pts), int)
    remap[used] = np.arange(len(used))
    return MeshTet(pts[used].T.copy(), remap[tet].T.copy())


def solve(step_path: Path, x, mat, h: float, motor_bolt_xy, t_pad, want_field=False, extra_probes=None):
    t0 = time.time()
    w, t, b, hr, tp = x
    H = t + hr
    mesh = mesh_step(step_path, h)
    e = ElementVector(ElementTetP2())
    basis = Basis(mesh, e)
    lam, mu = lame_parameters(mat.E, mat.nu)
    K = asm(linear_elasticity(lam, mu), basis)

    F = LOADS.n * LOADS.T_max
    r_b = GEOM.d_bolt / 2
    centers = np.array(motor_bolt_xy)

    def on_bolt_walls(X):
        d = np.min(np.hypot(X[0][..., None] - centers[:, 0], X[1][..., None] - centers[:, 1]), axis=-1)
        return (np.abs(d - r_b) < 0.15) & (X[2] < t_pad + 1e-6)

    load_f = mesh.facets_satisfying(on_bolt_walls, boundaries_only=True)
    fixed_f = mesh.facets_satisfying(lambda X: (X[2] < 1e-6) & (X[0] < 1e-6), boundaries_only=True)
    fb = FacetBasis(mesh, e, facets=load_f)
    area = float(asm(LinearForm(lambda v, wv: v), FacetBasis(mesh, ElementTetP1(), facets=load_f)).sum())
    traction = F / area
    f = asm(LinearForm(lambda v, wv: traction * v[2]), fb)
    D = basis.get_dofs(fixed_f).all()

    Kc, fc, _, I = condense(K, f, D=D)
    Kc = Kc.tocsr()
    uI = pypardiso.spsolve(Kc, fc)          # doğrudan seyrek çözücü (Intel MKL PARDISO)
    rel_residual = float(np.linalg.norm(Kc @ uI - fc) / np.linalg.norm(fc))
    u = np.zeros(basis.N); u[I] = uI
    reaction_z = float((K @ u - f)[D][np.isin(D, basis.nodal_dofs[2]) | np.isin(D, basis.edge_dofs[2])].sum())

    # Ölçümler
    (ux, bx), (uy, by), (uz, bz) = basis.split(u)
    L = GEOM.L
    # Motor 4 cıvatası üzerinde rijit oturur: cıvata deliklerinin hemen dışındaki 4 noktadan düzlem uydur
    rr = r_b + 0.8
    P = []
    for cx, cy in centers:
        d = np.hypot(cx - L, cy)
        P.append([cx + (cx - L) / d * rr, cy + cy / d * rr, t_pad])
    P = np.array(P).T
    uz_p = bz.probes(P) @ uz
    Afit = np.c_[np.ones(4), P[0] - L, P[1]]
    c0, cx_, cy_ = np.linalg.lstsq(Afit, uz_p, rcond=None)[0]
    tilt = math.degrees(math.atan(cx_))                 # kol ekseni boyunca (pitch) eğilme
    tilt_mag = math.degrees(math.atan(math.hypot(cx_, cy_)))
    delta_center = float(c0)

    sb = Basis(mesh, ElementTetP2())
    g = {}
    for name, (comp, j) in {"exx": (ux, 0), "eyy": (uy, 1), "ezz": (uz, 2)}.items():
        g[name] = sb.project(sb.interpolate(comp).grad[j])
    xm = (L - GEOM.D_pad / 2) / 2
    eps = 0.05
    Q = np.array([[xm, xm], [0.0, 0.0], [eps, H - eps]])
    Pq = sb.probes(Q)
    exx, eyy, ezz = (Pq @ g[k] for k in ("exx", "eyy", "ezz"))
    sxx = lam * (exx + eyy + ezz) + 2 * mu * exx  # [alt flanş, kanat üstü]

    # Tüm hacimde von Mises (kuadratür noktaları)
    G = [[basis.split_bases()[i].interpolate(c).grad[j] for j in range(3)] for i, c in enumerate((ux, uy, uz))]
    Ge = np.array([[G[i][j] for j in range(3)] for i in range(3)])  # (3,3,nel,nqp)
    E_ = 0.5 * (Ge + Ge.transpose(1, 0, 2, 3))
    tr = E_[0, 0] + E_[1, 1] + E_[2, 2]
    S = 2 * mu * E_
    for i in range(3):
        S[i, i] += lam * tr
    vm = np.sqrt(0.5 * ((S[0, 0] - S[1, 1]) ** 2 + (S[1, 1] - S[2, 2]) ** 2 + (S[2, 2] - S[0, 0]) ** 2)
                 + 3 * (S[0, 1] ** 2 + S[1, 2] ** 2 + S[0, 2] ** 2))
    qpx = basis.mapping.F(basis.X)[0]  # kuadratür x koordinatları
    out = {
        "h_mm": h, "n_elements": int(mesh.nelements), "n_dofs": int(basis.N),
        "load_area_mm2": area, "reaction_z_N": reaction_z, "F_N": F,
        "rel_residual": rel_residual, "solve_time_s": round(time.time() - t0, 1),
        "tilt_deg": tilt, "tilt_mag_deg": tilt_mag, "delta_motor_mm": delta_center,
        "sigma_xx_mid_bottom_MPa": float(sxx[0]), "sigma_xx_mid_top_MPa": float(sxx[1]),
        "vm_max_MPa": float(vm.max()),
        "vm_max_beam_x_gt_5mm_MPa": float(vm[qpx > 5.0].max()),
        "x_of_vm_max_mm": float(qpx.flat[np.argmax(vm)]),
    }
    if extra_probes is not None:
        out["extra_uz"] = (bz.probes(np.asarray(extra_probes, float)) @ uz).tolist()
    if want_field:
        p1 = Basis(mesh, ElementTetP1(), quadrature=basis.quadrature)
        vm_nodal = p1.project(vm)
        uxyz = np.vstack([sbx.probes(mesh.p) @ comp for comp, sbx in ((ux, bx), (uy, by), (uz, bz))])
        out["_field"] = {"mesh": mesh, "vm_nodal": vm_nodal, "u_nodal": uxyz}
    return out


def analytic_noQ(x, mat, cal=None):
    loads0 = dataclasses.replace(LOADS, Q_max=0.0)
    r = evaluate(x, mat, loads=loads0, cal=cal)
    w, t, b, hr, tp = x
    F = LOADS.n * LOADS.T_max
    xm = (GEOM.L - GEOM.D_pad / 2) / 2
    tf, hh = profile(np.array([xm]), t, hr, tp)
    s = section(w, float(tf[0]), b, float(hh[0]))
    M = F * (GEOM.L - xm)
    r["sigma_xx_mid_bottom_MPa"] = M * s.ybar / s.Iy
    r["sigma_xx_mid_top_MPa"] = -M * (s.H - s.ybar) / s.Iy
    return r
