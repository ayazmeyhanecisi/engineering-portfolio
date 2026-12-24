# Spur Gear Stage — AGMA Strength Check & Mass Optimisation
# Düz Dişli Kademesi — AGMA Dayanım Hesabı ve Kütle Optimizasyonu

![pareto](outputs/figures/01_pareto.png)

## English
5 kW, 1450 rpm, 4:1 single spur stage. Exhaustive discrete search over standard modules, pinion
teeth 17–30, face width 6–16·m and four steel hardnesses (6160 designs) with AGMA-style bending (Lewis Y) and contact
stress, Kv, Km, life factors. Constraints S_F ≥ 1.5, S_H ≥ 1.2.

| Design | Geometry | HB | Mass |
|---|---|---|---|
| Handbook reference | m = 4;0 mm; z = 20/80; F = 40;0 mm | 200 | 26.83 kg |
| Optimum, same steel | m = 3;0 mm; z = 26/104; F = 27;0 mm | 200 | 17.22 kg (−36 %) |
| Optimum, best steel | m = 2;5 mm; z = 22/88; F = 22;5 mm | 350 | 7.13 kg (−73 %) |

Contact (pitting) governs. Involute pinion/gear exported as STEP/STL (`outputs/cad/`). Tests check the AGMA contact equation
against an independent Hertz cylinder solution.

<!-- SOLIDWORKS -->
## SOLIDWORKS part & drawing / SOLIDWORKS parça ve teknik resim

**EN.** The STEP geometry is opened in SOLIDWORKS 2023 and saved as a native part (`.SLDPRT`, imported solid body)
with an A3 ISO drawing (`.SLDDRW`): first-angle projection (front, top, left) plus isometric view, title block,
overall dimensions and hole diameters. Each drawing is also exported as PDF.

**TR.** STEP geometrisi SOLIDWORKS 2023'te açılıp parça (`.SLDPRT`, içe aktarılmış katı gövde) olarak kaydedildi ve
A3 ISO teknik resmi (`.SLDDRW`) hazırlandı: birinci açı izdüşümü (ön, üst, sol) + izometrik görünüş, antet,
genel ölçüler ve delik çapları. Her resim PDF olarak da dışa aktarıldı.

![pinyon teknik resim](outputs/solidworks/pinyon_teknik_resim.png)

| Parça | Parça dosyası | Teknik resim | PDF | 3B görsel |
|---|---|---|---|---|
| `disli` | [SLDPRT](outputs/solidworks/disli.SLDPRT) | [SLDDRW](outputs/solidworks/disli.SLDDRW) | [PDF](outputs/solidworks/disli_teknik_resim.pdf) | [PNG](outputs/solidworks/disli_3B.png) |
| `pinyon` | [SLDPRT](outputs/solidworks/pinyon.SLDPRT) | [SLDDRW](outputs/solidworks/pinyon.SLDDRW) | [PDF](outputs/solidworks/pinyon_teknik_resim.pdf) | [PNG](outputs/solidworks/pinyon_3B.png) |
<!-- /SOLIDWORKS -->

## Türkçe
Aynı malzemede yalnızca geometri optimizasyonu kütleyi %36, daha sert çelikle birlikte %73 azaltıyor. Belirleyici şart yüzey basıncı.

```powershell
pip install numpy matplotlib cadquery reportlab pytest
pytest -q tests; python run_all.py
```
Simplifications: Lewis Y instead of AGMA J, K_s = K_B = 1, solid-disc mass. Preliminary design only.
