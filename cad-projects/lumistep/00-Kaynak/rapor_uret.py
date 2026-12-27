"""results -> Arcapture düzeninde HTML + PDF rapor, xlsx alışveriş listesi, bağlantı şeması"""
import json, subprocess, tempfile, base64, io, re
from pathlib import Path
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt, numpy as np
from PIL import Image
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
import olculer
from olculer import *
P_G = olculer.G
from parcalar import P, TOPLAM
K = Path(__file__).resolve().parents[1]; V = K / "04-Dogrulama"
H, C, Y, T_ = (json.loads((V / f).read_text(encoding="utf8")) for f in ("hesap.json", "cad.json", "yuruyus.json", "test.json"))
f = lambda x, n=0: f"{x:,.{n}f}".replace(",", " ").replace(".", ",")
tl = lambda x: f"{x:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".") + " TL"
g1, g0 = list(H["geometri"].values()); E, KB, I, G = H["elektrik"], H["kablo"], H["i2c"], H["isi"]
gram = sum(s["adet"] * s["gram"] for s in C["stl"])

def img(ad, w=1100, kes=None):
    im = Image.open(K / "07-Render" / ad).convert("RGB"); im = im.crop(kes) if kes else im; im.thumbnail((w, 2000)); b = io.BytesIO(); im.save(b, "JPEG", quality=86); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()

# --- grafik: yürüyüşte ışıklar
iz = np.array(Y["iz"], float); plt.rcParams["font.family"] = "Segoe UI"
fig, ax = plt.subplots(figsize=(9.2, 3.1), dpi=170); m = ax.imshow((iz[:, 1:].T / 4095) * 100, aspect="auto", origin="lower", extent=[0, (iz[-1, 0] - iz[0, 0]) / 1000, .5, 10.5], cmap=matplotlib.colors.LinearSegmentedColormap.from_list("a", ["#f4f2ee", "#f5b98a", "#e86a16"]))
ax.set_yticks(range(1, 11)); ax.set_xlabel("Süre (sn)"); ax.set_ylabel("Basamak"); fig.colorbar(m, pad=.015, label="Parlaklık (PWM %)"); [s.set_visible(False) for s in ax.spines.values()]; fig.tight_layout(); fig.savefig(K / "07-Render/09-Yuruyus-grafigi.png"); plt.close(fig)

# --- bağlantı şeması (svg)
PIN = [13, 16, 17, 18, 19, 23, 25, 26, 27, 32]
def kutu(x, y, w, h, t, alt="", c="#26384d"): return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#fff" stroke="{c}" stroke-width="1.6"/><text x="{x+w/2}" y="{y+20}" text-anchor="middle" font-weight="700" fill="{c}">{t}</text>' + "".join(f'<text x="{x+w/2}" y="{y+37+14*i}" text-anchor="middle" font-size="10.5" fill="#5b6878">{a}</text>' for i, a in enumerate(alt.split("|")) if a)
def hat(p, c, w=2, t=None, tx=0, ty=0): return f'<polyline points="{p}" fill="none" stroke="{c}" stroke-width="{w}"/>' + (f'<text x="{tx}" y="{ty}" font-size="10.5" fill="{c}">{t}</text>' if t else "")
O, B, R_, N_ = "#e86a16", "#1f6fd6", "#c0392b", "#26384d"
svg = f'''<svg viewBox="0 0 900 400" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI,Arial" font-size="12.5">
{hat("150,70 190,70",R_)}{hat("300,70 330,70 330,45 365,45",R_)}{hat("300,70 330,70 330,115 365,115",R_)}{hat("330,70 330,16 800,16 800,60",R_,3,"24 V",560,12)}
{hat("495,45 560,45 560,150",R_,2,"5 V",566,60)}{hat("430,143 430,166 240,166 240,205",O,2,"3,3 V",250,161)}
{hat("500,215 315,215",B,2.4,"I²C: SDA 21, SCL 22",350,208)}{hat("165,240 135,240",B,2.4)}{hat("620,215 720,215 720,130",N_,2.4,"10 × PWM",628,208)}
{hat("800,130 800,265",R_,3,"24 V, 0,33 A",808,200)}{hat("560,275 560,305",N_,1.6)}
{kutu(20,45,130,56,"230 V AC","elektrikçi bağlar",R_)}{kutu(190,45,110,56,"LRS-100-24","24 V + 5 A sigorta")}{kutu(365,20,130,52,"LM2596 #1","5,0 V")}{kutu(365,91,130,52,"LM2596 #2","3,3 V")}
{kutu(500,150,120,125,"ESP32","BEYİN|okur, karar verir,|sürer",O)}{kutu(165,205,150,75,"2 × TCA9548A","0x70: basamak 1-8|0x71: basamak 9-10")}{kutu(15,205,120,75,"10 × VL53L1X","sensör kutusu|hat başına 2×2,2 kΩ",O)}
{kutu(670,60,200,70,"10 × MOSFET","GPIO "+", ".join(map(str,PIN[:6]))+"|"+", ".join(map(str,PIN[6:])))}{kutu(700,265,170,56,"10 × COB LED","0,8 m, 8 W / basamak",O)}{kutu(480,305,160,56,"Buton + TEMT6000","GPIO 33 / GPIO 34")}
<text x="20" y="388" font-size="11" fill="#5b6878">Tüm GND'ler (güç kaynağı, iki LM2596, ESP32, MOSFET, sensörler) ortak klemenste birleşir.</text></svg>'''
(K / "05-Yazilim/Baglanti-Semasi.svg").write_text(svg, encoding="utf8")

# --- xlsx
wb = Workbook(); ws = wb.active; ws.title = "Alışveriş"; ws.append(["Grup", "Parça", "Kullanılan", "Alınacak", "Birim fiyat (TL)", "Tutar (TL)", "Mağaza", "Link", "Not"])
for i, p in enumerate(P, 2):
    ws.append([p[0], p[1], p[2], p[3], p[4], f"=D{i}*E{i}", p[5], p[6], p[7]]); ws.cell(i, 8).hyperlink = p[6]; ws.cell(i, 8).font = Font(color="C25A12", underline="single")
n = len(P) + 2; ws.append(["", "TOPLAM (KDV dahil, kargo hariç)", "", "", "", f"=SUM(F2:F{n-1})"]); ws.append([]); ws.append(["Fiyatlar 27.12.2026 tarihlidir; sipariş öncesi sayfadan doğrulayın. Alınacak ve birim fiyat hücrelerini değiştirebilirsiniz."])
for c in ws[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="26384D")
for c in ws[n]: c.font = Font(bold=True)
for k, w in zip("ABCDEFGHI", (10, 40, 11, 10, 15, 14, 13, 60, 55)): ws.column_dimensions[k].width = w
for r in ws.iter_rows(min_row=2, max_row=n, min_col=5, max_col=6):
    for c in r: c.number_format = '#,##0.00'
ws.freeze_panes = "A2"; ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0; ws.sheet_properties.pageSetUpPr.fitToPage = True
wb.save(K / "Alisveris-Listesi.xlsx")

# --- rapor
kpi = lambda b, t: f'<div class="kpi"><b>{b}</b>{t}</div>'
sat = "".join(f"<tr><td><b>{p[1]}</b><br><span class='sub'>{p[0]}</span></td><td>{p[2]}</td><td>{p[3]}</td><td><a href='{p[6]}'>{p[6].split('/')[2].replace('www.','')}/{p[6].rstrip('/').split('/')[-1][:36]}{'…' if len(p[6].rstrip('/').split('/')[-1])>36 else ''}</a></td><td class='r'>{tl(p[4])}</td><td class='r'>{tl(p[3]*p[4])}</td><td>{p[7]}</td></tr>" for p in P)
import trimesh
for s_ in C["stl"]: s_["olcu"] = [float(q) for q in trimesh.load(K / "02-STL-Baski" / s_["dosya"]).extents]
stl = "".join(f"<tr><td>{s['dosya']}</td><td>{s['adet']}</td><td>{' × '.join(f(x,0) for x in s['olcu'])} mm</td><td>{f(s['gram'],0)} g</td><td>{s['nt']}</td></tr>" for s in C["stl"])
pin = "".join(f"<tr><td>{i+1}</td><td>GPIO {PIN[i]}</td><td>{'0x70' if i<8 else '0x71'} / SD{i%8}, SC{i%8}</td><td>{f(H['boy'][i]['sensor'],1)} m</td><td>{f(H['boy'][i]['led'],1)} m</td></tr>" for i in range(N))
css = """@page{size:A4;margin:12mm 12mm}*{-webkit-print-color-adjust:exact}body{font-family:'Segoe UI',Arial,sans-serif;font-size:9.2pt;color:#1d232b;line-height:1.4;max-width:900px;margin:0 auto}h1{font-size:26pt;margin:0;color:#15171a;letter-spacing:.5px}h2{font-size:13.5pt;margin:18px 0 6px;padding-bottom:3px;border-bottom:2px solid #e86a16;color:#15171a;page-break-after:avoid}h3{font-size:10.5pt;margin:10px 0 4px;color:#26384d;page-break-after:avoid}.sub{color:#5b6878}table{width:100%;border-collapse:collapse;margin:4px 0 8px}tr{page-break-inside:avoid}th{background:#26384d;color:#fff;text-align:left;padding:4px 5px;font-size:8.2pt}td{border-bottom:1px solid #dfe4ea;padding:3.5px 5px;font-size:8.2pt;vertical-align:top}tr:nth-child(even) td{background:#f6f8fa}.r{text-align:right;white-space:nowrap}a{color:#c25a12;word-break:break-word}.box{border-left:4px solid #e86a16;background:#fff6ef;padding:7px 10px;margin:8px 0;page-break-inside:avoid}.green{border-color:#1f7a3a;background:#eff8f2}.kpis{display:flex;flex-wrap:wrap;gap:7px;margin:10px 0}.kpi{border:1px solid #dfe4ea;border-radius:6px;padding:6px 8px;flex:1;min-width:84px;font-size:8.4pt;color:#5b6878}.kpi b{font-size:13pt;display:block;color:#e86a16}.brand{font-size:10pt;font-weight:700;letter-spacing:3px;color:#c25a12}.cover{background:linear-gradient(#f4f2ee,#e3dfd8);border-radius:10px;padding:18px 20px}.imgrow{display:flex;gap:10px;align-items:flex-start;page-break-inside:avoid;margin:8px 0}.imgrow>div{flex:1}img{width:100%;border-radius:6px;display:block}.cap{font-size:8.4pt;color:#5b6878;font-weight:600;margin-top:3px}.pb{page-break-before:always}li{margin:2px 0}code{background:#f1ede6;padding:0 3px;border-radius:3px}"""
fig_ = lambda ad, cap, **k: f'<div><img src="{img(ad, **k)}" alt="{cap}"><div class="cap">{cap}</div></div>'
html = f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><title>Alloydrive Lumistep – Proje Raporu</title><style>{css}</style></head><body>
<div class="cover"><div class="brand">ALLOYDRIVE</div><h1>LUMISTEP</h1><div class="sub">Bastığın basamağın altını aydınlatan sensörlü merdiven &nbsp;|&nbsp; Proje raporu, 27.12.2026</div>
<div class="imgrow">{fig_('01-Genel-gece.png','Gece: kişi çıkarken yalnız bastığı ve az önce bıraktığı basamaklar yanıyor',kes=(250,60,1200,820))}{fig_('04-Yalniz-4-basamak.png','4. basamağa basılınca yalnız 4. basamağın altı yanıyor',kes=(250,60,1200,820))}</div></div>
<div class="kpis">{kpi('10','basamak, 10 sensör, 10 ışık')}{kpi('1','beyin: ESP32')}{kpi(f(H['gecikme']['ort'])+' ms','ortalama tepki (hesap)')}{kpi(f(E['toplam_W'])+' W','hepsi yanarken')}{kpi(str(C['parca']),'STEP parça')}{kpi(f(TOPLAM/1000,1)+' bin TL','malzeme toplamı')}</div>
<div class="box"><b>Durum:</b> Tasarım, yazılım ve simülasyon tamam; gerçek donanımda henüz kurulmadı. Merdiven ölçüleri fotoğraftan tahmin edildi. <b>Parça kesmeden ve kablo almadan önce merdiveninizi ölçün</b> (bölüm 6, adım 1).</div>

<h2>1. Ne yapar?</h2><p>Her basamağın duvar tarafında küçük bir kutu, kutunun içinde lazer mesafe sensörü var. Sensör basamağın üstünü boydan boya izler. Ayak basınca beyin bunu görür ve <b>o basamağın altındaki</b> LED şeridi yakar. Ayak kalkınca ışık 1,2 saniye daha yanar, sonra 0,9 saniyede söner.</p>
<div class="imgrow">{fig_('05-Sensor-yakin.png','Sensör kutusu ve görüş alanı (turuncu)',kes=(0,90,1100,860))}{fig_('08-Sensor-patlatilmis.png','Kutu, sensör kartı ve kapak',kes=(350,175,1300,840))}{fig_('06-Beyin.png','Beyin panosu, kapak açık',kes=(330,170,1330,870))}</div>
<table><tr><th>Mod (butona kısa basın)</th><th>Davranış</th></tr><tr><td>0: Yalnız basılan (varsayılan)</td><td>Sadece basılan basamağın altı yanar</td></tr><tr><td>1: + komşular</td><td>Basılanın bir altı ve bir üstü de yanar</td></tr><tr><td>2: Tümü</td><td>Herhangi bir basamağa basılınca bütün merdiven yanar</td></tr></table>
<ul><li>Basamakta unutulan eşya 5 dakika sonra yok sayılır; ışık boşuna yanmaz.</li><li>Bir sensör bozulursa o basamak komşularıyla birlikte yanar, karanlık kalmaz.</li><li>Parlaklık, bekleme süresi ve gece ışığı USB'den ayarlanır, elektrik kesilince silinmez.</li></ul>

<h2>2. Neden bu sensör?</h2><table><tr><th>Seçenek</th><th>Artı</th><th>Eksi</th><th>Karar</th></tr>
<tr><td><b>VL53L1X lazer, 15° görüş</b></td><td>Ahşaba dokunmaz, üstten görünmeyen kısmı az, ayağın yerini ölçer</td><td>Pahalı ({tl(598.5)}/adet)</td><td><b>Seçildi</b></td></tr>
<tr><td>VL53L0X lazer, 25° görüş</td><td>Ucuz</td><td>Kendi basamağını da görür: hesapta basışların yalnız %{f(g0['algilama'])}'ini yakaladı</td><td>Elendi</td></tr>
<tr><td>Basınç / ağırlık sensörü</td><td>Basmayı doğrudan ölçer</td><td>Bitmiş masif basamağı sökmek veya üstünü kaplamak gerekir</td><td>Elendi</td></tr>
<tr><td>PIR hareket sensörü</td><td>Çok ucuz</td><td>Hangi basamağa basıldığını ayıramaz</td><td>Elendi</td></tr></table>

<h2>3. Satın alma listesi – doğrudan linkler</h2><p class="sub">Hepsi Türkiye'den gönderim yapan mağazalar. Bağlantıların açıldığı 27.12.2026'da kontrol edildi. Fiyatlar KDV dahil, kargo hariç.</p>
<table><tr><th style='width:21%'>Parça</th><th>Kull.</th><th>Alın.</th><th style='width:25%'>Mağaza / link</th><th>Birim*</th><th>Tutar</th><th>Not</th></tr>{sat}<tr><td><b>TOPLAM</b></td><td></td><td></td><td></td><td></td><td class="r"><b>{tl(TOPLAM)}</b></td><td></td></tr></table>
<p class="sub">* Fiyat ve stok her gün değişebilir. LED profili ve kablo kanalının fiyatı mağazanın arama sonucundan alındı. 230 V besleme kablosu ve fişi elektrikçinin malzemesidir, listede yok. Aynı liste düzenlenebilir hâliyle: <code>Alisveris-Listesi.xlsx</code>.</p>

<h2>4. 3D baskı rehberi</h2><p>PETG, 0,2 mm katman, 0,4 mm nozul, 3 duvar, %20 dolgu. Toplam yaklaşık {f(gram)} g.</p><table><tr><th>Dosya (02-STL-Baski)</th><th>Adet</th><th>Ölçü</th><th>Gram/adet</th><th>Tabla yönü</th></tr>{stl}</table>
<div class="box"><b>Önce 1 sensör kutusu ve 1 kapak basın.</b> Elinize gelen sensör kartı 20 × 12 mm'den farklıysa <code>olculer.py</code> içindeki PCB ölçüsünü değiştirip yeniden üretin, sonra kalan 9'u basın.</div>

<h2>5. Yapılan testler</h2>
<table><tr><th>Test</th><th>Sonuç</th><th>Nasıl</th></tr>
<tr><td>Karar yazılımı (C)</td><td><b>{T_['gecen']} / {T_['toplam']} geçti</b></td><td>ESP32'ye yüklenecek dosyanın kendisi bilgisayarda derlendi: tek basamak, hatalı ölçüm, eşya bırakma, arızalı sensör, 3 mod, akım sınırı</td></tr>
<tr><td>Simülasyon = gerçek yazılım mı?</td><td><b>30 000 adım birebir aynı</b></td><td>Rastgele girdilerle C ve simülasyon çıktıları karşılaştırıldı</td></tr>
<tr><td>Yürüyüş (çıkış + iniş)</td><td><b>{Y['basma']} basış, {Y['kacan']} kaçan, {Y['yanlis']} yanlış basamak</b></td><td>Simülasyon. Işık, ayak basamağa tam yerleştiği andan ortalama {f(abs(Y['sure_ort']))} ms {'önce' if Y['sure_ort']<0 else 'sonra'} yandı{'; hiçbirinde geç kalmadı' if Y['sure_maks']<=0 else '; en geç '+f(Y['sure_maks'])+' ms sonra'}</td></tr>
<tr><td>Rastgele ayak yeri, {f(g1['n'])} basış</td><td><b>%{f(g1['algilama'],1)} algılama</b></td><td>Komşu basamağı yanlış yakma: üst %{f(g1['ust_komsu'],1)}, alt %{f(g1['alt_komsu'],1)}. Işın izleme hesabı</td></tr>
<tr><td>En kötü tepki süresi</td><td><b>{f(H['gecikme']['maks'])} ms</b></td><td>Hesap: 50 ms ölçüm aralığı, 2 ölçüm onayı, 10 sensörlük tur</td></tr>
<tr><td>Montaj çakışması</td><td><b>0 istenmeyen</b></td><td>{C['parca']} parça, {C['aday_cift']} çift. 4 plaka vidası panoya bilerek diş açar</td></tr>
<tr><td>Güç kaynağı</td><td><b>%{f(E['psu_yuk'])} yük</b></td><td>10 ışık birden yanarken {f(E['toplam_W'])} W / {f(E['psu_W'])} W. Yazılım ayrıca 3,6 A'da sınırlar</td></tr>
<tr><td>Kablo gerilim düşümü</td><td><b>%{f(E['dv_max_yuzde'],1)}</b></td><td>En uzun LED hattı {f(KB['led_max'],1)} m, 0,50 mm²</td></tr>
<tr><td>Sensör hattı (I²C)</td><td><b>{f(I['kapasite_pF'])} pF / sınır {f(I['sinir_pF'])} pF</b></td><td>Yalnız 2,2 kΩ dirençlerle geçer; 100 kHz</td></tr>
<tr><td>Pano ısınması</td><td><b>+{f(G['dT_max'])} °C</b></td><td>10 ışık sürekli yanarken; kabul: yüzeyden 6 W/m²K</td></tr></table>
<img src="{img('09-Yuruyus-grafigi.png',1400)}" alt="Yürüyüş grafiği"><div class="cap">Bir çıkış ve bir iniş: ışık kişiyi basamak basamak izliyor</div>
<h3>Henüz denenmeyenler</h3><ul><li>Gerçek kurulum yapılmadı. Sensörün siyah/parlak ayakkabı ve güçlü güneşteki davranışı yerinde denenmeli.</li><li><code>Lumistep.ino</code> ESP32 derleyicisiyle derlenmedi. Yalnız sözdizimi ve kütüphane çağrıları denetlendi (0 hata, 0 uyarı). İlk iş Arduino IDE'de "Doğrula"ya basmak.</li><li>LED şeridin "10 W" değeri metre başına kabul edildi. Gelen ürünü ölçün; metrede {f(E['max_W_m'],0)} W'a kadar güç kaynağı yeter.</li><li>Kablo kapasitesi (100 pF/m) ve LED ışık akısı (560 lm/basamak) kabuldür.</li></ul>

<h2>6. Montaj sırası</h2><ol>
<li><b>Ölçün.</b> Tahminler: genişlik {f(W)} mm, derinlik {f(D)} mm, kalınlık {f(T)} mm, basamak yüksekliği {f(R)} mm, ilerleme {f(P_G)} mm. Farklıysa <code>00-Kaynak/olculer.py</code> dosyasını düzeltip <code>tumunu_uret.py</code> çalıştırın; STEP, STL, simülasyon ve rapor yenilenir.</li>
<li>1 sensör kutusu basın, 1 basamakta deneyin. Çalışınca kalanları basın ve alın.</li>
<li>LM2596'ları <b>hiçbir şey bağlı değilken</b> multimetreyle 5,0 V ve 3,3 V'a ayarlayın.</li>
<li>Panoyu masada kurup yazılımı yükleyin: Arduino IDE → kart "ESP32 Dev Module" (çekirdek 3.x) → kütüphane "VL53L1X by Pololu" → <code>05-Yazilim/Lumistep/Lumistep.ino</code>. USB takılıyken panodaki 5 V'u ayırın. Işıklar sırayla yanıp sönmeli.</li>
<li>Profilleri ve LED'i 800 mm kesin (LED'i yalnız işaretli yerden). Profili basamak altına, ön kenardan {f(LED_X)} mm içeri klipsle vidalayın.</li>
<li>Sensör kutusunu duvar dibine, ön kenardan {f(SX)} mm içeri vidalayın. Kablo için basamağa Ø9 delik açın.</li>
<li>Kabloları kanaldan panoya indirin, aşağıdaki tabloya göre bağlayın.</li>
<li>230 V bağlantısını ve topraklamayı elektrikçiye yaptırın.</li><li>Merdiven boşken butona 3 saniye basın: kalibrasyon. Bitti.</li></ol>
<div class="box"><b>Delmeden önce:</b> Bu basamaklar duvardan çelik taşıyıcıyla tutuluyor olabilir. Ø9 deliği taşıyıcının yerini öğrenmeden açmayın; gerekirse kabloyu basamak arkasından dolaştırın.</div>
<h3>Bağlantı şeması</h3>{svg}
<table><tr><th>Basamak</th><th>MOSFET girişi</th><th>Çoklayıcı / kanal</th><th>Sensör kablosu</th><th>LED kablosu</th></tr>{pin}</table>
<p class="sub">Diğer pinler: SDA 21, SCL 22, buton 33 (diğer ucu GND), TEMT6000 34. İkinci TCA9548A'nın A0 pini 3,3 V'a bağlanır. Uzunluklar tahmini ölçülerle, 35 cm pano payı dahildir.</p>
<div class="imgrow">{fig_('07-Kablolama.png','Saydam görünüm: kablo yolu ve pano yeri',kes=(250,60,1200,920))}{fig_('03-Gunduz-kapali.png','Gündüz, ışıklar kapalı',kes=(250,60,1200,920))}</div>

<h2>7. Klasör yapısı</h2><table><tr><th>Klasör</th><th>İçerik</th></tr>
<tr><td>00-Kaynak</td><td>Ölçüler, CAD, hesap, simülasyon ve rapor kodları; <code>tumunu_uret.py</code></td></tr><tr><td>01-STEP-Parcalar</td><td>{C['parca']} parça, ayrı ayrı STEP</td></tr><tr><td>02-STL-Baski</td><td>3 baskı dosyası</td></tr><tr><td>03-Montaj-STEP</td><td>Tek dosyada renkli tam montaj (SolidWorks, Fusion, FreeCAD açar)</td></tr><tr><td>04-Dogrulama</td><td>Test ve hesap sonuçları (JSON)</td></tr><tr><td>05-Yazilim</td><td>ESP32 yazılımı, testler, bağlantı şeması</td></tr><tr><td>06-Simulasyon</td><td><code>Lumistep-Simulasyon.html</code> (çift tıklayın, internet gerekmez) ve tanıtım videosu</td></tr><tr><td>07-Render</td><td>Görseller</td></tr></table></body></html>"""
o = K / "Alloydrive-Lumistep-Proje-Raporu.html"; o.write_text(html, encoding="utf8")
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
    subprocess.run([r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "--headless=new", "--disable-gpu", f"--user-data-dir={t}", "--no-pdf-header-footer", f"--print-to-pdf={o.with_suffix('.pdf')}", o.as_uri()], check=True, capture_output=True, timeout=90)
print("rapor", round(o.stat().st_size / 1e6, 2), "MB; toplam", tl(TOPLAM))
