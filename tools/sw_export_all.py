"""Convert every project STEP file to SOLIDWORKS part + drawing (see sw_export.py)."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from sw_export import export  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..", "projects")
JOBS = [
    ("01-iha-motor-kolu-braketi", "braket_al6061_T", "İHA braketi - T kesit", "Al 6061-T6"),
    ("01-iha-motor-kolu-braketi", "braket_al6061_rect", "İHA braketi - dikdörtgen kesit", "Al 6061-T6"),
    ("01-iha-motor-kolu-braketi", "braket_pacf_T", "İHA braketi - T kesit", "PA-CF"),
    ("01-iha-motor-kolu-braketi", "braket_pacf_rect", "İHA braketi - dikdörtgen kesit", "PA-CF"),
    ("01-iha-motor-kolu-braketi", "braket_petg_T", "İHA braketi - T kesit", "PETG"),
    ("01-iha-motor-kolu-braketi", "braket_petg_rect", "İHA braketi - dikdörtgen kesit", "PETG"),
    ("07-duz-disli-kademesi", "pinyon", "Düz dişli - pinyon", "Çelik"),
    ("07-duz-disli-kademesi", "disli", "Düz dişli - çark", "Çelik"),
    ("08-kam-izleyici-mekanizmasi", "kam", "Disk kam", ""),
    ("11-kanatcikli-isi-alici", "isi_alici", "Kanatçıklı ısı alıcı", "Alüminyum"),
]

if __name__ == "__main__":
    only = set(sys.argv[1:])
    for proj, name, title, mat in JOBS:
        if only and name not in only:
            continue
        out = os.path.abspath(os.path.join(ROOT, proj, "outputs"))
        try:
            export(os.path.join(out, "cad", name + ".step"), os.path.join(out, "solidworks"), title, mat)
        except Exception as ex:  # keep going, report at the end
            print(f"FAIL {name}: {ex}")
        sys.stdout.flush()
