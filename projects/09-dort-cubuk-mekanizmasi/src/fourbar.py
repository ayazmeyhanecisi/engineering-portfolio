"""Dört çubuk mekanizması: Freudenstein sentezi (fonksiyon üreteci), konum/hız/ivme analizi, Grashof, iletim açısı.

Uzuvlar: a = krank (giriş), b = biyel, c = çıkış kolu (sarkaç), d = sabit uzuv. θ2 giriş, θ4 çıkış açısı (sabit uzuvdan, saat tersi).
Freudenstein denklemi: K1·cosθ4 − K2·cosθ2 + K3 = cos(θ2 − θ4), K1 = d/a, K2 = d/c, K3 = (a² − b² + c² + d²)/(2ac).
"""
from __future__ import annotations
import numpy as np


def links_from_K(K, d=1.0):
    K1, K2, K3 = K
    a = d / K1; c = d / K2
    b2 = a**2 + c**2 + d**2 - 2 * a * c * K3
    if b2 <= 0:
        return None
    return a, float(np.sqrt(b2)), c, d


def K_from_links(a, b, c, d):
    return d / a, d / c, (a**2 - b**2 + c**2 + d**2) / (2 * a * c)


def synth_3pt(th2, th4):
    """Üç duyarlılık noktası → doğrusal 3×3 sistem."""
    A = np.c_[np.cos(th4), -np.cos(th2), np.ones(3)]
    return np.linalg.solve(A, np.cos(th2 - th4))


def theta4(a, b, c, d, th2, branch=+1):
    """Kapalı-form çıkış açısı (Norton Eş. 4.10): A t² + B t + C = 0, t = tan(θ4/2)."""
    K1, K2, K3 = d / a, d / c, (a**2 - b**2 + c**2 + d**2) / (2 * a * c)
    A = np.cos(th2) - K1 - K2 * np.cos(th2) + K3
    B = -2 * np.sin(th2)
    C = K1 - (K2 + 1) * np.cos(th2) + K3
    disc = B**2 - 4 * A * C
    if np.any(disc < 0):
        return None
    return 2 * np.arctan2(-B + branch * np.sqrt(disc), 2 * A)


def theta3(a, b, c, d, th2, th4):
    return np.arctan2(c * np.sin(th4) - a * np.sin(th2), d + c * np.cos(th4) - a * np.cos(th2))


def velocities(a, b, c, th2, th3, th4, w2):
    w3 = a * w2 / b * np.sin(th4 - th2) / np.sin(th3 - th4)
    w4 = a * w2 / c * np.sin(th2 - th3) / np.sin(th4 - th3)
    return w3, w4


def transmission_angle(th3, th4):
    mu = np.abs(th4 - th3) % (2 * np.pi)
    mu = np.where(mu > np.pi, 2 * np.pi - mu, mu)
    return np.where(mu > np.pi / 2, np.pi - mu, mu)


def grashof(a, b, c, d):
    L = sorted([a, b, c, d]); S, P, Q, Lg = L
    return {"grashof": S + Lg <= P + Q, "S+L": S + Lg, "P+Q": P + Q, "crank_is_shortest": min(a, b, c, d) == a}


def chebyshev(n, lo, hi):
    j = np.arange(1, n + 1)
    return (lo + hi) / 2 - (hi - lo) / 2 * np.cos((2 * j - 1) * np.pi / (2 * n))


def newton_loop(a, b, c, d, th2, guess):
    """Bağımsız kontrol: vektör döngüsü a e^{iθ2} + b e^{iθ3} − c e^{iθ4} − d = 0'ı Newton–Raphson ile çöz."""
    th3, th4 = guess
    for _ in range(50):
        f = np.array([a * np.cos(th2) + b * np.cos(th3) - c * np.cos(th4) - d, a * np.sin(th2) + b * np.sin(th3) - c * np.sin(th4)])
        J = np.array([[-b * np.sin(th3), c * np.sin(th4)], [b * np.cos(th3), -c * np.cos(th4)]])
        dx = np.linalg.solve(J, -f); th3 += dx[0]; th4 += dx[1]
        if np.linalg.norm(dx) < 1e-14:
            break
    return th3, th4
