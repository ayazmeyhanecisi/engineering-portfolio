"""Alışveriş listesinin tek kaynağı (rapor ve xlsx buradan üretilir). Fiyatlar KDV dahil, 27.12.2026."""
D, M, RT, RK, TY = "Direnc.net", "Motorobit", "Robotistan", "Robolink", "Trendyol"
# grup, parça, kullanılan, alınacak, birim fiyat TL, mağaza, link, not
P = [
 ("Beyin", "ESP32 geliştirme kartı, 38 pin", "1", 1, 588.00, RK, "https://www.robolinkmarket.com/esp32-wroom-wifi-ve-bluetooth-modulu-38-pin-micro-usb", "Beyin: tüm sensörleri okur, 10 ışığı yönetir"),
 ("Beyin", "TCA9548A I²C çoklayıcı", "2", 2, 60.11, D, "https://www.direnc.net/tca9548a-i2c-multiplexer-genisleme-karti", "10 aynı adresli sensörü ayırır"),
 ("Beyin", "15 A MOSFET modülü (PWM)", "10", 10, 41.44, RT, "https://www.robotistan.com/15a-400w-pwm-supported-mosfet-swtiching-module", "Her basamağa bir adet. Yedek: direnc.net/aod4184-mosfet-modulu"),
 ("Beyin", "LM2596 ayarlı DC-DC", "2", 2, 85.50, RK, "https://www.robolinkmarket.com/lm2596-ayarlanabilir-dc-dc-voltaj-regulatoru", "Biri 5,0 V, biri 3,3 V'a ayarlanır"),
 ("Beyin", "2,2 kΩ 1/4 W direnç", "20", 25, 0.28, D, "https://www.direnc.net/22k-14w-direnc-1", "Her sensör hattında SDA ve SCL çekme direnci"),
 ("Beyin", "Dişi-dişi jumper, 40'lı 20 cm", "1", 1, 62.59, D, "https://www.direnc.net/40-adet-disi-disi-jumper-kablo-20cm", "Pano içi sinyal bağlantıları"),
 ("Sensör", "VL53L1X lazer mesafe sensörü (TOF400C)", "10", 10, 598.50, M, "https://www.motorobit.com/tof0400c-vl53l1x-4m-mesafe-sensor-modulu", "Her basamağa bir adet; VL53L0X ALMAYIN (bkz. bölüm 2)"),
 ("Sensör", "TEMT6000 ortam ışığı sensörü", "1", 1, 92.22, D, "https://www.direnc.net/temt6000-isik-sensoru-modulu", "İsteğe bağlı: gündüz yakmama"),
 ("Sensör", "12 mm yaylı metal buton", "1", 1, 94.50, M, "https://www.motorobit.com/wd12h-p0-12mm-duz-yayli-metal-buton", "Kısa: mod, 3 sn: kalibrasyon"),
 ("Işık", "COB şerit LED 24 V 3000K 10 W/m, 5 m", "8 m", 2, 1499.00, TY, "https://www.trendyol.com/genel-markalar/24v-3000k-cob-serit-led-10w-480led-ip20-5-metre-p-1179747566", "10 × 0,8 m. Stok azdı; aynı özellikte 24 V 10 W/m başka marka da olur"),
 ("Işık", "Sıva üstü LED profili 5 × 1 m set", "10", 2, 919.90, TY, "https://www.trendyol.com/ledprofil/1971-asl-bos-aluminyum-siva-ustu-led-profil-seti-5-x-1-metre-gri-opal-difuzorlu-led-haric-p-1269914367", "Difüzör, kapak ve klips dahil; 800 mm'ye kesilir"),
 ("Güç", "Mean Well LRS-100-24", "1", 1, 1092.10, TY, "https://www.trendyol.com/meanwell/lrs-100-24-100w-24vdc-4-5amper-smps-guc-kaynagi-p-1164528220", "24 V 4,5 A"),
 ("Güç", "Kablolu sigorta yuvası 5×20", "1", 1, 8.38, D, "https://www.direnc.net/5x20-kablolu-sigorta-yuvasi", "24 V çıkışına"),
 ("Güç", "5 A cam sigorta 5×20", "1", 5, 1.31, D, "https://www.direnc.net/5a-ufak-cam-sigorta-20mm", "4 yedek"),
 ("Kablo", "4×0,22 mm² kablo, 10 m", "18 m", 2, 275.00, TY, "https://www.trendyol.com/arduino/10-metre-rgb-kablo-4-lu-serit-led-kablosu-4x0-22-kalayli-100-bakir-p-834673444", "Sensör hatları (3V3, GND, SDA, SCL)"),
 ("Kablo", "2×0,50 mm² kablo, metre", "17,5 m", 20, 23.08, D, "https://www.direnc.net/2x050-kordon-kablo", "LED hatları"),
 ("Kablo", "Kablo kanalı 25×16, 4 × 2 m", "6 m", 1, 578.48, TY, "https://www.trendyol.com/oem/kablo-kanali-25x16-mm-2-metre-yapiskan-bantli-4-adet-p-748976058", "Basamak altı ve duvar"),
 ("Kablo", "5'li yaylı klemens", "12", 12, 36.89, D, "https://www.direnc.net/5li-yayli-klemens", "24 V, 3,3 V ve GND dağıtımı"),
 ("Kablo", "Kablo bağı 2,5×100, 100 adet", "~30", 1, 45.00, TY, "https://www.trendyol.com/faem/2-5x100-mm-kablo-bagi-plastik-kelepce-cirt-kelepce-siyah-100-adet-p-1130179738", ""),
 ("Mekanik", "ABS pano 318×230×116", "1", 1, 595.00, TY, "https://www.trendyol.com/rbox/plastik-abs-pano-gri-yukseklik-318mm-genislik-230mm-derinlik-116mm-p-655142558", "Beyin kutusu; stok azdı"),
 ("Mekanik", "Sunta vidası 3,5×16, 100 adet", "44", 1, 105.00, TY, "https://www.trendyol.com/wunder/sunta-vidasi-3-5-x-16-mm-100-adet-p-930226617", "Sensör kutusu 20, klips 20, plaka 4"),
 ("Mekanik", "M3×8 imbus vida seti, 10'lu", "2", 1, 64.50, RK, "https://www.robolinkmarket.com/m3x8-imbus-vida-somun-ve-pul-seti-10lu-paket", "Güç kaynağı tespiti"),
 ("Mekanik", "6 mm dübel + vida seti, 100 adet", "~12", 1, 345.00, TY, "https://www.trendyol.com/senzen-baglanti-elemanlari/6mm-plastik-dubel-vida-seti-100-adet-p-935484122", "Pano ve kanal duvara; evde varsa almayın"),
 ("Baskı", "PETG filament 1 kg", "~0,4 kg", 1, 618.00, RK, "https://www.robolinkmarket.com/filamix-hyper-petg-filament-uzay-gri-175mm-1000gr", "Renk serbest"),
]
TOPLAM = sum(p[3] * p[4] for p in P)
