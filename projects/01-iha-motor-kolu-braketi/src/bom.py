"""Excel BOM + tasarım özeti (openpyxl, formüllü). Fiyatlar kullanıcı girdisidir (sarı hücreler)."""
from __future__ import annotations
import bisect
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

ISO4762_M3 = [4, 5, 6, 8, 10, 12, 14, 16, 20, 25, 30, 35, 40]
# ISO 4762 M3 cıvata yaklaşık kütleleri yerine geometriden hesap: baş Ø5.5×3 + gövde Ø3 çelik
RHO_STEEL = 7.85e-6


def bolt_mass_g(L):
    import math
    head = math.pi * 5.5**2 / 4 * 3.0 - math.pi * 2.5**2 / 4 * 1.3  # altıgen yuva çıkarılmış
    shank = math.pi * 2.6**2 / 4 * L  # diş kök/ortalama çapı ~2.6
    return (head + shank) * RHO_STEEL * 1e3


def pick_len(required):
    i = bisect.bisect_left(ISO4762_M3, required)
    return ISO4762_M3[min(i, len(ISO4762_M3) - 1)]


HDR = Font(bold=True, color="FFFFFF")
HFILL = PatternFill("solid", fgColor="1757AC")
INPUT = PatternFill("solid", fgColor="FFF2CC")
THIN = Border(*(Side(style="thin", color="BFBFBF"),) * 4)


def _header(ws, row, cols):
    for j, c in enumerate(cols, 1):
        cell = ws.cell(row=row, column=j, value=c)
        cell.font, cell.fill, cell.alignment = HDR, HFILL, Alignment(horizontal="center", vertical="center", wrap_text=True)


def build_bom(results: dict, params: dict, path: Path, motor_thread_engagement=4.0, frame_plate=3.0):
    wb = Workbook()
    for idx, (key, r) in enumerate(results.items()):
        ws = wb.active if idx == 0 else wb.create_sheet()
        ws.title = f"BOM-{key}"
        T = r["T"]
        x = T["x"]
        tpe = max(x["tp"], x["t"])
        H = x["t"] + x["h"]
        L_motor = pick_len(tpe + motor_thread_engagement)
        L_root = pick_len(H + frame_plate + 2.4 + 1.0)  # blok + gövde plakası + M3 nyloc somun + taşma
        ws["A1"] = f"Malzeme Listesi – İHA Motor Kolu Braketi ({r['name']}) – 1 kol"
        ws["A1"].font = Font(bold=True, size=13)
        ws["A2"] = "Sarı hücreler girdi: birim fiyatı kendi tedarikçine göre yaz; toplamlar formülle hesaplanır."
        cols = ["No", "Parça", "Standart / Malzeme", "Üretim", "Adet", "Birim kütle [g]", "Toplam kütle [g]",
                "Birim fiyat [TL]", "Toplam [TL]", "Not"]
        _header(ws, 4, cols)
        rows = [
            ("Motor kolu braketi", r["name"], r["process"], 1, round(T["mass_g"], 2),
             f"STEP/STL: outputs/cad/braket_{key}_T.step – ölçüler: w={x['w']} t={x['t']} b={x['b']} h={x['h']} tp={x['tp']} mm"),
            (f"Motor cıvatası M3×{L_motor}", "ISO 4762 (imbus), 12.9 çelik", "Satın alma", 4, round(bolt_mass_g(L_motor), 2),
             f"Tabla {tpe:.1f} mm + motora {motor_thread_engagement:.0f} mm diş"),
            (f"Gövde cıvatası M3×{L_root}", "ISO 4762 (imbus), 12.9 çelik", "Satın alma", 2, round(bolt_mass_g(L_root), 2),
             f"Kök bloğu {H:.1f} mm + gövde plakası {frame_plate:.0f} mm + somun"),
            ("M3 kilitli somun", "ISO 10511 (nyloc)", "Satın alma", 2, 0.5, "Kütle yaklaşık"),
            ("Motor (referans)", "2207 sınıfı fırçasız motor + pervane", "Satın alma", 1, params["loads"]["m_motor"] * 1e3,
             "Yük hesabındaki kütle; bu kalemin fiyatı opsiyonel"),
        ]
        for i, (name, std, proc, qty, mg, note) in enumerate(rows, 1):
            rr = 4 + i
            vals = [i, name, std, proc, qty, mg, f"=E{rr}*F{rr}", None, f"=E{rr}*H{rr}", note]
            for j, v in enumerate(vals, 1):
                c = ws.cell(row=rr, column=j, value=v); c.border = THIN
            ws.cell(row=rr, column=8).fill = INPUT
        last = 4 + len(rows)
        ws.cell(row=last + 1, column=6, value="TOPLAM").font = Font(bold=True)
        ws.cell(row=last + 1, column=7, value=f"=SUM(G5:G{last})").font = Font(bold=True)
        ws.cell(row=last + 1, column=9, value=f"=SUM(I5:I{last})").font = Font(bold=True)
        ws.cell(row=last + 2, column=6, value="4 kollu İHA").font = Font(bold=True)
        ws.cell(row=last + 2, column=7, value=f"=4*G{last + 1}")
        ws.cell(row=last + 2, column=9, value=f"=4*I{last + 1}")
        for j, wdt in enumerate([5, 26, 30, 14, 7, 14, 15, 15, 13, 60], 1):
            ws.column_dimensions[get_column_letter(j)].width = wdt

    ws = wb.create_sheet("Tasarim-Ozeti")
    _header(ws, 1, ["Malzeme", "Kesit", "w", "t", "b", "h", "tp", "Kütle [g]", "FEM eğilme [°]",
                    "FEM f1 [Hz]", "FEM σ [MPa]", "σ emniyetli [MPa]", "Akma emniyeti", "Kütle azalması [%]"])
    row = 2
    for key, r in results.items():
        for kind, lab in (("T", "T kesit (optimize)"), ("rect", "Dolu dikdörtgen")):
            d = r[kind]; x = d["x"]; a = d["fem_acceptance"]
            vals = [r["name"], lab, x["w"], x["t"], x["b"], x["h"], x["tp"], round(d["mass_g"], 2),
                    round(a["tilt_deg"], 3), round(a["f1_Hz"], 1), round(a["sigma_MPa"], 2),
                    round(a["sigma_allow_MPa"], 1), round(a["SF_yield"], 2),
                    round(r["reduction_pct"], 1) if kind == "T" else None]
            for j, v in enumerate(vals, 1):
                ws.cell(row=row, column=j, value=v).border = THIN
            row += 1
    for j in range(1, 15):
        ws.column_dimensions[get_column_letter(j)].width = 14
    ws.column_dimensions["A"].width = 20; ws.column_dimensions["B"].width = 20

    ws = wb.create_sheet("Varsayimlar")
    _header(ws, 1, ["Parametre", "Değer", "Açıklama"])
    L = params["loads"]; R = params["requirements"]; G = params["geometry"]
    items = [("Maks. itki T_max [N]", L["T_max"], "Varsayım – motor/pervane test tablonla güncelle"),
             ("Reaksiyon torku [N·mm]", L["Q_max"], "Varsayım"),
             ("Yük katsayısı n", L["n"], "Manevra/titreşim/sert iniş"),
             ("Akma emniyet katsayısı", L["SF"], ""), ("Burkulma emniyeti", L["SF_buckling"], ""),
             ("Maks. motor eğilmesi [°]", R["tilt_max_deg"], "Tasarım yükünde"),
             ("Min. doğal frekans [Hz]", R["f1_min"], "Tasarım şartı"),
             ("Kol boyu L [mm]", G["L"], "Kök yüzeyi → motor merkezi")]
    for i, (a, b_, c) in enumerate(items, 2):
        for j, v in enumerate((a, b_, c), 1):
            ws.cell(row=i, column=j, value=v).border = THIN
    ws.column_dimensions["A"].width = 30; ws.column_dimensions["B"].width = 10; ws.column_dimensions["C"].width = 50
    wb.save(path)
    return path
