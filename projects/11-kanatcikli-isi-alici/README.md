# Plate-Fin Heat Sink — Fin Count & Thickness Optimisation with the Fan Operating Point
# Kanatçıklı Isı Alıcı — Fan Çalışma Noktasıyla Kanat Sayısı ve Kalınlık Optimizasyonu

![map](outputs/figures/01_tasarim_haritasi.png)

## English
60 × 60 × 30 mm extruded aluminium heat sink, ducted fan flow, 30 W source.
Teertstra composite Nusselt correlation, corrected-length fin efficiency, Muzychka–Yovanovich apparent friction, fan-curve operating point.

| Design | N × t | flow [L/s] | R [K/W] | mass [g] |
|---|---|---|---|---|
| Baseline | 12 × 1.5 mm | 6.43 | 0.616 | 126 |
| Optimum | 28 × 0.6 mm | 4.85 | 0.381 | 121 |
| Lightest at baseline R | 14 × 0.6 mm | 7.49 | 0.595 | 80 |

Thermal resistance −38.2 %; base temperature −7.0 °C. Same R as baseline at −37 % mass.
1D fin model verified against a 2D finite-volume cross-section (0.34 % difference). STEP/STL in `outputs/cad/`.

<!-- SOLIDWORKS -->
## SOLIDWORKS part & drawing / SOLIDWORKS parça ve teknik resim

**EN.** The STEP geometry is opened in SOLIDWORKS 2023 and saved as a native part (`.SLDPRT`, imported solid body)
with an A3 ISO drawing (`.SLDDRW`): first-angle projection (front, top, left) plus isometric view, title block,
overall dimensions and hole diameters. Each drawing is also exported as PDF.

**TR.** STEP geometrisi SOLIDWORKS 2023'te açılıp parça (`.SLDPRT`, içe aktarılmış katı gövde) olarak kaydedildi ve
A3 ISO teknik resmi (`.SLDDRW`) hazırlandı: birinci açı izdüşümü (ön, üst, sol) + izometrik görünüş, antet,
genel ölçüler ve delik çapları. Her resim PDF olarak da dışa aktarıldı.

![isi_alici teknik resim](outputs/solidworks/isi_alici_teknik_resim.png)

| Parça | Parça dosyası | Teknik resim | PDF | 3B görsel |
|---|---|---|---|---|
| `isi_alici` | [SLDPRT](outputs/solidworks/isi_alici.SLDPRT) | [SLDDRW](outputs/solidworks/isi_alici.SLDDRW) | [PDF](outputs/solidworks/isi_alici_teknik_resim.pdf) | [PNG](outputs/solidworks/isi_alici_3B.png) |
<!-- /SOLIDWORKS -->

## Türkçe
Optimum 28 kanat × 0,6 mm; ısıl direnç %38,2 düşük. Optimum kanat sayısı fan eğrisine bağlı.

```powershell
pip install numpy scipy matplotlib cadquery reportlab pytest
pytest -q tests; python run_all.py
```
