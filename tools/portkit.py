"""Ortak kit: grafik stili ve PDF teknik rapor yardımcıları.

Kullanım (proje içinden):
    sys.path.insert(0, str(PORTFOY / "tools")); import portkit as pk
Kural: bu kit hiçbir sayı üretmez; tüm sayılar projenin results.json dosyasından gelir.
"""
from __future__ import annotations
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.image as mpimg
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import FancyBboxPatch

# ---------------------------------------------------------------- renkler (dataviz varsayılan paleti, sabit sıra)
S1, S2, S3, S4, S5 = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"
SERIES = [S1, S2, S3, S4, S5]
INK, INK2, GRID, NAVY = "#191919", "#666666", "#e6e6e6", "#0e3d7e"
GOOD, CRIT = "#0aac23", "#dc3c3d"
SEQ = LinearSegmentedColormap.from_list("seq_blue", ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"])
DIV = LinearSegmentedColormap.from_list("div", ["#1757ac", "#6aabf1", "#efefef", "#f18a59", "#c4470f"])
DPI = 200


def use_style():
    plt.rcParams.update({
        "font.family": ["Arial", "Segoe UI Symbol"], "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK2,
        "xtick.color": INK2, "ytick.color": INK2, "axes.titlecolor": INK, "axes.titlesize": 10.5,
        "axes.titlelocation": "left", "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
        "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True, "legend.frameon": False,
        "lines.linewidth": 2, "savefig.facecolor": "white",
    })


def save(fig, path):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(); fig.savefig(path, dpi=DPI); plt.close(fig)
    return path


def tr(v, n=1):
    """Türkçe ondalık (virgül)."""
    return f"{v:,.{n}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def en(v, n=1):
    return f"{v:,.{n}f}"


def load_results(root: Path):
    return json.loads((root / "outputs" / "results.json").read_text(encoding="utf-8"))


def write_results(root: Path, obj):
    import numpy as np

    def conv(o):
        if isinstance(o, dict):
            return {str(k): conv(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [conv(v) for v in o]
        if isinstance(o, np.ndarray):
            return conv(o.tolist())
        if isinstance(o, (np.floating, np.integer, np.bool_)):
            return o.item()
        if isinstance(o, float) and (o != o):
            return None
        return o
    p = root / "outputs" / "results.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(conv(obj), indent=2, ensure_ascii=False), encoding="utf-8")
    return p


# ---------------------------------------------------------------- PDF rapor
class Report:
    def __init__(self, path, title, subtitle, footer):
        from reportlab.lib import colors
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        fd = Path("C:/Windows/Fonts")
        for name, f in (("Body", "arial.ttf"), ("Body-Bold", "arialbd.ttf"), ("Body-Italic", "ariali.ttf")):
            try:
                pdfmetrics.getFont(name)
            except KeyError:
                pdfmetrics.registerFont(TTFont(name, str(fd / f)))
        pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body-Italic")
        self.c = colors
        self.BLUE, self.INK, self.INK2, self.RULE = (colors.HexColor(h) for h in ("#1757ac", INK, INK2, "#d9d9d9"))
        P = ParagraphStyle
        self.st = {
            "title": P("t", fontName="Body-Bold", fontSize=17, leading=21, textColor=self.INK),
            "sub": P("s", fontName="Body", fontSize=9.5, leading=13, textColor=self.INK2),
            "h1": P("h1", fontName="Body-Bold", fontSize=12, leading=15, textColor=self.BLUE, spaceBefore=8, spaceAfter=3),
            "body": P("b", fontName="Body", fontSize=9, leading=12.6, textColor=self.INK),
            "small": P("sm", fontName="Body", fontSize=7.8, leading=10, textColor=self.INK2),
            "cell": P("c", fontName="Body", fontSize=7.8, leading=9.6, textColor=self.INK),
            "cellb": P("cb", fontName="Body-Bold", fontSize=7.8, leading=9.6, textColor=colors.white),
            "kpi": P("k", fontName="Body-Bold", fontSize=15, leading=18, textColor=self.BLUE),
            "kpil": P("kl", fontName="Body", fontSize=7.8, leading=9.5, textColor=self.INK2),
        }
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        self.A4, self.mm = A4, mm
        self.W = A4[0] - 30 * mm
        self.path, self.footer, self.story = Path(path), footer, []
        self.title(title, subtitle)

    def P(self, text, style="body"):
        from reportlab.platypus import Paragraph
        return Paragraph(text, self.st[style])

    def title(self, t, s):
        from reportlab.platypus import Spacer
        self.story += [self.P(t, "title"), Spacer(1, 3), self.P(s, "sub"), Spacer(1, 8)]

    def h1(self, t):
        self.story.append(self.P(t, "h1"))

    def p(self, t, style="body"):
        self.story.append(self.P(t, style))

    def space(self, h=4):
        from reportlab.platypus import Spacer
        self.story.append(Spacer(1, h))

    def kpis(self, items):
        from reportlab.platypus import Table, TableStyle
        n = len(items)
        t = Table([[self.P(a, "kpi") for a, _ in items], [self.P(b, "kpil") for _, b in items]], colWidths=[self.W / n] * n)
        t.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 1.2, self.BLUE), ("TOPPADDING", (0, 0), (-1, -1), 3)]))
        self.story += [t]
        self.space(6)

    def table(self, data, widths=None, header=True):
        from reportlab.platypus import Table, TableStyle
        widths = widths or [self.W / len(data[0])] * len(data[0])
        widths = [w * self.W if w <= 1.0 else w for w in widths]
        rows = [[self.P(str(c), "cellb" if (header and i == 0) else "cell") for c in r] for i, r in enumerate(data)]
        t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
        style = [("GRID", (0, 0), (-1, -1), 0.4, self.RULE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                 ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
        if header:
            style.append(("BACKGROUND", (0, 0), (-1, 0), self.BLUE))
        for i in range(1, len(data)):
            if i % 2 == 0:
                style.append(("BACKGROUND", (0, i), (-1, i), self.c.HexColor("#f4f7fb")))
        t.setStyle(TableStyle(style))
        self.story.append(t)

    def _img(self, path, frac):
        from reportlab.platypus import Image
        from PIL import Image as PI
        w, h = PI.open(path).size
        width = frac * self.W
        return Image(str(path), width=width, height=width * h / w)

    def img(self, path, frac=0.9):
        self.story.append(self._img(path, frac))

    def imgs(self, paths, fracs=None):
        from reportlab.platypus import Table
        fracs = fracs or [0.98 / len(paths)] * len(paths)
        self.story.append(Table([[self._img(p, f) for p, f in zip(paths, fracs)]],
                                colWidths=[f * self.W + 2 for f in fracs]))

    def pagebreak(self):
        from reportlab.platypus import PageBreak
        self.story.append(PageBreak())

    def build(self):
        from reportlab.platypus import SimpleDocTemplate
        mm, A4 = self.mm, self.A4

        def hf(c, doc):
            c.saveState(); c.setFont("Body", 7.5); c.setFillColor(self.INK2)
            c.drawString(15 * mm, 10 * mm, self.footer)
            c.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Sayfa {doc.page}")
            c.setStrokeColor(self.RULE); c.line(15 * mm, 13 * mm, A4[0] - 15 * mm, 13 * mm); c.restoreState()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        doc = SimpleDocTemplate(str(self.path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                                topMargin=14 * mm, bottomMargin=17 * mm, title=self.footer)
        doc.build(self.story, onFirstPage=hf, onLaterPages=hf)
        from pypdf import PdfReader
        return len(PdfReader(self.path).pages)
