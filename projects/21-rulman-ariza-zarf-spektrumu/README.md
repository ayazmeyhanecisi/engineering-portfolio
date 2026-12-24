# Bearing Fault Diagnosis by Vibration: Envelope Spectrum and Band Selection
# Titreşimle Rulman Arıza Teşhisi: Zarf Spektrumu ve Bant Seçimi

![accuracy](outputs/figures/04_dogruluk_snr.png)

## English
Monte Carlo comparison (48 synthetic signals per point, 7 SNR levels, 2 scenarios) of raw spectrum, fixed wide-band envelope, kurtogram-selected band and
cepstral pre-whitening (CPW) + kurtogram, all with the same rule-based classifier (thresholds set for 5 % false alarms).
- Envelope analysis is decisive: at −10 dB the raw spectrum is at chance (25 %), envelope methods reach up to 100 %
- **Unexpected finding:** the simplest fixed wide band was the most robust here; the kurtogram found the true band in only 62 % of fault signals
- With strong gear interference CPW lifts the kurtogram from 73 % to 85 % at −10 dB
- **All signals are synthetic.**

## Türkçe
Zarf analizi arızayı ham spektrumun göremediği SNR'de buluyor; bu sentetik testte basit geniş bant, "gelişmiş" bant seçiminden daha sağlam çıktı.

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
