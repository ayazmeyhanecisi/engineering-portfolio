# SolidWorks Simulation / Ansys Mechanical Doğrulama Rehberi

Bu rehber, `outputs/cad/braket_<malzeme>_T.step` dosyasını ticari bir FEA yazılımında açıp Python'daki
3D FEM sonucunu (scikit-fem) **bağımsız olarak** tekrar üretmen içindir. Sonuçlarını
`outputs/results.json` → `results.<malzeme>.T.fem` alanıyla karşılaştır.

> Koordinatlar: **x** kol ekseni (x = 0 kök yüzeyi, x = 80 mm motor merkezi), **z** yukarı (itki yönü).
> Birimler: mm, N, MPa.

## 1. Geometriyi aç
1. SolidWorks → *Open* → `braket_petg_T.step` → "Import as solid body" (Import Diagnostics → hata olmamalı).
2. *Evaluate → Mass Properties*: malzemeyi atadıktan sonra kütle, `results.json` içindeki `mass_g` değeriyle eşleşmeli (STEP hacminden hesaplandı).
3. Ansys: Workbench → *Static Structural* → Geometry → *Import Geometry* → STEP.

## 2. Malzeme (Python modeliyle aynı değerler)
| Malzeme | E [MPa] | ν | ρ [kg/m³] | Akma [MPa] |
|---|---|---|---|---|
| Al 6061-T6 | 68 900 | 0,33 | 2700 | 276 |
| PETG (FDM) | 2 000 | 0,38 | 1270 | 50 |
| PA12-CF (FDM) | 4 500 | 0,35 | 1150 | 60 |

SolidWorks: *Apply Material → Custom Materials*'e yeni malzeme olarak gir (kütüphanedeki PETG değerleri farklı olabilir).

## 3. Sınır şartları (Python FEM ile birebir)
| Öğe | SolidWorks Simulation | Ansys Mechanical |
|---|---|---|
| Ankastre | *Fixtures → Fixed Geometry*: kök bloğunun **alt yüzeyi** (z = 0, x < 0) | *Fixed Support*: aynı yüzey |
| Tasarım itkisi | *External Loads → Force*: 4 motor cıvata deliğinin **silindirik iç yüzeyleri**, toplam **24 N**, yön: üst yüzeye dik (+z), "Total" | *Force* (Components: Z = 24 N) aynı 4 yüzeye |
| (Opsiyonel) tork | *Torque*: tabla üst yüzeyi, eksen = mil deliği, 300 N·mm | *Moment*: 300 N·mm, Z ekseni |

Python FEM'de tork **yoktur**; birebir karşılaştırma için önce torksuz çöz.

## 4. Ağ (mesh)
- SolidWorks: *Mesh → Curvature-based*, maks. eleman 1,5 mm, min. 0,5 mm, **High quality (ikinci derece)**.
- Ansys: *Element Order: Quadratic*, Body Sizing 1,5 mm; kök/kanat birleşimine *Face Sizing* 0,5 mm.
- Ağı en az iki kez incelt; Python çalışmasındaki gibi eğilmenin değişimi %1'in altına inene kadar.

## 5. Okunacak sonuçlar ve karşılaştırma
| Büyüklük | Nasıl ölçülür | Python karşılığı (`fem`) |
|---|---|---|
| Motor merkezinde düşey çökme | 4 cıvata deliğinin dışındaki noktalarda UZ (*Probe*); ortalaması | `delta_motor_mm` |
| Motor eğilmesi | Kol ekseni boyunca 2 noktanın UZ farkı / mesafe → atan | `tilt_mag_deg` |
| Orta kesit gerilmesi | x = 32,5 mm, y = 0, alt yüzeyde *Normal stress SX* | `sigma_xx_mid_bottom_MPa` |
| Maks. von Mises | *Stress plot → von Mises* | `vm_max_MPa` |
| Reaksiyon | *List Result Force → Reaction*, ankastre yüzey | `reaction_z_N` (= −24 N) |

Beklenti: SX ve çökme ±%3 içinde olmalı. Maks. von Mises keskin iç köşede tekil olduğundan (radyus yok) ağa bağlıdır;
köşelere R = 1 mm radyus verip tekrar çözersen değer kararlı hale gelir.

## 6. Modal analiz (Python'da yapılmadı)
SolidWorks *Frequency* çalışması (Ansys: *Modal*) aç, aynı ankastreyi ver, motor kütlesini (36 g) tabla üst yüzeyine
*Remote Mass* olarak ekle. İlk modun frekansını `fem_acceptance.f1_Hz` ile karşılaştır (Python değeri: FEM rijitliği + Rayleigh
etkin kütlesi ile yaklaşık).
## 7. TIA Portal / PLC
Bu proje yapısal analiz projesidir; PLC adımı yoktur. (3. projede, PID/kestirimci bakımda olacak.)
