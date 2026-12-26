# Thruster Mount for a Small Boat (Blue Robotics T200)
# Motor Tutucu: T200 İticiyi Tekne Gövdesine Bağlayan Tutucu

![montaj](gorseller/montaj_iso.jpg)

## Türkçe
Her iki yanda bir T200 iticiyi tekne gövdesine bağlayan tutucu. Bir tarafta iki kelepçe, bir boru ve bir itici adaptörü var. SOLIDWORKS 2023'te modellendi, doğrusal statik analizle kontrol edildi.

| Parça | Malzeme | İleri itki 98,6 N: en büyük gerilme | Emniyet katsayısı |
|---|---|---|---|
| Üst kelepçe | PETG | 4,79 MPa | 10,4 |
| **Alt kelepçe (kritik)** | PETG | 5,81 MPa | **8,6** |
| Boru Ø32×3 | Al 6061-T6 | 11,06 MPa | 24,9 |
| İtici adaptörü | PETG | 1,17 MPa | 42,7 |

- **Yük:** T200'ün 20 V'taki en büyük itkisi (6,70 kgf) × 1,5 dinamik katsayı = 98,6 N.
- **En büyük yer değiştirme:** 0,29 mm. **El hesabı:** boruda ≈10,6 MPa, analizde 11,06 MPa.
- **Gövde desteği şart:** Kelepçe yalnızca vidalardan tutulursa (plaka gövdeye dayanmazsa) emniyet katsayısı 0,87'ye düşüyor. Ayrıntısı ek raporda.
- **Sınırlar:** Cıvata ön yükü, yorulma, sürünme ve su emilimi hesaba katılmadı. Sonuçlar hesap ve analizden geliyor.

## English
A mount that fixes one T200 thruster to each side of a small boat hull: two clamps, a tube and a thruster adapter per side. Modelled in SOLIDWORKS 2023 and checked with linear static FEA.

- **Load:** maximum T200 thrust at 20 V (6.70 kgf) × 1.5 dynamic factor = 98.6 N.
- **Result:** peak stress 11.06 MPa in the aluminium tube (hand calculation ≈10.6 MPa), maximum displacement 0.29 mm. The critical part is the PETG lower clamp, with a safety factor of 8.6.
- **Hull support is required:** if the clamp is held by its screws only, the safety factor drops to 0.87 (see the appendix report).
- **Limits:** bolt preload, fatigue, creep and water absorption are not included. Results come from calculation and FEA only.

## Dosyalar · Files

| | |
|---|---|
| Teknik resim · Drawings (3 pafta) | [PDF](teknik-resim/Motor_Tutucu_Teknik_Resim.pdf) · [DWG](teknik-resim/Motor_Tutucu_Teknik_Resim.dwg) |
| Analiz raporu · FEA report | [PDF](rapor/Motor_Tutucu_Montaj_von_Mises_Raporu.pdf) · [JSON](rapor/sonuclar_montaj.json) |
| Ek: kelepçe analizi · Appendix: clamp | [PDF](rapor/Kelepce_Emniyet_Katsayisi_Ek.pdf) |
| Kelepçe · Clamp | [STEP](cad/step/Kelepce.STEP) · [SLDPRT](cad/solidworks/Kelepce.SLDPRT) |
| Boru · Tube | [STEP](cad/step/Boru.STEP) · [SLDPRT](cad/solidworks/Boru.SLDPRT) |
| İtici adaptörü · Thruster adapter | [STEP](cad/step/Itici_Adaptoru.STEP) · [SLDPRT](cad/solidworks/Itici_Adaptoru.SLDPRT) |

T200 modeli Blue Robotics'e ait olduğu için depoya eklenmedi. / The T200 model belongs to Blue Robotics and is not included.

![teknik resim](gorseller/montaj_teknik_resim.png)
![von Mises](gorseller/Montaj_Ileri_itki_98N_vonMises.jpg)
