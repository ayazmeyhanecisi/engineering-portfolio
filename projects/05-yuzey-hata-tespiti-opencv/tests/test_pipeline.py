import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import synth  # noqa: E402
import pipeline as pl  # noqa: E402


def test_dataset_reproducible_and_labeled():
    X1, y1, b1 = synth.dataset(3, seed=5)
    X2, y2, b2 = synth.dataset(3, seed=5)
    assert np.array_equal(X1, X2) and list(y1) == list(y2)
    assert X1.shape == (15, synth.N, synth.N) and X1.dtype == np.uint8
    assert all((b is None) == (c == 0) for b, c in zip(b1, y1))


def test_iou_known_values():
    assert pl.iou((0, 0, 10, 10), (0, 0, 10, 10)) == pytest.approx(1.0)
    assert pl.iou((0, 0, 10, 10), (5, 0, 15, 10)) == pytest.approx(50 / 150)
    assert pl.iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
    assert pl.iou(None, (0, 0, 1, 1)) == 0.0


def test_strong_blob_is_localized():
    """Düz arka plana yapay koyu kare: kutu tam yerinde bulunmalı."""
    img = np.full((128, 128), 140, np.uint8)
    img = (img + np.random.default_rng(0).normal(0, 2, img.shape)).clip(0, 255).astype(np.uint8)
    img[50:70, 60:84] = 60
    bb, _ = pl.locate(img)
    # σ=1 yumuşatma kenarı ~2 px büyütür; 20×24 px kutuda IoU > 0,5 beklenir
    assert pl.iou(bb, (60, 50, 84, 70)) > 0.5


def test_clean_flat_image_has_no_box():
    img = (np.full((128, 128), 140.0) + np.random.default_rng(1).normal(0, 2, (128, 128))).clip(0, 255).astype(np.uint8)
    assert pl.locate(img)[0] is None


def test_feature_vector_shape_and_finite():
    X, _, _ = synth.dataset(1, seed=0)
    for img in X:
        f = pl.features(img)
        assert f.shape == (len(pl.FEATURE_NAMES),) and np.isfinite(f).all()
