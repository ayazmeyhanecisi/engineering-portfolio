# Cam–Follower Mechanism — Motion-Law Selection, Cam Size & Jump Analysis
# Kam–İzleyici Mekanizması — Hareket Yasası, Kam Boyutu ve Sıçrama Analizi

![profile](outputs/figures/02_kam_profili.png)

## English
Disk cam with translating roller follower (25 mm lift, rise–dwell–return–dwell, 300 rpm). Four motion laws compared
(SVAJ), smallest base circle found under pressure angle ≤ 30° and curvature limits, spring sized against follower jump,
profile exported as STEP/STL/CSV.

| Law | |a|max [m/s²] | jerk | min R_b [mm] | jump rpm* |
|---|---|---|---|---|
| Basit harmonik | 27.8 | infinite | 20.5 | 882 |
| Sikloidal | 35.3 | 3,331 | 22.5 | 747 |
| 3-4-5 polinom | 32.5 | 5,063 | 20.5 | 789 |
| 4-5-6-7 polinom | 42.3 | 4,430 | 26.5 | 681 |

*same spring, k = 2.00 N/mm. Selected: **cycloidal**, R_b = 22.5 mm.

<!-- SOLIDWORKS -->
## SOLIDWORKS part & drawing / SOLIDWORKS parça ve teknik resim

**EN.** The STEP geometry is opened in SOLIDWORKS 2023 and saved as a native part (`.SLDPRT`, imported solid body)
with an A3 ISO drawing (`.SLDDRW`): first-angle projection (front, top, left) plus isometric view, title block,
overall dimensions and hole diameters. Each drawing is also exported as PDF.

**TR.** STEP geometrisi SOLIDWORKS 2023'te açılıp parça (`.SLDPRT`, içe aktarılmış katı gövde) olarak kaydedildi ve
A3 ISO teknik resmi (`.SLDDRW`) hazırlandı: birinci açı izdüşümü (ön, üst, sol) + izometrik görünüş, antet,
genel ölçüler ve delik çapları. Her resim PDF olarak da dışa aktarıldı.

![kam teknik resim](outputs/solidworks/kam_teknik_resim.png)

| Parça | Parça dosyası | Teknik resim | PDF | 3B görsel |
|---|---|---|---|---|
| `kam` | [SLDPRT](outputs/solidworks/kam.SLDPRT) | [SLDDRW](outputs/solidworks/kam.SLDDRW) | [PDF](outputs/solidworks/kam_teknik_resim.pdf) | [PNG](outputs/solidworks/kam_3B.png) |
<!-- /SOLIDWORKS -->

## Türkçe
Seçilen sikloidal kam: R_b = 22,5 mm, sıçrama devri 747 dev/dk (çalışma 300). Simetrik programda eksen kaçıklığı fayda sağlamadı.

```powershell
pip install numpy scipy matplotlib cadquery reportlab pytest
pytest -q tests; python run_all.py
```
