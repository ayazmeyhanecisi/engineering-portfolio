"""STEP -> SOLIDWORKS part (.SLDPRT), A3 ISO drawing (.SLDDRW), drawing PDF and isometric PNG.

Usage: python sw_export.py <step> <out_dir> "<title>" ["<material>"]
Needs SOLIDWORKS (tested with 2023, Turkish UI) and pywin32.

Drawing: A3 landscape ISO sheet format with title block, first-angle projection
(front, top below it, left view to its right) plus an isometric view, overall
dimensions and the diameters of full circular holes.
Models are Z-up, so the drawing's front view is SOLIDWORKS' "Bottom" view
(X to the right, Z up) and the other views are projected from it.
"""
import datetime
import os
import sys
import time
import types

import pythoncom
import win32com.client
from win32com.client import VARIANT

SW_DATA = r"C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2023"
TEMPLATE = SW_DATA + r"\templates\Teknik Resim.DRWDOT"
SHEET_FORMAT = SW_DATA + r"\lang\turkish\sheetformat\a3 - iso.slddrt"
W, H = 0.420, 0.297  # A3 landscape [m]
NOTHING = VARIANT(pythoncom.VT_DISPATCH, None)
EDGE, VERTEX = 1, 2  # swViewEntityType_e
AUTHOR = "B. Kanayran"


def ref_int():
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)


def call(obj, name, *args):
    """Late-bound COM: argument-less methods sometimes come back as properties."""
    m = getattr(obj, name)
    return m(*args) if isinstance(m, types.MethodType) else m


def save_as(doc, path):
    e, w = ref_int(), ref_int()
    if not doc.Extension.SaveAs(path, 0, 1, NOTHING, e, w):
        raise RuntimeError(f"save failed: {path} (err {e.value})")


def pick_scale(dx, dy, dz):
    """Largest ISO 5455 scale where front+left fit side by side and front+top stacked."""
    for s in (5, 2, 1, 0.5, 0.4, 0.2, 0.1, 0.05):
        if (dx + dy) * s <= 0.20 and (dz + dy) * s <= 0.19:
            return s
    return 0.02


def vertices(view):
    out = []
    for v in view.GetVisibleEntities2(NOTHING, VERTEX) or []:
        out.append((call(v, "GetPoint"), v))
    return out


def dim_between(drw, view, a, b, horizontal, x, y):
    drw.ClearSelection2(True)
    view.SelectEntity(a, False)
    view.SelectEntity(b, True)
    if horizontal:
        drw.AddHorizontalDimension2(x, y, 0)
    else:
        drw.AddVerticalDimension2(x, y, 0)
    drw.ClearSelection2(True)


def overall_dims(drw, view, h_axis, v_axis, span):
    """Dimension the extreme visible vertices along model axes h_axis / v_axis,
    only where they really span the part (round ends have no extreme vertex)."""
    pts = vertices(view)
    if len(pts) < 2:
        return
    x0, y0, x1, y1 = call(view, "GetOutline")
    if h_axis is not None:
        lo = min(pts, key=lambda q: q[0][h_axis])
        hi = max(pts, key=lambda q: q[0][h_axis])
        if abs(hi[0][h_axis] - lo[0][h_axis] - span[h_axis]) < 5e-5:
            dim_between(drw, view, lo[1], hi[1], True, (x0 + x1) / 2, y1 + 0.012)
    if v_axis is not None:
        lo = min(pts, key=lambda q: q[0][v_axis])
        hi = max(pts, key=lambda q: q[0][v_axis])
        if abs(hi[0][v_axis] - lo[0][v_axis] - span[v_axis]) < 5e-5:
            dim_between(drw, view, lo[1], hi[1], False, x0 - 0.012, (y0 + y1) / 2)


def hole_dims(drw, view, max_count=3):
    """Diameter of full circles (holes, bores): one per distinct radius."""
    seen = []
    x0, y0, x1, y1 = call(view, "GetOutline")
    for e in view.GetVisibleEntities2(NOTHING, EDGE) or []:
        curve = call(e, "GetCurve")
        if not call(curve, "IsCircle"):
            continue
        sv, ev = call(e, "GetStartVertex"), call(e, "GetEndVertex")
        if sv is not None and ev is not None:  # imported circles carry one seam vertex
            p, q = call(sv, "GetPoint"), call(ev, "GetPoint")
            if max(abs(p[i] - q[i]) for i in range(3)) > 1e-7:
                continue  # an arc, not a full hole
        r = round(call(curve, "CircleParams")[6], 6)
        if any(abs(r - s) < 1e-5 for s in seen):
            continue
        seen.append(r)
        drw.ClearSelection2(True)
        view.SelectEntity(e, False)
        drw.AddDiameterDimension2(x1 + 0.01, y1 - 0.012 * len(seen), 0)
        drw.ClearSelection2(True)
        if len(seen) >= max_count:
            break


def export(step, out_dir, title, material=""):
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(step))[0]
    sw = win32com.client.Dispatch("SldWorks.Application")
    sw.Visible = True
    sw.CloseAllDocuments(True)

    err = ref_int()
    part = sw.LoadFile4(step, "r", sw.GetImportFileData(step), err)
    if part is None:
        raise RuntimeError(f"import failed ({err.value})")
    for _ in range(120):  # wait until the imported body is there
        box = call(part, "GetPartBox", True)
        if box:
            break
        time.sleep(1)
    dx, dy, dz = (abs(box[i + 3] - box[i]) for i in range(3))  # [m]

    props = part.Extension.CustomPropertyManager("")
    props.Add3("Description", 30, title, 2)
    if material:
        props.Add3("Material", 30, material, 2)
    prt = os.path.join(out_dir, base + ".SLDPRT")
    save_as(part, prt)

    part.ShowNamedView2("", 7)  # isometric, language independent
    part.ViewZoomtofit2()
    save_as(part, os.path.join(out_dir, base + "_3B.png"))
    names = call(part, "GetModelViewNames")  # localized: [normal, front, back, left, right, top, bottom, iso, ...]

    drw = sw.NewDocument(TEMPLATE, 8, W, H)
    if drw is None:
        raise RuntimeError("new drawing failed")
    s = pick_scale(dx, dy, dz)
    num, den = (s, 1) if s >= 1 else (1, round(1 / s, 1))  # 1:2.5 must stay 2.5
    sheet = call(drw, "GetCurrentSheet")
    drw.SetupSheet5(call(sheet, "GetName"), 8, 12, num, den, True, SHEET_FORMAT, W, H, "Varsayılan", True)

    g = 0.035  # gap between views, room for dimensions
    fx = 0.055 + dx * s / 2
    fy = 0.262 - dz * s / 2
    front = drw.CreateDrawViewFromModelView3(prt, names[6], fx, fy, 0)
    front.ScaleDecimal = s  # projected views follow their parent
    fname = call(front, "GetName2")
    drw.Extension.SelectByID2(fname, "DRAWINGVIEW", 0, 0, 0, False, 0, NOTHING, 0)
    top = drw.CreateUnfoldedViewAt3(fx, fy - (dz + dy) * s / 2 - g, 0, False)
    drw.Extension.SelectByID2(fname, "DRAWINGVIEW", 0, 0, 0, False, 0, NOTHING, 0)
    left = drw.CreateUnfoldedViewAt3(fx + (dx + dy) * s / 2 + g, fy, 0, False)
    iso = drw.CreateDrawViewFromModelView3(prt, names[7], 0.335, 0.185, 0)
    iso.ScaleDecimal = s
    drw.ClearSelection2(True)

    span = (dx, dy, dz)
    overall_dims(drw, front, 0, 2, span)    # width X, height Z
    overall_dims(drw, left, 1, None, span)  # depth Y
    mm = lambda v: f"{v * 1000:.1f}".replace(".", ",").replace(",0", "")
    drw.CreateText2(f"GENEL ÖLÇÜLER: {mm(dx)} x {mm(dy)} x {mm(dz)} mm", 0.03, 0.025, 0, 0.0035, 0)
    if top is not None:
        hole_dims(drw, top)

    dprops = drw.Extension.CustomPropertyManager("")
    dprops.Add3("DrawnBy", 30, AUTHOR, 2)
    dprops.Add3("DrawnDate", 30, datetime.date.today().strftime("%d.%m.%Y"), 2)
    drw.ForceRebuild3(False)
    drw.ViewZoomtofit2()

    save_as(drw, os.path.join(out_dir, base + ".SLDDRW"))
    save_as(drw, os.path.join(out_dir, base + "_teknik_resim.pdf"))
    sw.CloseAllDocuments(True)
    print(f"OK {base} box_mm={dx*1000:.1f}x{dy*1000:.1f}x{dz*1000:.1f} scale={num}:{den}")


if __name__ == "__main__":
    export(os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3],
           sys.argv[4] if len(sys.argv) > 4 else "")
