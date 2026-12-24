# Production-Line Surface Defect Detection — Classical CV + Machine Learning
# Üretim Hattı Yüzey Hatası Tespiti — Klasik Görüntü İşleme + Makine Öğrenmesi

![samples](outputs/figures/01_ornekler.png)

> **All images are procedurally generated synthetic data** (seeded, labeled). Results do not claim real-line performance.
> To run on the real NEU-DET dataset see `tools/neu_det_hazirla.md`.

## English
Multi-scale anomaly maps (DoG blob & patch scales, Sato ridge filter) → robust z-score thresholds tuned on a separate validation
set (≤ 5 % false boxes on good parts) → bounding boxes; 30 hand-crafted features (orientation histogram, component shape, LBP)
→ random forest.

| Test set (n = 1000) | Value |
|---|---|
| 5-class accuracy | 90.8 % (macro F1 0.906) |
| Defect recall (defect / no defect) | 90.8 % |
| False alarm on good parts | 6.5 % |
| Weakest class | scratch, recall 62.5 % |
| Localisation, IoU > 0.5 | inclusion 95 %, crack 82 %, scratch 49 %, patch 1 % |
| Time per image | 96 ms |

Robustness: macro F1 drops to 0.55 when defect contrast is reduced by 30 % — the model depends on stable lighting.

## Türkçe
Sentetik test kümesinde 5 sınıflı doğruluk %90,8; kusurlu parçaların %90,8'i yakalanıyor, sağlam parçalarda yanlış alarm
%6,5. En zor sınıf soluk çizikler; yama sınıfı doğru tanınıyor ama kutusu güvenilir değil.

## Run / Çalıştırma
```powershell
pip install numpy opencv-python-headless scikit-image scikit-learn matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
`src/synth.py` data generator · `src/pipeline.py` detection + features · `data/ornek_goruntuler/` sample PNGs
