"""Rulman arıza teşhisi: karakteristik frekanslar, SENTETİK titreşim sinyali (darbe treni × yapısal rezonans), zarf analizi
(bant geçiren + Hilbert), spektral basıklık (kurtosis) ile bant seçimi, kural tabanlı sınıflandırma."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.signal import butter, sosfiltfilt, hilbert, lfilter
from scipy.stats import kurtosis


@dataclass
class Bearing:
    n: int = 9
    d: float = 7.94e-3       # bilye çapı
    D: float = 39.04e-3      # hatve çapı
    alpha_deg: float = 0.0   # temas açısı

    def freqs(self, fr):
        """fr: mil frekansı [Hz] → (BPFO, BPFI, BSF, FTF)."""
        r = self.d / self.D * np.cos(np.radians(self.alpha_deg))
        bpfo = self.n / 2 * fr * (1 - r)
        bpfi = self.n / 2 * fr * (1 + r)
        bsf = self.D / (2 * self.d) * fr * (1 - r**2)
        ftf = fr / 2 * (1 - r)
        return {"BPFO": bpfo, "BPFI": bpfi, "BSF": bsf, "FTF": ftf}


def synth(fault, fr=29.95, fs=20000, T=1.0, snr_db=-5.0, f_res=3500.0, zeta=0.06, jitter=0.01, seed=0, bearing=None, interf_db=None, z_gear=28):
    """SENTETİK ivme sinyali: arıza darbe treni (rastgele kayma ±jitter) → 2. mertebe rezonans; mil harmonikleri + dişli tonu + beyaz gürültü.
    fault ∈ {'sağlam', 'dış bilezik', 'iç bilezik', 'bilye'}. SNR: darbe bileşeni gücü / (gürültü) [dB]."""
    rng = np.random.default_rng(seed)
    b = bearing or Bearing()
    F = b.freqs(fr)
    n = int(fs * T); t = np.arange(n) / fs
    imp = np.zeros(n)
    if fault != "sağlam":
        f_d = {"dış bilezik": F["BPFO"], "iç bilezik": F["BPFI"], "bilye": 2 * F["BSF"]}[fault]
        tk = 0.0
        while True:
            tk += (1 / f_d) * (1 + jitter * rng.standard_normal())
            if tk >= T:
                break
            k = int(tk * fs)
            if fault == "dış bilezik":
                a = 1.0                                                       # sabit yük bölgesi
            elif fault == "iç bilezik":
                a = 0.6 + 0.4 * np.cos(2 * np.pi * fr * tk)                   # mil dönüşüyle yük bölgesinden geçiş
            else:
                a = 0.6 + 0.4 * np.cos(2 * np.pi * F["FTF"] * tk)             # kafes frekansıyla modülasyon
            imp[k] += a
    # rezonans (sönümlü salınım) filtresi
    wn = 2 * np.pi * f_res; wd = wn * np.sqrt(1 - zeta**2)
    r = np.exp(-zeta * wn / fs)
    a1, a2 = -2 * r * np.cos(wd / fs), r**2
    x_f = lfilter([1.0], [1.0, a1, a2], imp)
    p_f = np.mean(x_f**2) if fault != "sağlam" else 1e-6
    # arka plan: mil harmonikleri (dengesizlik/kaçıklık) + dişli kavrama tonu
    bg = 1.2 * np.sqrt(p_f if fault != "sağlam" else 1e-3) * 10 * (np.sin(2 * np.pi * fr * t) + 0.5 * np.sin(2 * np.pi * 2 * fr * t + 0.3)
                                                                   + 0.3 * np.sin(2 * np.pi * 28 * fr * t + 1.0))
    p_ref = p_f if fault != "sağlam" else 1e-3
    noise = rng.normal(0, np.sqrt(p_ref / 10 ** (snr_db / 10)), n)
    x = x_f + bg + noise
    if interf_db is not None:
        # dişli kavrama harmonikleri (5.–10.), mil frekansıyla genlik modülasyonlu: darbesiz ama güçlü, geniş bantlı girişim
        f_gm = z_gear * fr
        g = sum((1 + 0.5 * np.cos(2 * np.pi * fr * t + 0.7 * k)) * np.cos(2 * np.pi * k * f_gm * t + k) for k in range(5, 11))
        x = x + g * np.sqrt(p_ref * 10 ** (interf_db / 10) / np.mean(g**2))
    return t, x, F


def prewhiten(x):
    """Kepstral ön beyazlatma (CPW): genlik spektrumunu 1'e normalize et, fazı koru. Ayrık tonları (dişli, mil) bastırır,
    darbelerin faz uyumlu yapısını korur (Randall & Sawalhi yaklaşımı)."""
    X = np.fft.rfft(x - x.mean())
    return np.fft.irfft(X / (np.abs(X) + 1e-12 * np.abs(X).max()), n=len(x))


def bandpass(x, fs, f1, f2, order=4):
    sos = butter(order, [f1, f2], btype="band", fs=fs, output="sos")
    return sosfiltfilt(sos, x)


def envelope_spectrum(x, fs):
    env = np.abs(hilbert(x))
    env = env - env.mean()
    X = np.abs(np.fft.rfft(env * np.hanning(len(env)))) * 2 / (0.5 * len(env))
    f = np.fft.rfftfreq(len(env), 1 / fs)
    return f, X


def kurtosis_band(x, fs, widths=(500, 1000, 2000), f_min=1000.0, f_max=None, trim=0.05):
    """Basitleştirilmiş kurtogram: farklı merkez ve genişlikte bantlarda filtrelenmiş sinyalin zarfının basıklığı; en büyüğü seç."""
    f_max = f_max or fs / 2 * 0.95
    best = (-np.inf, None); grid = []
    for w in widths:
        for fc in np.arange(f_min + w / 2, f_max - w / 2, w / 4):
            y = bandpass(x, fs, fc - w / 2, fc + w / 2)
            e = np.abs(hilbert(y)); m = int(trim * len(e))               # filtre uç geçişlerini at
            k = kurtosis(e[m:len(e) - m], fisher=True)
            grid.append((w, fc, k))
            if k > best[0]:
                best = (k, (fc - w / 2, fc + w / 2))
    return best[1], best[0], grid


def harmonic_score(f, X, f0, n_h=3, tol=0.02, bw=10.0):
    """f0 ve harmoniklerinde (±%tol) en büyük genlik / komşu bandın medyanı; harmonik ortalaması."""
    s = []
    for h in range(1, n_h + 1):
        fh = h * f0
        m = (f > fh * (1 - tol)) & (f < fh * (1 + tol))
        nb = ((f > fh - bw * 5) & (f < fh - bw)) | ((f > fh + bw) & (f < fh + bw * 5))
        s.append(X[m].max() / (np.median(X[nb]) + 1e-12))
    return float(np.mean(s))


def classify(x, fs, F, band=None, method="zarf", thr=4.0):
    """Dönüş: (etiket, skorlar). method: 'zarf' (bant + Hilbert) | 'ham' (ham sinyal spektrumu)."""
    if method == "ham":
        X = np.abs(np.fft.rfft(x * np.hanning(len(x)))); f = np.fft.rfftfreq(len(x), 1 / fs)
    else:
        y = bandpass(x, fs, *band) if band else x
        f, X = envelope_spectrum(y, fs)
    sc = {"dış bilezik": harmonic_score(f, X, F["BPFO"]), "iç bilezik": harmonic_score(f, X, F["BPFI"]), "bilye": harmonic_score(f, X, 2 * F["BSF"])}
    k = max(sc, key=sc.get)
    return (k if sc[k] >= thr else "sağlam"), sc
