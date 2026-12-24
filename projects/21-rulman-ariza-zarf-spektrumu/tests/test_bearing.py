import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import bearing as br  # noqa: E402


def test_6205_characteristic_orders():
    """SKF 6205-2RS için yayımlanmış mertebe değerleri (CWRU veri seti belgesi): iç 5,4152 · dış 3,5848 · kafes 0,39828 · yuvarlanma elemanı 4,7135 (= 2×BSF)."""
    F = br.Bearing().freqs(1.0)
    assert F["BPFI"] == pytest.approx(5.4152, abs=2e-3)
    assert F["BPFO"] == pytest.approx(3.5848, abs=2e-3)
    assert F["FTF"] == pytest.approx(0.39828, abs=2e-4)
    assert 2 * F["BSF"] == pytest.approx(4.7135, abs=3e-3)


def test_hilbert_envelope_recovers_am():
    fs = 10000; t = np.arange(fs) / fs
    m = 1 + 0.5 * np.cos(2 * np.pi * 37 * t)
    f, X = br.envelope_spectrum(m * np.sin(2 * np.pi * 2000 * t), fs)
    assert f[np.argmax(X)] == pytest.approx(37, abs=1.0)


def test_noiseless_outer_race_peak_at_bpfo():
    t, x, F = br.synth("dış bilezik", snr_db=40, jitter=0.0, seed=1)
    y = br.bandpass(x, 20000, 2500, 4500)
    f, X = br.envelope_spectrum(y, 20000)
    m = (f > 50) & (f < 300)
    assert f[m][np.argmax(X[m])] == pytest.approx(F["BPFO"], abs=1.5)


def test_kurtosis_band_finds_resonance():
    t, x, F = br.synth("dış bilezik", snr_db=-5, seed=3, f_res=6000)
    band, k, _ = br.kurtosis_band(x, 20000)
    assert band[0] < 6000 < band[1]


def test_classifier_on_clear_signals():
    for fault in ("dış bilezik", "iç bilezik", "bilye"):
        t, x, F = br.synth(fault, snr_db=5, seed=2)
        lab, _ = br.classify(x, 20000, F, band=(2500, 4500))
        assert lab == fault
    t, x, F = br.synth("sağlam", seed=2)
    assert br.classify(x, 20000, F, band=(2500, 4500))[0] == "sağlam"
