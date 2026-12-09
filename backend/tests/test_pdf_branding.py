"""Regression tests for the brand mark drawn into the report PDF.

The PDF used to set the word "ONYX" in Times-Bold, which meant the document a
customer downloads or receives by email carried a typographic guess instead of
the lockup. These tests pin the vector mark: the ring is the O, it is sized to
the cap height, and it is drawn as paths rather than as a letter.
"""

import pytest

from utils.pdf_generator import _CAP_HEIGHT_RATIO, _LOCKUP_GAP, _BrandLockup, _draw_lockup


class _RecordingCanvas:
    """Captures the drawing calls _draw_lockup makes."""

    def __init__(self):
        self.strings = []
        self.circles = []
        self.paths = []
        self.lines = []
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

    def setFont(self, *args):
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

        assert len(canvas.strings) == 1
        draw_x, draw_y, text = canvas.strings[0]

        assert text == "NYX", "the ring is the O, so the O must not be drawn twice"
        assert draw_y == pytest.approx(baseline)
        assert draw_x == pytest.approx(x + ring_size + font_size * _LOCKUP_GAP)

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
        assert width > flowable.ring_size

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

        assert flowable.canv.strings[0][2] == "NYX"
        assert len(flowable.canv.paths) == 3
