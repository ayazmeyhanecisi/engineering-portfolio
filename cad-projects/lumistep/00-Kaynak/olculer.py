"""LUMISTEP - tek ölçü dosyası (mm). Merdiveni ölçünce YALNIZ burayı değiştirip 'python tumunu_uret.py' çalıştırın.
Varsayılanlar FOTOĞRAFTAN TAHMİNDİR; metre ile ölçülmedi."""
N = 10            # ışıklı basamak sayısı (fotoğrafta sayıldı; 10. basamak geniş sahanlık)
W = 900.0         # basamak genişliği: duvardan serbest uca           [TAHMİN]
D = 300.0         # basamak derinliği                                 [TAHMİN]
T = 100.0         # basamak kalınlığı                                 [TAHMİN]
R = 175.0         # iki basamak üstü arası yükseklik (rıht)           [TAHMİN]
G = 260.0         # iki basamak burnu arası yatay mesafe              [TAHMİN]
LAND_D, LAND_W = 900.0, 1400.0   # 10. basamak (sahanlık)             [TAHMİN]
POST, POST_H = 80.0, 1000.0      # siyah dikme                        [TAHMİN]

# --- sensör kutusu
SX = 115.0        # sensör ekseni: basamak burnundan içeri
SZ = 34.0         # sensör ekseni: basamak üstünden yukarı
TILT = 8.0        # derece, yukarı bakış
FOV = 15.0        # derece, VL53L1X 4x4 ROI tam görüş açısı
PCB = (20.0, 12.0, 1.6)          # satıcı sayfası 20 x 12 mm
POD = (40.0, 24.0, 48.0)         # x, y, z dış
# --- LED
LED_L = 800.0     # COB şerit / profil boyu
LED_Y0 = 50.0     # duvardan başlangıç
LED_X = 20.0      # burundan içeri
PROF = (16.7, 8.0)               # ledprofil 1971 kesiti
PROF_IN = 12.3
CLIP_T = 0.8
# --- kablo kanalı 25x16 ve pano (Rbox 230 x 318 x 116)
KAN = (25.0, 16.0)
BOX = (230.0, 318.0, 116.0)
BOX_X, BOX_Z = 1700.0, 500.0


def x0(i):  return i * G
def top(i): return (i + 1) * R
def depth(i): return LAND_D if i == N - 1 else D
def width(i): return LAND_W if i == N - 1 else W
