"""Prosedürel, etiketli SENTETİK haddelenmiş çelik yüzey görüntüleri (tohumlu, tekrar üretilebilir).

Sınıflar: 0 saglam, 1 cizik, 2 kalinti (inclusion/leke), 3 catlak, 4 yama (pul/patch).
Her görüntü için kusurun sınırlayıcı kutusu (x0, y0, x1, y1) de döner.
"""
from __future__ import annotations
import numpy as np
import cv2

CLASSES = ["saglam", "cizik", "kalinti", "catlak", "yama"]
N = 128


TEXTURE = 0.03   # doku genliği (gri seviye oranı)


def _background(rng):
    """Haddeleme yönünde uzamış doku + düşük frekanslı aydınlatma değişimi + sensör gürültüsü."""
    base = rng.normal(0, 1, (N, N)).astype(np.float32)
    k = int(rng.integers(9, 25))
    base = cv2.GaussianBlur(base, (k | 1, 3), 0)          # yatay uzama
    base = (base - base.mean()) / (base.std() + 1e-6)
    yy, xx = np.mgrid[0:N, 0:N] / N
    illum = 0.25 * np.sin(2 * np.pi * (rng.uniform(0.3, 1.0) * xx + rng.uniform(0, 1))) + 0.2 * (yy - 0.5) * rng.uniform(-1, 1)
    img = 0.55 + TEXTURE * base + 0.08 * illum
    return img


def _bbox(mask):
    ys, xs = np.where(mask > 0)
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def make(cls, rng, contrast=1.0, noise=0.02):
    img = _background(rng)
    mask = np.zeros((N, N), np.uint8)
    if cls == 1:      # çizik: ince, düz/hafif eğri, parlak ya da koyu
        x0, y0 = rng.integers(5, N - 5, 2)
        ang = rng.uniform(0, np.pi); L = rng.uniform(40, 110)
        x1 = int(np.clip(x0 + L * np.cos(ang), 2, N - 3)); y1 = int(np.clip(y0 + L * np.sin(ang), 2, N - 3))
        cv2.line(mask, (int(x0), int(y0)), (x1, y1), 1, int(rng.integers(1, 3)))
        sgn = rng.choice([-1, 1])
        img = img + sgn * 0.18 * contrast * cv2.GaussianBlur(mask.astype(np.float32), (3, 3), 0)
    elif cls == 2:    # kalıntı: koyu, düzensiz kenarlı leke
        cx, cy = rng.integers(20, N - 20, 2); r = rng.uniform(4, 11)
        cv2.ellipse(mask, (int(cx), int(cy)), (int(r * rng.uniform(1, 2.2)), int(r)), float(rng.uniform(0, 180)), 0, 360, 1, -1)
        blob = cv2.GaussianBlur(mask.astype(np.float32), (7, 7), 0)
        img = img - 0.22 * contrast * blob
    elif cls == 3:    # çatlak: dallanabilen rastgele yürüyüş, koyu
        x, y = rng.uniform(20, N - 20, 2); ang = rng.uniform(0, 2 * np.pi)
        for _ in range(int(rng.integers(40, 90))):
            ang += rng.normal(0, 0.45)
            nx, ny = np.clip(x + 1.5 * np.cos(ang), 1, N - 2), np.clip(y + 1.5 * np.sin(ang), 1, N - 2)
            cv2.line(mask, (int(x), int(y)), (int(nx), int(ny)), 1, 1)
            x, y = nx, ny
        img = img - 0.25 * contrast * mask
    elif cls == 4:    # yama: geniş, düşük kontrastlı, pürüzlü bölge
        cx, cy = rng.integers(30, N - 30, 2)
        pts = []
        for a in np.linspace(0, 2 * np.pi, 12, endpoint=False):
            rr = rng.uniform(12, 28); pts.append((cx + rr * np.cos(a), cy + rr * np.sin(a)))
        cv2.fillPoly(mask, [np.array(pts, np.int32)], 1)
        rough = cv2.GaussianBlur(rng.normal(0, 1, (N, N)).astype(np.float32), (5, 5), 0)
        m = cv2.GaussianBlur(mask.astype(np.float32), (9, 9), 0)
        img = img + contrast * m * (0.07 + 0.05 * rough) * rng.choice([-1, 1])
    img = img + rng.normal(0, noise, img.shape)
    img = np.clip(img * 255, 0, 255).astype(np.uint8)
    return img, (mask if cls else None), (_bbox(mask) if cls else None)


def dataset(n_per_class=300, seed=0, contrast=1.0, noise=0.02):
    rng = np.random.default_rng(seed)
    X, y, boxes = [], [], []
    for c in range(len(CLASSES)):
        for _ in range(n_per_class):
            img, _, bb = make(c, rng, contrast, noise)
            X.append(img); y.append(c); boxes.append(bb)
    return np.array(X), np.array(y), boxes
