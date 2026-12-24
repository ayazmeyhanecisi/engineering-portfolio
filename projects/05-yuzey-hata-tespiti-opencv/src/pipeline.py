"""Klasik görüntü işleme hattı (OpenCV + scikit-image):
çok ölçekli anomali haritaları → robust z-skor eşiği → konum (bbox) → el yapımı öznitelikler → Random Forest sınıflandırma.
"""
from __future__ import annotations
import numpy as np
import cv2
from skimage.feature import local_binary_pattern
from skimage.filters import sato

DEFAULT_THR = {"blob": 5.0, "ridge": 8.0, "patch": 5.0}
DEV_THR = 4.0


def _z(r):
    med = np.median(r); mad = np.median(np.abs(r - med)) * 1.4826 + 1e-9
    return (r - med) / mad


def maps(img):
    """blob: küçük leke ölçeği (DoG σ 1,5/10) · patch: geniş bölge ölçeği (DoG σ 4/30) · ridge: ince çizgi (Sato, iki polarite)."""
    f = img.astype(np.float32)
    blob = np.abs(cv2.GaussianBlur(f, (0, 0), 1.5) - cv2.GaussianBlur(f, (0, 0), 10))
    patch = np.abs(cv2.GaussianBlur(f, (0, 0), 4) - cv2.GaussianBlur(f, (0, 0), 30))
    g = f / 255.0
    ridge = np.maximum(sato(g, sigmas=[1, 1.5], black_ridges=True), sato(g, sigmas=[1, 1.5], black_ridges=False))
    # sapma maskesi: kutuyu, yerel arka plandan gerçekten sapan piksellerle sınırlamak için (DoG haleleri kutuyu şişirmesin)
    dev = np.abs(cv2.GaussianBlur(f, (0, 0), 1.0) - cv2.medianBlur(img, 31).astype(np.float32))
    return {"blob": _z(blob), "patch": _z(patch), "ridge": _z(ridge), "dev": _z(dev)}


def mask_from(M, thr=DEFAULT_THR, min_area=20):
    m = np.zeros(M["blob"].shape, np.uint8)
    for k, t in thr.items():
        m |= (M[k] > t).astype(np.uint8)
    m = cv2.dilate(m, np.ones((3, 3), np.uint8)) & (M["dev"] > DEV_THR).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    keep = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= min_area]
    out = np.isin(lab, keep).astype(np.uint8)
    return out, [(int(st[i, 0]), int(st[i, 1]), int(st[i, 0] + st[i, 2]), int(st[i, 1] + st[i, 3])) for i in keep]


def locate(img, thr=DEFAULT_THR, M=None):
    M = maps(img) if M is None else M
    m, boxes = mask_from(M, thr)
    if not boxes:
        return None, m
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)), m


def features(img, thr=DEFAULT_THR):
    M = maps(img)
    f = []
    for k in ("blob", "patch", "ridge"):
        z = M[k]
        f += [float(np.percentile(z, 99)), float(np.percentile(z, 99.9)), float(z.max()), float((z > thr[k]).mean())]
    # işaret: kusur koyu mu açık mı (DoG işaretli)
    fl = img.astype(np.float32); d = cv2.GaussianBlur(fl, (0, 0), 1.5) - cv2.GaussianBlur(fl, (0, 0), 10)
    f += [float(d.min()), float(d.max())]
    # yönlü gradyan
    gx = cv2.Sobel(d, cv2.CV_32F, 1, 0); gy = cv2.Sobel(d, cv2.CV_32F, 0, 1)
    mag = np.hypot(gx, gy); ang = np.arctan2(gy, gx) % np.pi
    h, _ = np.histogram(ang[mag > np.percentile(mag, 97)], bins=8, range=(0, np.pi)); h = h / (h.sum() + 1e-6)
    f += [float(h.max()), float(-(h * np.log(h + 1e-9)).sum())]
    # şekil (en büyük bileşen)
    m, boxes = mask_from(M, thr)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    if n <= 1:
        f += [0.0] * 6
    else:
        i = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA])); comp = (lab == i).astype(np.uint8)
        area = float(comp.sum()); w, hh = st[i, 2], st[i, 3]
        cnts, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        per = cv2.arcLength(cnts[0], True); hull = cv2.convexHull(cnts[0])
        f += [area, max(w, hh) / (min(w, hh) + 1), per**2 / (4 * np.pi * area + 1e-6), area / (cv2.contourArea(hull) + 1e-6),
              float(n - 1), float(d[comp > 0].mean())]
    lbp = local_binary_pattern(img, 8, 1, "uniform")
    hl, _ = np.histogram(lbp, bins=10, range=(0, 10)); f += list(hl / hl.sum())
    return np.array(f, np.float32)


FEATURE_NAMES = ([f"{k}_{s}" for k in ("blob", "patch", "ridge") for s in ("p99", "p999", "max", "frac")] +
                 ["dog_min", "dog_max", "ori_peak", "ori_entropy", "area", "aspect", "compactness", "solidity", "n_comp", "mean_contrast"] +
                 [f"lbp{i}" for i in range(10)])


def iou(a, b):
    if a is None or b is None:
        return 0.0
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)
