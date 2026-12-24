# Pressure Vessel — ASME VIII-1 Sizing, Lamé vs Thin-Wall, and an Axisymmetric FEM from Scratch
# Basınçlı Kap — ASME VIII-1 Boyutlandırma, Lamé ↔ İnce Cidar ve Eksenel Simetrik FEM

![lin](outputs/figures/06_dogrusallastirma.png)

## English
Air receiver, Ø1,000 mm, 2.0 MPa. ASME VIII-1 shell/head thicknesses and head-type mass comparison; thin-wall error map vs Lamé;
an axisymmetric P2 finite-element solver written with scikit-fem (verified against Lamé, max error 0.002 %); cylinder–hemisphere junction
with through-thickness stress linearisation (ASME VIII-2 Annex 5-A approach): P_L = 137 MPa, P_L+P_b = 186 MPa ≤ 1.5S.
The peak at the re-entrant corner keeps growing with refinement (+21 %), i.e. it is a singularity, not a design value.

## Türkçe
Silindir 10 mm, yarım küre kafa 6 mm; birleşimde doğrusallaştırılmış gerilmeler sınırlar içinde.

```powershell
pip install numpy scipy matplotlib scikit-fem gmsh reportlab pytest
pytest -q tests; python run_all.py
```
