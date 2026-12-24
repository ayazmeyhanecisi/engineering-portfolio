"""Basınçlı kap: ASME VIII-1 cidar kalınlıkları, Lamé (kalın cidar) ↔ ince cidar, eksenel simetrik doğrusal elastik FEM (scikit-fem).

Eksenel simetri: koordinatlar (r, z); yer değiştirme (u_r, u_z); şekil değiştirme
ε_r = ∂u_r/∂r, ε_z = ∂u_z/∂z, ε_θ = u_r/r, γ_rz = ∂u_r/∂z + ∂u_z/∂r. Tüm integraller 2πr ağırlıklı (2π sadeleşir).
"""
from __future__ import annotations
import numpy as np

# ---------------------------------------------------------------- ASME VIII-1 (iç basınç, iç ölçüler)
def t_cyl(P, R, S, E=1.0):            # UG-27(c)(1) çevresel gerilme
    return P * R / (S * E - 0.6 * P)


def t_hemi(P, R, S, E=1.0):           # UG-32(f)
    return P * R / (2 * S * E - 0.2 * P)


def t_ellip21(P, D, S, E=1.0):        # UG-32(d) 2:1 elipsoidal
    return P * D / (2 * S * E - 0.2 * P)


def t_toris(P, L, S, E=1.0):          # UG-32(e) torisferik, L = taç yarıçapı (= D), r = 0,06L
    return 0.885 * P * L / (S * E - 0.1 * P)


# ---------------------------------------------------------------- analitik gerilmeler
def lame(P, Ri, Ro, r, closed=True):
    k = Ri**2 / (Ro**2 - Ri**2)
    sr = P * k * (1 - Ro**2 / r**2)
    st = P * k * (1 + Ro**2 / r**2)
    sz = P * k * np.ones_like(r) if closed else np.zeros_like(r)
    return sr, st, sz


def thin_hoop(P, Ri, t):
    return P * Ri / t


def von_mises(sr, st, sz, trz=0.0):
    return np.sqrt(0.5 * ((sr - st) ** 2 + (st - sz) ** 2 + (sz - sr) ** 2) + 3 * trz**2)


# ---------------------------------------------------------------- FEM
def solve_axisym(mesh, E_mod, nu, p_facets, P, fix_r_facets=None, fix_z_facets=None, traction_z=None):
    """mesh: skfem MeshTri (x[0] = r, x[1] = z). p_facets: iç basınç uygulanan kenar indeksleri.
    traction_z: (facets, değer) – eksenel çekme (Lamé testinde kapalı uç eşdeğeri)."""
    from skfem import Basis, FacetBasis, ElementVector, ElementTriP2, BilinearForm, LinearForm, asm, condense, solve

    e = ElementVector(ElementTriP2())
    basis = Basis(mesh, e, intorder=4)
    lam = E_mod * nu / ((1 + nu) * (1 - 2 * nu)); mu = E_mod / (2 * (1 + nu))

    def strain(u, r):
        return u.grad[0][0], u.grad[1][1], u[0] / r, u.grad[0][1] + u.grad[1][0]

    @BilinearForm
    def stiff(u, v, w):
        r = w.x[0]
        er, ez, et, g = strain(u, r)
        vr, vz, vt, vg = strain(v, r)
        tr_ = er + ez + et
        sr = lam * tr_ + 2 * mu * er; sz = lam * tr_ + 2 * mu * ez; st = lam * tr_ + 2 * mu * et; srz = mu * g
        return (sr * vr + sz * vz + st * vt + srz * vg) * r

    K = asm(stiff, basis)
    fb = FacetBasis(mesh, e, facets=p_facets, intorder=4)

    @LinearForm
    def press(v, w):
        r = w.x[0]
        return -P * (w.n[0] * v[0] + w.n[1] * v[1]) * r

    f = asm(press, fb)
    if traction_z is not None:
        fz = FacetBasis(mesh, e, facets=traction_z[0], intorder=4)
        tz = traction_z[1]

        @LinearForm
        def trac(v, w):
            return tz * v[1] * w.x[0]
        f = f + asm(trac, fz)
    D = []
    if fix_r_facets is not None:
        D.append(basis.get_dofs(fix_r_facets).all("u^1"))
    if fix_z_facets is not None:
        D.append(basis.get_dofs(fix_z_facets).all("u^2"))
    D = np.concatenate(D) if D else np.array([], int)
    u = solve(*condense(K, f, D=D))
    return basis, u, (lam, mu)


def stresses_at(basis, u, lm, pts_per_elem=True):
    """Quadratür noktalarında gerilmeler: (r, z, σr, σθ, σz, τrz) düz diziler."""
    lam, mu = lm
    uh = basis.interpolate(u)
    r = basis.mapping.F(basis.quadrature[0])[0]; z = basis.mapping.F(basis.quadrature[0])[1]
    er = uh.grad[0][0]; ez = uh.grad[1][1]; et = uh[0] / r; g = uh.grad[0][1] + uh.grad[1][0]
    tr_ = er + ez + et
    sr = lam * tr_ + 2 * mu * er; sz = lam * tr_ + 2 * mu * ez; st = lam * tr_ + 2 * mu * et; trz = mu * g
    return {"r": r.ravel(), "z": z.ravel(), "sr": sr.ravel(), "st": st.ravel(), "sz": sz.ravel(), "trz": trz.ravel(),
            "vm": von_mises(sr, st, sz, trz).ravel(), "elem": np.repeat(np.arange(r.shape[0]), r.shape[1])}


def nodal_stress_fields(basis, u, lm):
    """Gerilmeleri P2 skaler alana L2 izdüşümü (çizgi üzerinde örnekleme için)."""
    from skfem import Basis, ElementTriP2
    lam, mu = lm
    uh = basis.interpolate(u)
    r = basis.mapping.F(basis.quadrature[0])[0]
    er = uh.grad[0][0]; ez = uh.grad[1][1]; et = uh[0] / r; g = uh.grad[0][1] + uh.grad[1][0]
    tr_ = er + ez + et
    comp = {"sr": lam * tr_ + 2 * mu * er, "sz": lam * tr_ + 2 * mu * ez, "st": lam * tr_ + 2 * mu * et, "trz": mu * g}
    sb = Basis(basis.mesh, ElementTriP2(), intorder=basis.intorder if hasattr(basis, "intorder") else 4)
    return sb, {k: sb.project(np.asarray(v)) for k, v in comp.items()}


def linearize(sb, fields, p_in, p_out, n=41):
    """ASME VIII-2 Ek 5-A doğrusallaştırma: iç→dış çizgide membran ve membran+eğilme eşdeğer gerilmeleri (VM)."""
    xi, wq = np.polynomial.legendre.leggauss(n)
    s = (xi + 1) / 2; w = wq / 2
    pts = np.outer(p_in, 1 - s) + np.outer(p_out, s)
    P = sb.probes(pts)
    vals = {k: P @ v for k, v in fields.items()}
    m = {k: np.sum(w * v) for k, v in vals.items()}
    b = {k: 6 * np.sum(w * v * (0.5 - s)) for k, v in vals.items()}      # iç yüzeyde pozitif
    b["trz"] = 0.0
    vm_m = von_mises(m["sr"], m["st"], m["sz"], m["trz"])
    vm_in = von_mises(*(m[k] + b[k] for k in ("sr", "st", "sz", "trz")))
    vm_out = von_mises(*(m[k] - b[k] for k in ("sr", "st", "sz", "trz")))
    return float(vm_m), float(max(vm_in, vm_out))


def junction_mesh(Ri, tc, th, L_cyl, taper, h):
    """Silindir (z ≤ 0) + yarım küre (z ≥ 0), iç yüzeyler hizalı; silindir dış yüzeyinde 1:3 konik geçiş.
    Döner: skfem MeshTri ve kenar etiketleri için yardımcı fonksiyonlar."""
    import gmsh
    from skfem import MeshTri
    gmsh.initialize(); gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("j")
    g = gmsh.model.geo
    c = g.addPoint(0, 0, 0, h)
    p1 = g.addPoint(Ri, -L_cyl, 0, h * 4); p2 = g.addPoint(Ri + tc, -L_cyl, 0, h * 4)
    p3 = g.addPoint(Ri + tc, -taper, 0, h); p4 = g.addPoint(Ri + th, 0, 0, h)
    p5 = g.addPoint(0, Ri + th, 0, h * 3); p6 = g.addPoint(0, Ri, 0, h * 3); p7 = g.addPoint(Ri, 0, 0, h)
    l1 = g.addLine(p1, p2); l2 = g.addLine(p2, p3); l3 = g.addLine(p3, p4); a1 = g.addCircleArc(p4, c, p5)
    l4 = g.addLine(p5, p6); a2 = g.addCircleArc(p6, c, p7); l5 = g.addLine(p7, p1)
    cl = g.addCurveLoop([l1, l2, l3, a1, l4, a2, l5]); g.addPlaneSurface([cl])
    g.synchronize()
    # geçiş bölgesinde ince ağ
    fld = gmsh.model.mesh.field
    b = fld.add("Box"); fld.setNumber(b, "VIn", h / 3); fld.setNumber(b, "VOut", h * 4)
    fld.setNumber(b, "XMin", Ri - 1); fld.setNumber(b, "XMax", Ri + tc + 1); fld.setNumber(b, "YMin", -12 * tc); fld.setNumber(b, "YMax", 6 * tc)
    fld.setAsBackgroundMesh(b)
    gmsh.option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)
    gmsh.model.mesh.generate(2)
    tags, xyz, _ = gmsh.model.mesh.getNodes()
    et, ntags = gmsh.model.mesh.getElementsByType(2)
    gmsh.finalize()
    idx = {t: i for i, t in enumerate(tags)}
    P = xyz.reshape(-1, 3)[:, :2].T
    T = np.vectorize(idx.get)(ntags.reshape(-1, 3)).T
    used = np.unique(T)                                  # yay merkezi gibi elemansız düğümleri at
    remap = -np.ones(P.shape[1], int); remap[used] = np.arange(used.size)
    return MeshTri(np.ascontiguousarray(P[:, used]), np.ascontiguousarray(remap[T]))
