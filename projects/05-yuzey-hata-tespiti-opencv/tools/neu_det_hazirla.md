# Gerçek veriyle çalıştırma: NEU Surface Defect Database (NEU-DET)

Bu projedeki tüm sonuçlar **sentetik** görüntülerle üretildi. Gerçek veriyle denemek için:

1. NEU-DET'i indir (Northeastern University, Prof. Kechen Song; resmî sayfa ve Kaggle aynaları mevcut).
   Lisans/kullanım şartlarını kontrol et. 6 sınıf × 300 gri görüntü, 200×200 px:
   crazing, inclusion, patches, pitted_surface, rolled-in_scale, scratches.
2. Klasörü `data/NEU-DET/` altına çıkar.
3. `src/pipeline.py` görüntü boyutundan bağımsız çalışır. Bir yükleyici yaz:
   `X = [cv2.imread(p, 0) for p in files]`, `y` için klasör adını kullan. Sonra `run_all.py`'deki
   `data = ...` satırını bu yükleyiciyle değiştir. Konum için XML kutu etiketlerini (`ANNOTATIONS/`) oku.
4. Not: NEU'da "sağlam" sınıfı yoktur. İkili kusur metriği yerine 6 sınıflı doğruluk raporla.

Gerçek veride el yapımı özniteliklerin başarımı sentetik veridekinden farklı olacaktır. Raporlarken
yalnızca kendi çalıştırdığın sonucu kullan.
