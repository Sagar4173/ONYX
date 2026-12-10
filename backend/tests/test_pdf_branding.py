"""Regression tests for the brand mark drawn into the report PDF.

The PDF used to set the word "ONYX" in Times-Bold, which meant the document a
customer downloads or receives by email carried a typographic guess instead of
the lockup. These tests pin the vector ring, the embedded Instrument Serif
wordmark, and the exact lockup metrics the website uses.
"""

import pytest

from utils.pdf_generator import (
    _BRAND_FONT,
    _BRAND_FONT_PATH,
    _CAP_HEIGHT_RATIO,
    _LOCKUP_GAP,
    _WORDMARK_ORIGINS,
    _WORDMARK_WIDTH,
    _BrandLockup,
    _draw_lockup,
)


class _RecordingCanvas:
    """Captures the drawing calls _draw_lockup makes."""

    def __init__(self):
        self.strings = []
        self.circles = []
        self.paths = []
        self.lines = []
        self.fonts = []
        self._points = []

    # -- path building -----------------------------------------------------
    def beginPath(self):
        self._points = []
        return self

    def moveTo(self, x, y):
        self._points.append((x, y))

    def lineTo(self, x, y):
        self._points.append((x, y))

    def close(self):
        pass

    def drawPath(self, path, stroke=1, fill=0):
        self.paths.append(list(self._points))

    def circle(self, x, y, radius, stroke=1, fill=0):
        self.circles.append((x, y, radius))

    def line(self, x1, y1, x2, y2):
        self.lines.append((x1, y1, x2, y2))

    def drawString(self, x, y, text):
        self.strings.append((x, y, text))

    def setFont(self, name, size):
        self.fonts.append((name, size))

    # -- no-ops ------------------------------------------------------------
    def setFillColor(self, *args):
        pass

    def setStrokeColor(self, *args):
        pass

    def setLineWidth(self, *args):
        pass

    def saveState(self):
        pass

    def restoreState(self):
        pass


def _draw(font_size=42, x=0, baseline=0, **overrides):
    canvas = _RecordingCanvas()
    options = {
        "word_color": "word",
        "ring_color": "ring",
        "bg_color": "bg",
        "light": "light",
        "dark": "dark",
        "mini": False,
        "edge": "edge",
        "seam": "seam",
    }
    options.update(overrides)
    ring_size = _draw_lockup(canvas, x, baseline, font_size, **options)
    return canvas, ring_size


def _bbox(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


class TestBrandFont:
    def test_brand_font_is_embedded_and_has_cap_height_of_072_em(self):
        from reportlab.pdfbase import pdfmetrics

        from utils.pdf_generator import _register_brand_font

        name = _register_brand_font()
        face = pdfmetrics.getFont(name).face

        assert name == _BRAND_FONT
        assert _BRAND_FONT_PATH.exists(), "the OFL font must ship with the backend"
        assert face.unitsPerEm == 1000
        assert face.capHeight == 720

    def test_wordmark_is_set_in_the_brand_face(self):
        canvas, _ = _draw(font_size=42)

        assert canvas.fonts == [(_BRAND_FONT, 42)]
        assert [text for _, _, text in canvas.strings] == ["N", "Y", "X"]


class TestLockupGeometry:
    def test_ring_is_sized_to_the_cap_height(self):
        _, ring_size = _draw(font_size=42)

        assert ring_size == pytest.approx(42 * _CAP_HEIGHT_RATIO)

    def test_ring_sits_on_the_baseline_and_reaches_the_cap_line(self):
        x, baseline = 50, 700
        canvas, ring_size = _draw(x=x, baseline=baseline)

        left, bottom, right, top = _bbox(canvas.paths[0])

        assert bottom == pytest.approx(baseline)
        assert top == pytest.approx(baseline + ring_size)
        assert left == pytest.approx(x)
        assert right == pytest.approx(x + ring_size)

    def test_hole_is_punched_through_the_centre_of_the_ring(self):
        x, baseline = 50, 700
        canvas, ring_size = _draw(x=x, baseline=baseline)

        assert len(canvas.circles) == 1
        cx, cy, radius = canvas.circles[0]

        assert (cx, cy) == pytest.approx((x + ring_size / 2, baseline + ring_size / 2))
        assert radius == pytest.approx(17.5 / 48 * ring_size)


class TestLockupComposition:
    def test_wordmark_starts_after_the_ring_and_is_only_nyx(self):
        x, baseline, font_size = 50, 700, 42
        canvas, ring_size = _draw(x=x, baseline=baseline, font_size=font_size)

        word_x = x + ring_size + font_size * _LOCKUP_GAP
        expected = [
            (word_x + font_size * origin / 1000.0, baseline, glyph)
            for glyph, origin in zip("NYX", _WORDMARK_ORIGINS)
        ]

        assert [text for _, _, text in canvas.strings] == ["N", "Y", "X"]
        for (draw_x, draw_y, _), (want_x, want_y, _) in zip(canvas.strings, expected):
            assert draw_x == pytest.approx(want_x)
            assert draw_y == pytest.approx(want_y)

    def test_wordmark_uses_the_kerned_svg_origins(self):
        _, ring_size = _draw(font_size=42)

        n_y_advance, y_x_advance = (
            (_WORDMARK_ORIGINS[1] - _WORDMARK_ORIGINS[0]) / 1000 * 42,
            (_WORDMARK_ORIGINS[2] - _WORDMARK_ORIGINS[1]) / 1000 * 42,
        )

        # The outlined SVG kerns N-Y tighter than the raw advance; the PDF must
        # use the same origins instead of ReportLab's unkerned string layout.
        assert n_y_advance == pytest.approx(21.756)
        assert y_x_advance == pytest.approx(18.018)
        assert ring_size > 0

    def test_large_mark_carries_the_split_facet(self):
        canvas, _ = _draw(mini=False)

        # Outer ring + light facet + dark facet.
        assert len(canvas.paths) == 3
        assert len(canvas.lines) == 2, "seam and brass edge strokes"

    def test_small_mark_uses_the_single_cut(self):
        canvas, _ = _draw(mini=True)

        # Outer ring + one facet: the seam would be sub-pixel noise at this size.
        assert len(canvas.paths) == 2
        assert len(canvas.lines) == 1, "only the brass edge stroke"


class TestCoverLockupFlowable:
    def test_flowable_height_is_the_ring(self):
        flowable = _BrandLockup(
            42,
            word_color="w",
            ring_color="r",
            bg_color="b",
            light="l",
            dark="d",
            edge="e",
            seam="s",
        )
        width, height = flowable.wrap(400, 400)

        assert height == pytest.approx(flowable.ring_size)
        assert width == pytest.approx(
            flowable.ring_size + 42 * _LOCKUP_GAP + 42 * _WORDMARK_WIDTH / 1000.0
        )

    def test_flowable_draws_the_lockup(self):
        flowable = _BrandLockup(
            42,
            word_color="w",
            ring_color="r",
            bg_color="b",
            light="l",
            dark="d",
            edge="e",
            seam="s",
        )
        flowable.canv = _RecordingCanvas()
        flowable.draw()

        assert [text for _, _, text in flowable.canv.strings] == ["N", "Y", "X"]
        assert len(flowable.canv.paths) == 3
