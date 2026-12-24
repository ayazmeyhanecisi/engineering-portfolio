"""Tek parametre kaynağı. Birimler: mm, N, MPa, kg, s.

Yük ve malzeme değerleri TASARIM VARSAYIMIDIR (ölçüm değil); raporda aynen listelenir.
Kendi motor/filament veri sayfanla güncelleyip `python run_all.py` ile her şeyi yeniden üret.
"""
from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class Material:
    key: str
    name: str
    E: float          # Elastisite modülü [MPa]
    sigma_y: float    # Akma / çekme dayanımı [MPa]
    rho: float        # Yoğunluk [kg/mm^3]
    nu: float         # Poisson oranı
    k_proc: float     # İmalat düşürme katsayısı (FDM katman yapışması vb.)
    min_wall: float   # Minimum et kalınlığı [mm]
    process: str


MATERIALS = {
    "al6061": Material("al6061", "Al 6061-T6 (CNC)", 68_900, 276, 2.70e-6, 0.33, 1.00, 1.5, "CNC freze"),
    "petg":   Material("petg", "PETG (FDM)", 2_000, 50, 1.27e-6, 0.38, 0.60, 1.6, "FDM 3D baskı"),
    "pacf":   Material("pacf", "PA12-CF (FDM)", 4_500, 60, 1.15e-6, 0.35, 0.60, 1.6, "FDM 3D baskı"),
}


@dataclass(frozen=True)
class Loads:
    T_max: float = 12.0        # Motor+pervane maks. itki [N] (2207 motor + 5" pervane sınıfı, varsayım)
    Q_max: float = 150.0       # Motor reaksiyon torku [N·mm] (varsayım)
    n: float = 2.0             # Yük katsayısı (manevra/titreşim/sert iniş)
    m_motor: float = 0.036     # Motor + pervane + somun kütlesi [kg]
    SF: float = 1.5            # Akmaya karşı emniyet katsayısı (faktörlü yük üstüne)
    SF_buckling: float = 2.0   # Kanat (rib) yerel burkulma emniyeti


@dataclass(frozen=True)
class Requirements:
    tilt_max_deg: float = 1.0  # Tasarım yükünde motor ekseninin maks. eğilmesi [°]
    f1_min: float = 150.0      # Birinci doğal frekans alt sınırı [Hz]


@dataclass(frozen=True)
class Geometry:
    L: float = 80.0            # Kök yüzeyi → motor merkezi kol boyu [mm]
    L_root: float = 15.0       # Gövdeye bağlanan kök bloğu boyu [mm]
    D_pad: float = 30.0        # Motor tablası çapı [mm]
    D_motor: float = 28.0      # Motor stator tabanı çapı – kanat buraya giremez [mm]
    motor_clearance: float = 0.5
    w_root_min: float = 20.0   # Kök bloğu min. genişliği (2×M3) [mm]
    motor_bolt_a: float = 16.0  # 2207 motor cıvata deseni [mm]
    motor_bolt_b: float = 19.0
    d_bolt: float = 3.2        # M3 boşluk deliği [mm]
    d_shaft: float = 8.0       # Mil/klips boşluğu [mm]
    root_bolt_pitch: float = 8.0  # Kök M3 deliklerinin x aralığı [mm]


# Tasarım değişkeni sınırları [mm]
BOUNDS_T = {"w": (10.0, 30.0), "t": (1.5, 6.0), "b": (1.5, 6.0), "h": (0.0, 20.0), "tp": (2.5, 8.0)}
# Referans: kanatsız dolu dikdörtgen kesit (w x t), t serbest; tabla kalınlığı da optimize edilir
BOUNDS_RECT = {"w": (6.0, 30.0), "t": (1.5, 25.0), "tp": (2.5, 8.0)}

LOADS = Loads()
REQ = Requirements()
GEOM = Geometry()


def as_dict():
    return {
        "materials": {k: asdict(v) for k, v in MATERIALS.items()},
        "loads": asdict(LOADS),
        "requirements": asdict(REQ),
        "geometry": asdict(GEOM),
        "bounds_T": BOUNDS_T,
        "bounds_rect": BOUNDS_RECT,
    }
