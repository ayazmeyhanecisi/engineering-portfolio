# Lumistep: Stair Light That Follows Your Steps (ESP32 + ToF)
# Lumistep: Yalnız Bastığın Basamağı Aydınlatan Merdiven

![Gece görünümü](07-Render/01-Genel-gece.png)

> **Durum / Status:** Tasarım, yazılım ve simülasyon tamam; gerçek kurulum yapılmadı. Merdiven ölçüleri fotoğraftan tahmin edildi. / Design, firmware and simulation are done; it has not been built yet. Stair dimensions are estimates from a photo.

## Türkçe
10 basamaklı bir merdivende her basamağın duvar dibinde bir lazer mesafe sensörü (VL53L1X) var. Tek bir ESP32 on sensörü okuyor ve yalnız basılan basamağın altındaki LED'i yakıyor. Ayak çekilince ışık 1,2 saniye daha yanıp yavaşça sönüyor.

| | Sonuç | Nasıl bulundu |
|---|---|---|
| Ortalama / en uzun tepki süresi | 125 ms / 165 ms | Hesap |
| Algılama, 15° görüş (VL53L1X, seçilen) | 3 000 basışın %100'ü | Işın izleme, rastgele ayak yeri |
| Algılama, 25° görüş (VL53L0X, elenen) | %80 | Aynı hesap |
| Bir çıkış ve bir iniş | 19 basış, 0 kaçan, 0 yanlış | Simülasyon |
| Güç | 80 W / 108 W (%74) | Hesap, 10 ışık birden yanarken |
| Karar yazılımı | 10 / 10 test geçti | C kodu bilgisayarda derlenip denendi |
| Malzeme | yaklaşık 17,3 bin TL | 27.12.2026 mağaza fiyatları, kargo hariç |

- **Neden 15°?** Geniş görüşlü ucuz sensör kendi basamağını da görüyor; ayağı ondan ayırması zorlaşıyor.
- **Arıza durumu:** Sensörü bozulan basamak komşularıyla birlikte yanar, karanlık kalmaz. Basamakta unutulan eşya 5 dakika sonra yok sayılır.
- **Henüz denenmeyenler:** Siyah veya parlak ayakkabı, güçlü güneş ve `Lumistep.ino` dosyasının ESP32 derleyicisiyle derlenmesi. Ayrıntısı raporun 5. bölümünde.
- **Güvenlik:** 230 V bağlantısını elektrikçi yapmalı. Basamağı delmeden önce içindeki taşıyıcının yeri öğrenilmeli.

## English
A 10-step staircase where each step has a laser distance sensor (VL53L1X) at the wall. One ESP32 reads all ten sensors through two I²C multiplexers and lights only the step being used.

- **Response:** 125 ms on average, 165 ms worst case (calculated).
- **Sensor choice:** in a ray-casting study with 3,000 random foot positions, the 15° sensor detected every step; a cheaper 25° sensor detected about 80%, because it also sees its own tread.
- **Simulation:** 19 footfalls going up and down, none missed, none on the wrong step.
- **Firmware:** the decision logic is hardware-independent C, tested on a PC (10/10) and compared with the simulation over 30,000 steps.
- **Limits:** no physical build yet. Dark or shiny shoes and strong sunlight still need testing on site, and `Lumistep.ino` has not been compiled with the ESP32 toolchain.

## Dosyalar · Files

| | |
|---|---|
| Proje raporu · Report (TR) | [PDF](Alloydrive-Lumistep-Proje-Raporu.pdf) |
| Simülasyon · Simulation | [HTML](06-Simulasyon/Lumistep-Simulasyon.html) (indirip tarayıcıda açın / download and open) |
| ESP32 yazılımı · Firmware | [Lumistep](05-Yazilim/Lumistep/) · [testler / tests](05-Yazilim/test/) |
| Bağlantı şeması · Wiring | [SVG](05-Yazilim/Baglanti-Semasi.svg) |
| Tam montaj · Full assembly | [STEP](03-Montaj-STEP/Alloydrive-Lumistep-Tam-Montaj.step) |
| Parçalar · Parts | [STEP](01-STEP-Parcalar/) |
| 3D baskı · 3D printing | [STL](02-STL-Baski/) |
| Alışveriş listesi · Shopping list | [XLSX](Alisveris-Listesi.xlsx) |
| Hesap ve test sonuçları · Results | [JSON](04-Dogrulama/) |
| Parametrik model ve hesaplar · Source | [Python / JS](00-Kaynak/) |

Montaj 181 parçadan oluşuyor. `01-STEP-Parcalar` klasöründe her parça tipinden bir örnek (27 dosya) var; tekrarlar tam montajda. / The assembly has 181 parts; the parts folder holds one of each type (27 files).

**Kendi merdivenine uyarlamak · Adapting it:** ölçüleri [`olculer.py`](00-Kaynak/olculer.py) dosyasında değiştir, sonra `tumunu_uret.py` ile modelleri, hesapları ve raporu yeniden üret. Gerekenler dosyanın başında yazıyor (Windows, Python, Node.js, Edge).

![Sensör kutusu](07-Render/08-Sensor-patlatilmis.png)
![Sensörün görüş alanı](07-Render/05-Sensor-yakin.png)
![Yürüyüşte ışıklar](07-Render/09-Yuruyus-grafigi.png)
