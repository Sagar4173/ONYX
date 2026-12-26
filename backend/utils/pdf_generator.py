"""
PDF Report Generator Utility for ONYX Security Intelligence Platform

Generates the same professional PDF report used by the Download PDF button.
Can be called from both the API route (download endpoint) and the notification
service (email attachment).
"""
import io
import logging
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Optional

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable

from utils.log_sanitization import sanitize_log_value
from utils.report_data import build_report_data

logger = logging.getLogger(__name__)


def _xml_escape(value: str) -> str:
    """Escape XML markup characters without importing an XML parser module."""
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _text(value) -> str:
    """Escape untrusted report content before it enters a ReportLab Paragraph."""
    return _xml_escape(str(value if value is not None else "")).replace("\n", "<br/>")


# ---- Brand mark ------------------------------------------------------------
# The mark is an octagonal ring with a brass facet cut into the upper-right
# edge. The geometry below is the same 48x48 grid the frontend SVG uses, so the
# PDF, the app, and the email lockup resolve to one silhouette.
_RING_GRID = 48.0
_RING_INNER_RADIUS = 17.5
_RING_CENTER = (32.0, 32.0)
_RING_OUTER = ((32, 8), (49, 15), (56, 32), (49, 49), (32, 56), (15, 49), (8, 32), (15, 15))
_FACET_LIGHT = ((49, 15), (52.5, 23.5), (46.9, 25.8), (44.37, 19.63))
_FACET_DARK = ((52.5, 23.5), (56, 32), (49.5, 32), (46.9, 25.8))
_FACET_MINI = ((49, 15), (56, 32), (49.5, 32), (44.37, 19.63))

# Instrument Serif is the brand display face. Its cap height is 720/1000em, so
# the 0.72em ring sits exactly on the cap line and the lockup matches the web.
_BRAND_FONT = "InstrumentSerif"
_BRAND_FONT_PATH = (
    Path(__file__).resolve().parent.parent / "assets" / "fonts" / "InstrumentSerif-Regular.ttf"
)

_CAP_HEIGHT_RATIO = 0.72
_LOCKUP_GAP = 0.055  # em between the ring and NYX, as in OnyxLockup
# Kerned glyph origins from public/onyx-logo.svg, in 1/1000em units. Drawing the
# letters at these origins reproduces the outlined wordmark even though
# ReportLab does not apply GPOS kerning.
_WORDMARK_GLYPHS = ("N", "Y", "X")
_WORDMARK_ORIGINS = (0.0, 518.0, 947.0)
_WORDMARK_WIDTH = 1474.0


@lru_cache(maxsize=1)
def _register_brand_font() -> str:
    """Register the bundled brand font once and return its ReportLab name."""
    pdfmetrics.registerFont(TTFont(_BRAND_FONT, str(_BRAND_FONT_PATH)))
    return _BRAND_FONT


def _draw_wordmark(canvas, x, baseline, font_size, color):
    """Draw the kerned NYX wordmark with the left edge of the N at ``x``."""
    canvas.setFont(_register_brand_font(), font_size)
    canvas.setFillColor(color)
    scale = font_size / 1000.0
    for glyph, origin in zip(_WORDMARK_GLYPHS, _WORDMARK_ORIGINS):
        canvas.drawString(x + origin * scale, baseline, glyph)


def _draw_brand_ring(canvas, x, y, size, *, ring_color, bg_color, light, dark, mini, edge, seam):
    """Draw the ONYX ring with its lower-left corner at (x, y).

    ReportLab has no even-odd fill, so the hole is punched with the page
    background. Facets are painted after that punch, which preserves the small
    overlap into the hole that the SVG has, and the strokes go on last.
    """
    scale = size / _RING_GRID

    def at(point):
        return (x + (point[0] - 8.0) * scale, y + (56.0 - point[1]) * scale)

    def fill_polygon(points, color):
        path = canvas.beginPath()
        path.moveTo(*at(points[0]))
        for point in points[1:]:
            path.lineTo(*at(point))
        path.close()
        canvas.setFillColor(color)
        canvas.drawPath(path, stroke=0, fill=1)

    canvas.saveState()

    fill_polygon(_RING_OUTER, ring_color)

    center_x, center_y = at(_RING_CENTER)
    canvas.setFillColor(bg_color)
    canvas.circle(center_x, center_y, _RING_INNER_RADIUS * scale, stroke=0, fill=1)

    if mini:
        fill_polygon(_FACET_MINI, light)
    else:
        fill_polygon(_FACET_LIGHT, light)
        fill_polygon(_FACET_DARK, dark)
        canvas.setStrokeColor(seam)
        canvas.setLineWidth(max(0.2, 0.55 * scale))
        canvas.line(*at((52.5, 23.5)), *at((46.9, 25.8)))

    canvas.setStrokeColor(edge)
    canvas.setLineWidth(max(0.25, 0.8 * scale))
    canvas.line(*at((49, 15)), *at((56, 32)))

    canvas.restoreState()


def _draw_lockup(
    canvas,
    x,
    baseline,
    font_size,
    *,
    word_color,
    ring_color,
    bg_color,
    light,
    dark,
    mini,
    edge,
    seam,
):
    """Draw the ring-as-O lockup with the ring's bottom edge on ``baseline``.

    The ring is set to the cap height of Instrument Serif (0.72em) so its top
    lands on the cap line and its bottom on the baseline, which is how
    OnyxLockup sets it on the website and in the email header. The wordmark is
    the real brand face, drawn at the same kerned origins as the outlined SVG.
    """
    ring_size = font_size * _CAP_HEIGHT_RATIO

    _draw_brand_ring(
        canvas,
        x,
        baseline,
        ring_size,
        ring_color=ring_color,
        bg_color=bg_color,
        light=light,
        dark=dark,
        mini=mini,
        edge=edge,
        seam=seam,
    )

    _draw_wordmark(
        canvas,
        x + ring_size + font_size * _LOCKUP_GAP,
        baseline,
        font_size,
        word_color,
    )
    return ring_size


class _BrandLockup(Flowable):
    """The ring set as the O of the wordmark, drawn as live vector artwork.

    Used on the report cover, where the mark has to sit on the obsidian
    background at wordmark scale.
    """

    def __init__(
        self,
        font_size,
        *,
        word_color,
        ring_color,
        bg_color,
        light,
        dark,
        edge,
        seam,
    ):
        super().__init__()
        self.font_size = font_size
        self.word_color = word_color
        self.ring_color = ring_color
        self.bg_color = bg_color
        self.light = light
        self.dark = dark
        self.edge = edge
        self.seam = seam
        self.ring_size = font_size * _CAP_HEIGHT_RATIO
        self.gap = font_size * _LOCKUP_GAP
        self.wordmark_width = font_size * _WORDMARK_WIDTH / 1000.0

    def wrap(self, avail_width, avail_height):
        self.width = self.ring_size + self.gap + self.wordmark_width
        self.height = self.ring_size
        return (self.width, self.height)

    def draw(self):
        _draw_lockup(
            self.canv,
            0,
            0,
            self.font_size,
            word_color=self.word_color,
            ring_color=self.ring_color,
            bg_color=self.bg_color,
            light=self.light,
            dark=self.dark,
            mini=False,
            edge=self.edge,
            seam=self.seam,
        )


async def generate_report_pdf(report_id: str) -> Optional[bytes]:
    """
    Generate the full professional PDF report for a given report/scan ID.

    This reuses the exact same PDF generation logic as the Download PDF button
    on the frontend. It fetches the report from the database and produces a
    complete PDF with cover page, executive summary, risk assessment, findings,
    remediation roadmap, etc.

    Args:
        report_id: The report ID (or scan_id) to generate the PDF for.

    Returns:
        PDF content as bytes, or None if the report was not found or generation failed.
    """
    try:
        from bson import ObjectId

        # Reportlab imports
        from reportlab.lib.colors import HexColor
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import (
            CondPageBreak,
            HRFlowable,
            KeepTogether,
            PageBreak,
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )

        from models.report import ScanReport

        # ---- Fetch report from database ----
        report = None
        report_data = None

        if ObjectId.is_valid(report_id):
            try:
                report = await ScanReport.get(ObjectId(report_id))
            except Exception:
                # Best-effort operation; a recoverable failure must not mask the primary result.
                _ = None

        # Also try finding by scan_id field
        if not report:
            try:
                report = await ScanReport.find_one({"scan_id": report_id})
            except Exception:
                # Best-effort operation; a recoverable failure must not mask the primary result.
                _ = None

        if not report:
            logger.warning(f"Report {sanitize_log_value(report_id)} not found for PDF generation")
            return None

        # Build report_data dict (same structure as the download route)
        report_data = build_report_data(report)

        # Extract findings
        findings = []
        if report_data.get('scan_results'):
            for scan_result in report_data['scan_results']:
                if hasattr(scan_result, 'findings'):
                    if scan_result.findings:
                        for finding in scan_result.findings:
                            if hasattr(finding, 'model_dump'):
                                findings.append(finding.model_dump())
                            elif hasattr(finding, 'dict'):
                                findings.append(finding.dict())
                            else:
                                findings.append(finding)
                else:
                    findings.extend(scan_result.get('findings', []))

        # ---- Generate PDF (same logic as the download route) ----
        pdf_buffer = io.BytesIO()

        # ---- Obsidian & Brass palette ----
        ink = HexColor('#0b0c0d')
        panel = HexColor('#0e1011')
        border_dark = HexColor('#232426')
        paper = HexColor('#f4f1ea')
        paper_alt = HexColor('#ece7db')
        paper_deep = HexColor('#e2dccf')
        paper_card = HexColor('#f8f5ee')
        border_color = HexColor('#d8d2c6')
        bone = HexColor('#e9e7e1')
        white = HexColor('#f4f1ea')
        ink_text = HexColor('#1b1c1e')
        muted = HexColor('#6d6a61')
        faint = HexColor('#8b877c')
        brass = HexColor('#d3a747')
        brass_deep = HexColor('#8a6423')
        critical = HexColor('#9c3d34')
        critical_bg = HexColor('#f3e5e1')
        high = HexColor('#9a5a29')
        high_bg = HexColor('#f5e9dc')
        medium = HexColor('#7d631f')
        medium_bg = HexColor('#f3eed9')
        low = HexColor('#476b4d')
        low_bg = HexColor('#e7eee4')
        info_bg = HexColor('#ece9e2')

        # Keep the original variable names so the report body reads consistently.
        page_width, page_height = A4

        def draw_cover(canvas, doc):
            """Paint the full-bleed obsidian cover before the cover flowables."""
            canvas.saveState()
            canvas.setFillColor(ink)
            canvas.rect(0, 0, page_width, page_height, stroke=0, fill=1)
            canvas.setStrokeColor(brass)
            canvas.setLineWidth(2)
            canvas.line(50, page_height - 36, page_width - 50, page_height - 36)
            canvas.setStrokeColor(border_dark)
            canvas.setLineWidth(0.6)
            canvas.line(50, 52, page_width - 50, 52)
            canvas.restoreState()

        def draw_inner_page(canvas, doc):
            """Paint the bone page and the running report header/footer."""
            page_num = canvas.getPageNumber()
            canvas.saveState()

            canvas.setFillColor(paper)
            canvas.rect(0, 0, page_width, page_height, stroke=0, fill=1)

            # Header rule and wordmark
            canvas.setStrokeColor(brass)
            canvas.setLineWidth(0.75)
            canvas.line(50, page_height - 50, page_width - 50, page_height - 50)

            # Small lockup: the ring is the O, so only NYX is set as text.
            _draw_lockup(
                canvas,
                50,
                page_height - 44,
                8,
                word_color=ink_text,
                ring_color=ink_text,
                bg_color=paper,
                light=brass,
                dark=brass_deep,
                mini=True,
                edge=HexColor('#e0c06d'),
                seam=brass_deep,
            )

            canvas.setFont('Courier', 7)
            canvas.setFillColor(muted)
            canvas.drawRightString(
                page_width - 50, page_height - 44, 'SECURITY INTELLIGENCE PLATFORM'
            )

            # Footer
            canvas.setStrokeColor(border_color)
            canvas.setLineWidth(0.5)
            canvas.line(50, 42, page_width - 50, 42)
            canvas.setFont('Courier', 7)
            canvas.setFillColor(muted)
            canvas.drawString(50, 28, f'PAGE {page_num:02d}')
            canvas.drawCentredString(page_width / 2, 28, 'CONFIDENTIAL')
            canvas.drawRightString(page_width - 50, 28, f'REPORT {report_id[:12].upper()}')

            canvas.restoreState()

        # Create PDF document
        doc = SimpleDocTemplate(
            pdf_buffer,
            pagesize=A4,
            rightMargin=50,
            leftMargin=50,
            topMargin=60,
            bottomMargin=60,
            title=f"ONYX Security Report - {report_data.get('project_name', 'Unknown')}",
            author="ONYX Security Intelligence Platform",
            subject="Security Vulnerability Analysis Report",
            creator="ONYX AI-Powered Security Scanner",
        )

        styles = getSampleStyleSheet()

        cover_tagline_style = ParagraphStyle(
            'CoverTagline', parent=styles['Normal'], fontName='Courier',
            fontSize=8, leading=10, textColor=faint, spaceAfter=0,
        )
        cover_kicker_style = ParagraphStyle(
            'CoverKicker', parent=styles['Normal'], fontName='Courier-Bold',
            fontSize=8, leading=10, textColor=brass, spaceAfter=2,
        )
        cover_title_style = ParagraphStyle(
            'CoverTitle', parent=styles['Heading1'], fontName='Times-Bold',
            fontSize=30, leading=34, textColor=white, spaceAfter=0,
        )
        cover_subtitle_style = ParagraphStyle(
            'CoverSubtitle', parent=styles['Normal'], fontName='Helvetica',
            fontSize=10.5, leading=16, textColor=faint, spaceAfter=0,
        )
        cover_project_style = ParagraphStyle(
            'CoverProject', parent=styles['Normal'], fontName='Times-Roman',
            fontSize=16, leading=20, textColor=bone, spaceAfter=0,
        )
        cover_metric_label_style = ParagraphStyle(
            'CoverMetricLabel', parent=styles['Normal'], fontName='Courier',
            fontSize=7, leading=9, textColor=faint, spaceAfter=0,
        )
        cover_metric_value_style = ParagraphStyle(
            'CoverMetricValue', parent=styles['Normal'], fontName='Times-Bold',
            fontSize=22, leading=24, textColor=white, spaceAfter=0,
        )
        cover_meta_label_style = ParagraphStyle(
            'CoverMetaLabel', parent=styles['Normal'], fontName='Courier',
            fontSize=7, leading=10, textColor=faint, spaceAfter=0,
        )
        cover_meta_value_style = ParagraphStyle(
            'CoverMetaValue', parent=styles['Normal'], fontName='Courier',
            fontSize=8, leading=11, textColor=bone, spaceAfter=0,
        )
        cover_notice_style = ParagraphStyle(
            'CoverNotice', parent=styles['Normal'], fontName='Helvetica',
            fontSize=8, leading=12, textColor=faint, spaceAfter=0,
        )
        toc_title_style = ParagraphStyle(
            'TocTitle', parent=styles['Heading1'], fontName='Times-Bold',
            fontSize=26, leading=30, textColor=ink_text, spaceBefore=4, spaceAfter=0,
        )
        toc_index_style = ParagraphStyle(
            'TocIndex', parent=styles['Normal'], fontName='Courier-Bold',
            fontSize=8, leading=12, textColor=brass_deep, spaceAfter=0,
        )
        toc_item_style = ParagraphStyle(
            'TocItem', parent=styles['Normal'], fontName='Helvetica',
            fontSize=9.5, leading=14, textColor=ink_text, spaceAfter=0,
        )
        eyebrow_style = ParagraphStyle(
            'Eyebrow', parent=styles['Normal'], fontName='Courier-Bold',
            fontSize=7.5, leading=10, textColor=brass_deep, spaceAfter=3,
        )
        heading_style = ParagraphStyle(
            'SectionHeading', parent=styles['Heading1'], fontName='Times-Bold',
            fontSize=21, leading=25, textColor=ink_text, spaceBefore=0, spaceAfter=2,
        )
        subheading_style = ParagraphStyle(
            'SubHeading', parent=styles['Heading3'], fontName='Times-Bold',
            fontSize=12.5, leading=16, textColor=ink_text, spaceBefore=14, spaceAfter=7,
        )
        ai_style = ParagraphStyle(
            'AIAnalysis', parent=styles['Normal'], fontName='Helvetica',
            fontSize=9.5, leading=14, textColor=ink_text, backColor=paper_alt,
            borderColor=border_color, borderWidth=0.6, borderPadding=12,
            spaceBefore=14, spaceAfter=16,
        )
        callout_style = ParagraphStyle(
            'Callout', parent=styles['Normal'], fontName='Helvetica',
            fontSize=9.5, leading=14, textColor=ink_text, backColor=critical_bg,
            borderColor=critical, borderWidth=1, borderPadding=10,
            spaceBefore=14, spaceAfter=16,
        )
        info_style = ParagraphStyle(
            'InfoBox', parent=styles['Normal'], fontName='Helvetica',
            fontSize=9.5, leading=14, textColor=ink_text, backColor=paper_alt,
            borderColor=brass_deep, borderWidth=0.8, borderPadding=10,
            spaceBefore=14, spaceAfter=16,
        )
        normal_style = ParagraphStyle(
            'CustomNormal', parent=styles['Normal'], fontName='Helvetica',
            fontSize=9.5, leading=14, textColor=ink_text, spaceAfter=7,
        )
        table_header_style = ParagraphStyle(
            'TableHeader', parent=styles['Normal'], fontName='Courier-Bold',
            fontSize=7, leading=9, textColor=bone, spaceAfter=0,
        )
        table_label_style = ParagraphStyle(
            'TableLabel', parent=styles['Normal'], fontName='Courier-Bold',
            fontSize=7, leading=10, textColor=muted, spaceAfter=0,
        )
        table_value_style = ParagraphStyle(
            'TableValue', parent=styles['Normal'], fontName='Helvetica',
            fontSize=8.8, leading=12, textColor=ink_text, spaceAfter=0,
        )

        # Build PDF content
        story = []

        def add_section(number: str, title: str) -> None:
            story.append(Paragraph(f'SECTION {number}', eyebrow_style))
            story.append(Paragraph(_text(title), heading_style))
            story.append(
                HRFlowable(
                    width='100%', thickness=1, color=brass,
                    spaceBefore=3, spaceAfter=12, hAlign='LEFT',
                )
            )

        # ---- Key metrics and risk posture ----
        findings_by_severity = report_data.get('findings_by_severity', {}) or {}
        total_findings_count = report_data.get('total_findings', 0) or 0
        critical_count = findings_by_severity.get('critical', 0) or 0
        high_count = findings_by_severity.get('high', 0) or 0
        medium_count = findings_by_severity.get('medium', 0) or 0
        low_count = findings_by_severity.get('low', 0) or 0
        project_name = str(report_data.get('project_name') or 'Unknown Project')

        if total_findings_count == 0:
            security_score = 100
        else:
            penalty = (critical_count * 25) + (high_count * 15) + (medium_count * 5) + (low_count * 1)
            security_score = max(0, 100 - penalty)

        if critical_count > 0:
            risk_level = 'CRITICAL'
            risk_color = critical
            risk_color_bright = HexColor('#d98a80')
            risk_description = 'Immediate action required - critical vulnerabilities detected'
        elif high_count > 3:
            risk_level = 'HIGH'
            risk_color = high
            risk_color_bright = HexColor('#d9a06b')
            risk_description = 'Priority remediation needed - multiple high-severity issues'
        elif high_count > 0:
            risk_level = 'MEDIUM'
            risk_color = medium
            risk_color_bright = HexColor('#d6bd70')
            risk_description = 'Schedule remediation - high-severity issues present'
        elif medium_count > 0:
            risk_level = 'LOW'
            risk_color = low
            risk_color_bright = HexColor('#92b38c')
            risk_description = 'Monitor - minor issues identified'
        else:
            risk_level = 'SECURE'
            risk_color = low
            risk_color_bright = HexColor('#92b38c')
            risk_description = 'Excellent - no significant vulnerabilities detected'

        # ============ COVER PAGE ============
        story.append(Spacer(1, 18))
        story.append(
            _BrandLockup(
                42,
                word_color=white,
                ring_color=white,
                bg_color=ink,
                light=HexColor('#e0c06d'),
                dark=HexColor('#a37128'),
                edge=HexColor('#e0c06d'),
                seam=HexColor('#8a6423'),
            )
        )
        story.append(Spacer(1, 9))
        story.append(Paragraph('SECURITY INTELLIGENCE PLATFORM', cover_tagline_style))
        story.append(Spacer(1, 7))
        story.append(
            HRFlowable(
                width='100%', thickness=1, color=brass,
                spaceBefore=0, spaceAfter=0, hAlign='LEFT',
            )
        )

        story.append(Spacer(1, 96))
        story.append(Paragraph('SECURITY ASSESSMENT REPORT', cover_kicker_style))
        story.append(Spacer(1, 8))
        story.append(Paragraph('Security Vulnerability<br/>Assessment', cover_title_style))
        story.append(Spacer(1, 16))
        story.append(Paragraph(
            'A complete review of the scanned codebase, with severity-ranked findings, '
            'remediation guidance, and compliance context.',
            cover_subtitle_style,
        ))
        story.append(Spacer(1, 12))
        story.append(Paragraph(f'Prepared for <b>{_text(project_name)}</b>', cover_project_style))
        story.append(Spacer(1, 50))

        cover_score_style = ParagraphStyle(
            'CoverScore', parent=cover_metric_value_style, fontSize=24,
            leading=26, textColor=brass,
        )
        cover_risk_style = ParagraphStyle(
            'CoverRisk', parent=cover_metric_value_style, fontSize=15,
            leading=18, textColor=risk_color_bright,
        )
        cover_metrics = [
            [
                Paragraph('SECURITY SCORE', cover_metric_label_style),
                Paragraph('RISK LEVEL', cover_metric_label_style),
                Paragraph('TOTAL FINDINGS', cover_metric_label_style),
                Paragraph('CRITICAL + HIGH', cover_metric_label_style),
            ],
            [
                Paragraph(f'{security_score}<font size="9" color="#8b877c"> / 100</font>', cover_score_style),
                Paragraph(_text(risk_level), cover_risk_style),
                Paragraph(str(total_findings_count), cover_metric_value_style),
                Paragraph(
                    str(critical_count + high_count),
                    cover_metric_value_style if critical_count + high_count == 0
                    else ParagraphStyle('CoverPriority', parent=cover_metric_value_style, textColor=HexColor('#d98a80')),
                ),
            ],
        ]
        cover_table = Table(
            cover_metrics,
            colWidths=[1.5 * inch, 1.55 * inch, 1.45 * inch, 1.5 * inch],
        )
        cover_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), panel),
            ('BOX', (0, 0), (-1, -1), 0.7, border_dark),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, border_dark),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 11),
            ('RIGHTPADDING', (0, 0), (-1, -1), 11),
            ('TOPPADDING', (0, 0), (-1, -1), 12),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ]))
        story.append(cover_table)

        story.append(Spacer(1, 28))
        generated_at = datetime.now().strftime('%B %d, %Y at %H:%M')
        repository_url = report_data.get('git_metadata', {}).get('repository_url', '') or 'Not recorded'
        branch = report_data.get('git_metadata', {}).get('branch', '') or 'Not recorded'
        commit_hash = report_data.get('git_metadata', {}).get('commit_hash', '') or 'Not recorded'

        cover_meta = [
            [
                Paragraph('REPORT ID', cover_meta_label_style),
                Paragraph(_text(report_id), cover_meta_value_style),
                Paragraph('GENERATED', cover_meta_label_style),
                Paragraph(_text(generated_at), cover_meta_value_style),
            ],
            [
                Paragraph('SCAN ID', cover_meta_label_style),
                Paragraph(_text(report_data.get('scan_id') or 'Not recorded'), cover_meta_value_style),
                Paragraph('BRANCH', cover_meta_label_style),
                Paragraph(_text(branch), cover_meta_value_style),
            ],
            [
                Paragraph('REPOSITORY', cover_meta_label_style),
                Paragraph(_text(repository_url), cover_meta_value_style),
                Paragraph('COMMIT', cover_meta_label_style),
                Paragraph(_text(str(commit_hash)[:12]), cover_meta_value_style),
            ],
        ]
        cover_meta_table = Table(
            cover_meta,
            colWidths=[0.8 * inch, 2.6 * inch, 0.8 * inch, 2.7 * inch],
        )
        cover_meta_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ]))
        story.append(cover_meta_table)

        story.append(Spacer(1, 26))
        story.append(
            HRFlowable(
                width='100%', thickness=0.5, color=border_dark,
                spaceBefore=0, spaceAfter=8, hAlign='LEFT',
            )
        )
        story.append(Paragraph('CONFIDENTIAL', cover_kicker_style))
        story.append(Paragraph(
            'This document contains sensitive security information. '
            'Restrict distribution to authorized personnel and handle it with appropriate care.',
            cover_notice_style,
        ))

        story.append(PageBreak())

        # ============ TABLE OF CONTENTS ============
        story.append(Paragraph('ONYX / REPORT', eyebrow_style))
        story.append(Paragraph('Contents', toc_title_style))
        story.append(
            HRFlowable(
                width='100%', thickness=1, color=brass,
                spaceBefore=5, spaceAfter=10, hAlign='LEFT',
            )
        )
        story.append(Paragraph(
            'A structured record of the security assessment, prepared for review and remediation planning.',
            normal_style,
        ))
        story.append(Spacer(1, 12))

        toc_items = [
            ('01', 'Executive Summary', 'Security posture, scan details, and severity distribution'),
            ('02', 'Risk Assessment', 'Composite score, grade, and risk narrative'),
            ('03', 'Project Information', 'Repository, revision, and scan metadata'),
            ('04', 'Vulnerability Summary', 'Findings broken down by severity'),
            ('05', 'AI-Powered Security Analysis', 'Generated context and recommendations'),
            ('06', 'Scanner Results', 'Scanner status, duration, and finding counts'),
            ('07', 'Detailed Security Findings', 'Finding-level detail and recommended fixes'),
            ('08', 'Remediation Roadmap', 'Prioritized actions and verification guidance'),
            ('09', 'Appendix', 'Glossary, methodology, and confidentiality'),
        ]
        toc_rows = [
            [
                Paragraph(number, toc_index_style),
                Paragraph(
                    f'<b>{_text(title)}</b><br/>'
                    f'<font name="Helvetica" size="8" color="#6d6a61">{_text(description)}</font>',
                    toc_item_style,
                ),
            ]
            for number, title, description in toc_items
        ]
        toc_table = Table(toc_rows, colWidths=[0.5 * inch, 6.0 * inch])
        toc_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 9),
            ('LINEBELOW', (0, 0), (-1, -2), 0.5, border_color),
        ]))
        story.append(toc_table)

        story.append(Spacer(1, 28))
        story.append(Paragraph('REPORT SNAPSHOT', eyebrow_style))
        snapshot_data = [
            [
                Paragraph('PROJECT', cover_meta_label_style),
                Paragraph('REPORT ID', cover_meta_label_style),
                Paragraph('FINDINGS', cover_meta_label_style),
                Paragraph('SECURITY SCORE', cover_meta_label_style),
            ],
            [
                Paragraph(_text(project_name), table_value_style),
                Paragraph(_text(report_id), table_value_style),
                Paragraph(str(total_findings_count), table_value_style),
                Paragraph(f'{security_score} / 100', table_value_style),
            ],
        ]
        snapshot_table = Table(
            snapshot_data,
            colWidths=[1.8 * inch, 1.9 * inch, 1.0 * inch, 1.3 * inch],
        )
        snapshot_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), paper_alt),
            ('BOX', (0, 0), (-1, -1), 0.6, border_color),
            ('INNERGRID', (0, 0), (-1, -1), 0.4, border_color),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 10),
            ('RIGHTPADDING', (0, 0), (-1, -1), 10),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(snapshot_table)

        story.append(PageBreak())

        # ============ SECTION 1: EXECUTIVE SUMMARY ============
        add_section('01', 'Executive Summary')

        quick_stats = [
            ['TOTAL', 'CRITICAL', 'HIGH', 'MEDIUM', 'LOW'],
            [str(total_findings_count), str(critical_count), str(high_count), str(medium_count), str(low_count)],
        ]
        quick_stats_table = Table(
            quick_stats,
            colWidths=[1.5 * inch, 1.35 * inch, 1.35 * inch, 1.35 * inch, 1.35 * inch],
        )
        quick_stats_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ink),
            ('TEXTCOLOR', (0, 0), (-1, 0), bone),
            ('BACKGROUND', (0, 1), (0, 1), paper_alt),
            ('TEXTCOLOR', (0, 1), (0, 1), ink_text),
            ('BACKGROUND', (1, 1), (1, 1), critical if critical_count > 0 else paper_alt),
            ('TEXTCOLOR', (1, 1), (1, 1), white if critical_count > 0 else muted),
            ('BACKGROUND', (2, 1), (2, 1), high if high_count > 0 else paper_alt),
            ('TEXTCOLOR', (2, 1), (2, 1), white if high_count > 0 else muted),
            ('BACKGROUND', (3, 1), (3, 1), medium if medium_count > 0 else paper_alt),
            ('TEXTCOLOR', (3, 1), (3, 1), white if medium_count > 0 else muted),
            ('BACKGROUND', (4, 1), (4, 1), low if low_count > 0 else paper_alt),
            ('TEXTCOLOR', (4, 1), (4, 1), white if low_count > 0 else muted),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Courier-Bold'),
            ('FONTNAME', (0, 1), (-1, 1), 'Times-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 7),
            ('FONTSIZE', (0, 1), (-1, 1), 18),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 0.5, border_color),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        story.append(quick_stats_table)
        story.append(Spacer(1, 14))

        risk_style = ParagraphStyle(
            'RiskLevel', parent=styles['Normal'], fontName='Times-Bold',
            fontSize=13, leading=16, textColor=risk_color, spaceAfter=1,
        )
        story.append(Paragraph(f'Overall risk level: {_text(risk_level)}', risk_style))
        story.append(Paragraph(_text(risk_description), normal_style))
        story.append(Spacer(1, 10))

        # AI summary
        ai_summary = "Security analysis completed. Review detailed findings below for specific vulnerabilities and recommended actions."
        if findings:
            try:
                severity_counts = {}
                finding_types = set()
                for finding in findings:
                    if isinstance(finding, dict):
                        sev = finding.get('severity', 'unknown').lower()
                        ftype = finding.get('type', finding.get('category', finding.get('rule_id', '')))
                    else:
                        sev = getattr(finding, 'severity', 'unknown')
                        if hasattr(sev, 'value'):
                            sev = sev.value.lower()
                        ftype = getattr(finding, 'category', getattr(finding, 'rule_id', ''))
                    severity_counts[sev] = severity_counts.get(sev, 0) + 1
                    if ftype:
                        finding_types.add(str(ftype)[:30])
                types_list = list(finding_types)[:3]
                types_str = ', '.join(types_list) if types_list else 'various security concerns'
                ai_summary = f"""This security assessment identified <b>{total_findings_count} vulnerabilities</b> across the scanned codebase. 

The analysis detected <b>{critical_count} critical</b> and <b>{high_count} high-severity</b> issues that require immediate attention. 
Primary vulnerability categories include: {types_str}.

<b>Key Recommendations:</b>
1. Address all critical vulnerabilities within 24 hours
2. Schedule high-severity fixes for the current sprint
3. Review medium-severity issues in the next maintenance window
4. Implement automated security scanning in CI/CD pipeline"""
            except Exception:
                # Best-effort operation; a recoverable failure must not mask the primary result.
                _ = None

        # Try to get existing AI analysis
        if report and hasattr(report, 'ai_analysis') and report.ai_analysis:
            ai_summary = report.ai_analysis.executive_summary or ai_summary
        elif report_data.get('ai_analysis'):
            ai_summary = report_data['ai_analysis'].get('executive_summary', ai_summary)

        story.append(Paragraph("<b>Assessment Overview:</b>", subheading_style))
        story.append(Paragraph(ai_summary, ai_style))
        story.append(Spacer(1, 20))

        # ============ SECTION 2: RISK ASSESSMENT ============
        add_section('02', 'Risk Assessment')

        if security_score >= 90:
            score_grade, score_description_text = 'A', 'Excellent security posture with minimal vulnerabilities.'
        elif security_score >= 80:
            score_grade, score_description_text = 'B', 'Good security with some areas for improvement.'
        elif security_score >= 70:
            score_grade, score_description_text = 'C', 'Fair security - several vulnerabilities need attention.'
        elif security_score >= 60:
            score_grade, score_description_text = 'D', 'Poor security - significant vulnerabilities present.'
        else:
            score_grade, score_description_text = 'F', 'Critical security issues - immediate action required.'

        grade_tone = brass_deep if security_score >= 70 else high if security_score >= 50 else critical

        score_box = [
            [
                Paragraph('SECURITY SCORE', table_header_style),
                Paragraph('GRADE', table_header_style),
                Paragraph('ASSESSMENT', table_header_style),
            ],
            [
                Paragraph(f'{security_score}<font size="9" color="#8b877c"> / 100</font>', cover_score_style),
                Paragraph(
                    _text(score_grade),
                    ParagraphStyle('GradeValue', parent=cover_metric_value_style, textColor=grade_tone),
                ),
                Paragraph(_text(score_description_text), table_value_style),
            ],
        ]
        score_table = Table(score_box, colWidths=[1.5 * inch, 1.0 * inch, 4.0 * inch])
        score_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ink),
            ('BACKGROUND', (0, 1), (-1, 1), paper_card),
            ('BOX', (0, 0), (-1, -1), 0.6, border_color),
            ('INNERGRID', (0, 0), (-1, -1), 0.4, border_color),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 11),
            ('RIGHTPADDING', (0, 0), (-1, -1), 11),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ]))
        story.append(score_table)
        story.append(Spacer(1, 12))
        story.append(Paragraph(
            'The composite score is derived from the severity mix and must be read together with the '
            'finding-level detail in this report.',
            normal_style,
        ))
        story.append(Spacer(1, 12))

        # ============ SECTION 3: PROJECT INFORMATION ============
        add_section('03', 'Project Information')

        git_metadata = report_data.get('git_metadata', {}) or {}
        created_at = str(report_data.get('created_at') or 'Not recorded')[:19]
        completed_at = str(report_data.get('completed_at') or 'Not recorded')[:19]
        duration_seconds = report_data.get('duration_seconds')
        duration_label = (
            f'{float(duration_seconds):.1f} seconds'
            if duration_seconds is not None
            else 'Not recorded'
        )
        commit_hash = str(git_metadata.get('commit_hash') or '')
        project_data = [
            [Paragraph('PROPERTY', table_header_style), Paragraph('VALUE', table_header_style)],
            [Paragraph('Project name', table_label_style), Paragraph(_text(project_name), table_value_style)],
            [Paragraph('Report ID', table_label_style), Paragraph(_text(report_id), table_value_style)],
            [Paragraph('Scan ID', table_label_style), Paragraph(_text(report_data.get('scan_id') or 'Not recorded'), table_value_style)],
            [Paragraph('Status', table_label_style), Paragraph(_text(str(report_data.get('status') or 'Not recorded').upper()), table_value_style)],
            [Paragraph('Created', table_label_style), Paragraph(_text(created_at), table_value_style)],
            [Paragraph('Completed', table_label_style), Paragraph(_text(completed_at), table_value_style)],
            [Paragraph('Duration', table_label_style), Paragraph(_text(duration_label), table_value_style)],
            [Paragraph('Repository', table_label_style), Paragraph(_text(git_metadata.get('repository_url') or 'Not recorded'), table_value_style)],
            [Paragraph('Branch', table_label_style), Paragraph(_text(git_metadata.get('branch') or 'Not recorded'), table_value_style)],
            [Paragraph('Commit', table_label_style), Paragraph(_text(commit_hash[:12] if commit_hash else 'Not recorded'), table_value_style)],
        ]
        project_table = Table(project_data, colWidths=[1.6 * inch, 4.9 * inch], repeatRows=1)
        project_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ink),
            ('BACKGROUND', (0, 1), (0, -1), paper_alt),
            ('BACKGROUND', (1, 1), (1, -1), paper_card),
            ('BOX', (0, 0), (-1, -1), 0.6, border_color),
            ('INNERGRID', (0, 0), (-1, -1), 0.4, border_color),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 9),
            ('RIGHTPADDING', (0, 0), (-1, -1), 9),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(project_table)
        story.append(Spacer(1, 14))

        # ============ SECTION 4: VULNERABILITY SUMMARY ============
        add_section('04', 'Vulnerability Summary')

        info_count = findings_by_severity.get('info', 0) or 0

        def _pct(count: int) -> str:
            return f'{(count / max(total_findings_count, 1)) * 100:.1f}%'

        summary_data = [
            [
                Paragraph('SEVERITY', table_header_style),
                Paragraph('COUNT', table_header_style),
                Paragraph('SHARE', table_header_style),
                Paragraph('SLA', table_header_style),
                Paragraph('ACTION', table_header_style),
            ],
            [Paragraph('Critical', table_label_style), str(critical_count), _pct(critical_count), '24 hours', 'Immediate remediation'],
            [Paragraph('High', table_label_style), str(high_count), _pct(high_count), '7 days', 'Priority fix'],
            [Paragraph('Medium', table_label_style), str(medium_count), _pct(medium_count), '30 days', 'Schedule fix'],
            [Paragraph('Low', table_label_style), str(low_count), _pct(low_count), '90 days', 'Monitor'],
            [Paragraph('Info', table_label_style), str(info_count), _pct(info_count), 'N/A', 'Informational'],
            [Paragraph('Total', table_label_style), str(total_findings_count), '100%', '-', f'{total_findings_count} issues identified'],
        ]
        summary_table = Table(
            summary_data,
            colWidths=[1.25 * inch, 0.75 * inch, 0.85 * inch, 0.9 * inch, 2.25 * inch],
            repeatRows=1,
        )
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ink),
            ('BACKGROUND', (0, 1), (-1, 5), paper_card),
            ('BACKGROUND', (0, 6), (-1, 6), paper_alt),
            ('LINEBEFORE', (0, 1), (0, 5), 2.5, paper_deep),
            ('LINEBEFORE', (0, 1), (0, 1), 2.5, critical),
            ('LINEBEFORE', (0, 2), (0, 2), 2.5, high),
            ('LINEBEFORE', (0, 3), (0, 3), 2.5, medium),
            ('LINEBEFORE', (0, 4), (0, 4), 2.5, low),
            ('BOX', (0, 0), (-1, -1), 0.6, border_color),
            ('INNERGRID', (0, 0), (-1, -1), 0.4, border_color),
            ('ALIGN', (1, 0), (3, -1), 'CENTER'),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 8.5),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 7),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 14))

        # ============ SECTION 5: AI-POWERED ANALYSIS ============
        add_section('05', 'AI-Powered Security Analysis')

        ai_analysis = None
        if report and hasattr(report, 'ai_analysis') and report.ai_analysis:
            ai_analysis = report.ai_analysis
        elif report_data.get('ai_analysis'):
            ai_analysis = report_data.get('ai_analysis')

        if ai_analysis:
            # Risk Assessment subsection
            risk_assessment = None
            if hasattr(ai_analysis, 'risk_assessment') and ai_analysis.risk_assessment:
                risk_assessment = ai_analysis.risk_assessment
            elif isinstance(ai_analysis, dict) and ai_analysis.get('risk_assessment'):
                risk_assessment = ai_analysis.get('risk_assessment')
            if risk_assessment:
                story.append(Paragraph('Risk assessment', subheading_style))
                story.append(Paragraph(_text(risk_assessment), ai_style))
                story.append(Spacer(1, 12))

            # Priority Findings
            priority_findings = None
            if hasattr(ai_analysis, 'priority_findings') and ai_analysis.priority_findings:
                priority_findings = ai_analysis.priority_findings
            elif isinstance(ai_analysis, dict) and ai_analysis.get('priority_findings'):
                priority_findings = ai_analysis.get('priority_findings')
            if priority_findings:
                story.append(Paragraph('Priority findings', subheading_style))
                for i, pf in enumerate(priority_findings[:5], 1):
                    story.append(Paragraph(f'<b>{i:02d}</b>&nbsp;&nbsp;{_text(pf)}', normal_style))
                story.append(Spacer(1, 12))

            # Recommendations
            recommendations = None
            if hasattr(ai_analysis, 'recommendations') and ai_analysis.recommendations:
                recommendations = ai_analysis.recommendations
            elif isinstance(ai_analysis, dict) and ai_analysis.get('recommendations'):
                recommendations = ai_analysis.get('recommendations')
            if recommendations:
                story.append(Paragraph('AI recommendations', subheading_style))
                for i, rec in enumerate(recommendations[:5], 1):
                    story.append(Paragraph(f'<b>{i:02d}</b>&nbsp;&nbsp;{_text(rec)}', normal_style))
                story.append(Spacer(1, 12))

            # Compliance Impact
            compliance_impact = None
            if hasattr(ai_analysis, 'compliance_impact') and ai_analysis.compliance_impact:
                compliance_impact = ai_analysis.compliance_impact
            elif isinstance(ai_analysis, dict) and ai_analysis.get('compliance_impact'):
                compliance_impact = ai_analysis.get('compliance_impact')
            if compliance_impact:
                story.append(Paragraph('Compliance impact', subheading_style))
                if isinstance(compliance_impact, dict):
                    compliance_rows = [
                        [
                            Paragraph('FRAMEWORK', table_header_style),
                            Paragraph('IMPACT', table_header_style),
                        ]
                    ]
                    for framework, impact in compliance_impact.items():
                        compliance_rows.append([
                            Paragraph(_text(framework), table_label_style),
                            Paragraph(_text(impact), table_value_style),
                        ])
                    if len(compliance_rows) > 1:
                        comp_table = Table(compliance_rows, colWidths=[1.6 * inch, 4.9 * inch], repeatRows=1)
                        comp_table.setStyle(TableStyle([
                            ('BACKGROUND', (0, 0), (-1, 0), ink),
                            ('BACKGROUND', (0, 1), (-1, -1), paper_card),
                            ('BOX', (0, 0), (-1, -1), 0.6, border_color),
                            ('INNERGRID', (0, 0), (-1, -1), 0.4, border_color),
                            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                            ('LEFTPADDING', (0, 0), (-1, -1), 8),
                            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
                            ('TOPPADDING', (0, 0), (-1, -1), 6),
                            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                        ]))
                        story.append(comp_table)
                else:
                    story.append(Paragraph(_text(compliance_impact), ai_style))
                story.append(Spacer(1, 12))

            # Estimated Fix Time
            estimated_fix_time = None
            if hasattr(ai_analysis, 'estimated_fix_time') and ai_analysis.estimated_fix_time:
                estimated_fix_time = ai_analysis.estimated_fix_time
            elif isinstance(ai_analysis, dict) and ai_analysis.get('estimated_fix_time'):
                estimated_fix_time = ai_analysis.get('estimated_fix_time')
            if estimated_fix_time:
                story.append(Paragraph('Estimated remediation time', subheading_style))
                story.append(Paragraph(
                    'Based on the identified vulnerabilities, the estimated time to complete all '
                    f'remediations is <b>{_text(estimated_fix_time)}</b>.',
                    info_style,
                ))
                story.append(Spacer(1, 12))
        else:
            story.append(Paragraph('Automated security assessment', subheading_style))
            if findings:
                auto_critical = critical_count
                auto_high = high_count
                auto_medium = medium_count
                auto_low = low_count
                if auto_critical > 0:
                    auto_risk_level = "CRITICAL - Immediate action required"
                elif auto_high > 0:
                    auto_risk_level = "HIGH - Prompt remediation needed"
                elif auto_medium > 0:
                    auto_risk_level = "MEDIUM - Scheduled remediation recommended"
                else:
                    auto_risk_level = "LOW - Monitor and address during maintenance"
                basic_analysis = f"""Security scan identified <b>{total_findings_count}</b> findings requiring attention.

<b>Risk Level:</b> {auto_risk_level}

<b>Severity Breakdown:</b>
- Critical: {auto_critical} findings (fix within 24 hours)
- High: {auto_high} findings (fix within 7 days)
- Medium: {auto_medium} findings (fix within 30 days)
- Low: {auto_low} findings (monitor and address as needed)

<b>Recommendations:</b>
1. Prioritize critical and high-severity findings for immediate remediation
2. Review medium-severity findings during the next maintenance window
3. Implement automated security scanning in your CI/CD pipeline
4. Consider security training for the development team"""
                story.append(Paragraph(basic_analysis, ai_style))
            else:
                story.append(Paragraph("Excellent! No security vulnerabilities were detected in this scan. Continue maintaining current security practices and run regular scans to ensure ongoing protection.", info_style))
            story.append(Spacer(1, 12))

        story.append(Spacer(1, 10))

        # ============ SECTION 6: SCANNER RESULTS ============
        if report_data.get('scan_results'):
            add_section('06', 'Scanner Results')

            scanner_data = [[
                Paragraph('SCANNER', table_header_style),
                Paragraph('STATUS', table_header_style),
                Paragraph('FINDINGS', table_header_style),
                Paragraph('DURATION', table_header_style),
                Paragraph('PERFORMANCE', table_header_style),
            ]]
            for scan_result in report_data.get('scan_results', []):
                if hasattr(scan_result, 'scanner'):
                    scanner_name = scan_result.scanner.value if hasattr(scan_result.scanner, 'value') else str(scan_result.scanner)
                    scanner_name = scanner_name.replace('ScannerType.', '').replace('GITLEAKS', 'GitLeaks').replace('SEMGREP', 'Semgrep').replace('SAFETY', 'Safety').replace('BANDIT', 'Bandit').replace('TRIVY', 'Trivy').replace('ai-app', 'AI App Security')
                    status = scan_result.status.value if hasattr(scan_result.status, 'value') else str(scan_result.status)
                    status = status.replace('ScanStatus.', '').upper()
                    findings_count_sr = len(scan_result.findings) if scan_result.findings else 0
                    duration = scan_result.duration_seconds or 0
                else:
                    scanner_name = str(scan_result.get('scanner', 'Unknown')).replace('ScannerType.', '')
                    status = str(scan_result.get('status', 'Unknown')).upper()
                    findings_count_sr = scan_result.get('findings_count', len(scan_result.get('findings', [])))
                    duration = scan_result.get('duration_seconds', 0)

                if duration < 5:
                    performance = "Excellent"
                elif duration < 30:
                    performance = "Good"
                elif duration < 60:
                    performance = "Fair"
                else:
                    performance = "Slow"

                scanner_data.append([scanner_name, status, str(findings_count_sr), f"{duration:.1f}s", performance])

            scanner_table = Table(
                scanner_data,
                colWidths=[1.6 * inch, 1.0 * inch, 0.9 * inch, 0.9 * inch, 1.1 * inch],
                repeatRows=1,
            )
            scanner_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), ink),
                ('BACKGROUND', (0, 1), (-1, -1), paper_card),
                ('BOX', (0, 0), (-1, -1), 0.6, border_color),
                ('INNERGRID', (0, 0), (-1, -1), 0.4, border_color),
                ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
                ('ALIGN', (0, 0), (0, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Courier-Bold'),
                ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 0), (-1, -1), 8.5),
                ('TEXTCOLOR', (0, 1), (-1, -1), ink_text),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
                ('TOPPADDING', (0, 0), (-1, -1), 7),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ]))
            story.append(scanner_table)
            story.append(Spacer(1, 14))

        # Keep the findings section heading with its content on a fresh page.
        story.append(PageBreak())

        # ============ SECTION 7: DETAILED FINDINGS ============
        if findings:
            add_section('07', 'Detailed Security Findings')
            story.append(Paragraph(
                f'This section contains detailed information about the <b>{len(findings)}</b> '
                'security findings identified during the scan. Findings are sorted by severity, '
                'critical first.',
                normal_style,
            ))
            story.append(Spacer(1, 8))

            severity_order = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3, 'info': 4}

            def get_severity_value(f):
                if isinstance(f, dict):
                    sev = f.get('severity', 'info')
                else:
                    sev = getattr(f, 'severity', 'info')
                    if hasattr(sev, 'value'):
                        sev = sev.value
                return severity_order.get(str(sev).lower(), 4)

            findings_sorted = sorted(findings, key=get_severity_value)
            max_findings = 20

            for i, finding in enumerate(findings_sorted[:max_findings], 1):
                if isinstance(finding, dict):
                    severity = str(finding.get('severity', 'unknown')).lower()
                    f_title = finding.get('title', 'Untitled Finding')
                    scanner = str(finding.get('scanner', 'Unknown')).replace('ScannerType.', '')
                    file_path = finding.get('file_path', 'N/A')
                    line_number = finding.get('line_number', finding.get('line_start', 'N/A'))
                    rule_id = finding.get('rule_id', 'N/A')
                    cwe_id = finding.get('cwe_id', 'N/A')
                    description = finding.get('description', '')
                    remediation = finding.get('remediation') or finding.get('recommendation', '')
                    fix_effort = finding.get('fix_effort', '')
                else:
                    severity = getattr(finding, 'severity', 'unknown')
                    if hasattr(severity, 'value'):
                        severity = severity.value
                    severity = str(severity).lower()
                    f_title = getattr(finding, 'title', 'Untitled Finding')
                    scanner = getattr(finding, 'scanner', 'Unknown')
                    if hasattr(scanner, 'value'):
                        scanner = scanner.value
                    scanner = str(scanner).replace('ScannerType.', '')
                    file_path = getattr(finding, 'file_path', 'N/A')
                    line_number = getattr(finding, 'line_start', getattr(finding, 'line_number', 'N/A'))
                    rule_id = getattr(finding, 'rule_id', 'N/A')
                    cwe_id = getattr(finding, 'cwe_id', getattr(finding, 'cwe', 'N/A'))
                    description = getattr(finding, 'description', '')
                    remediation = getattr(finding, 'remediation', '')
                    fix_effort = getattr(finding, 'fix_effort', '')

                severity_bg = {
                    'critical': critical_bg,
                    'high': high_bg,
                    'medium': medium_bg,
                    'low': low_bg,
                    'info': info_bg,
                }
                sev_bg = severity_bg.get(severity, paper_alt)

                effort_label = ''
                if fix_effort:
                    effort_map = {'low': 'Quick Fix', 'medium': 'Moderate Effort', 'high': 'Complex Fix'}
                    effort_label = effort_map.get(str(fix_effort).lower(), '')

                finding_title_style = ParagraphStyle(
                    f'FindingTitle{i}', parent=styles['Heading3'], fontName='Times-Bold',
                    fontSize=12.5, leading=16, spaceBefore=16, spaceAfter=6,
                    textColor=ink_text, leftIndent=0,
                )
                finding_title = Paragraph(
                    f'<font name="Courier-Bold" size="7" color="#8a6423">FINDING {i:02d}</font><br/>'
                    f'{_text(f_title)}',
                    finding_title_style,
                )

                finding_details = [
                    [Paragraph('PROPERTY', table_header_style), Paragraph('DETAILS', table_header_style)],
                    [Paragraph('Severity', table_label_style), Paragraph(_text(f"{severity.upper()}{' (' + effort_label + ')' if effort_label else ''}"), table_value_style)],
                    [Paragraph('Scanner', table_label_style), Paragraph(_text(scanner), table_value_style)],
                    [Paragraph('File', table_label_style), Paragraph(_text(file_path if file_path != 'N/A' else 'Not specified'), table_value_style)],
                    [Paragraph('Line', table_label_style), Paragraph(_text(line_number if line_number and line_number != 'N/A' else 'N/A'), table_value_style)],
                    [Paragraph('Rule ID', table_label_style), Paragraph(_text(rule_id if rule_id and rule_id != 'N/A' else 'N/A'), table_value_style)],
                    [Paragraph('CWE', table_label_style), Paragraph(_text(cwe_id if cwe_id and cwe_id != 'N/A' else 'N/A'), table_value_style)],
                ]
                detail_table = Table(finding_details, colWidths=[1.25 * inch, 5.25 * inch], repeatRows=1)
                detail_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), ink),
                    ('BACKGROUND', (0, 1), (0, -1), paper_alt),
                    ('BACKGROUND', (1, 1), (1, -1), paper_card),
                    ('BACKGROUND', (1, 1), (1, 1), sev_bg),
                    ('BOX', (0, 0), (-1, -1), 0.6, border_color),
                    ('INNERGRID', (0, 0), (-1, -1), 0.4, border_color),
                    ('FONTSIZE', (0, 0), (-1, -1), 8.5),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
                    ('TOPPADDING', (0, 0), (-1, -1), 5),
                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ]))
                finding_block = [finding_title, detail_table]

                if description:
                    desc_style = ParagraphStyle(
                        f'Desc{i}', parent=styles['Normal'], fontName='Helvetica',
                        fontSize=8.8, leading=13, spaceAfter=4, textColor=ink_text,
                    )
                    finding_block.append(Spacer(1, 6))
                    finding_block.append(Paragraph(
                        f'<font name="Courier-Bold" size="7" color="#6d6a61">DESCRIPTION</font><br/>'
                        f'{_text(description[:800])}{"..." if len(description) > 800 else ""}',
                        desc_style,
                    ))

                if remediation:
                    finding_block.append(Paragraph(
                        '<font name="Courier-Bold" size="7" color="#8a6423">RECOMMENDED FIX</font><br/>'
                        f'{_text(remediation[:600])}{"..." if len(remediation) > 600 else ""}',
                        info_style,
                    ))

                story.append(KeepTogether(finding_block))
                story.append(Spacer(1, 10))

            if len(findings) > max_findings:
                story.append(Spacer(1, 15))
                story.append(Paragraph(
                    f'<b>Note:</b> {len(findings) - max_findings} additional findings are not shown in this PDF. '
                    f'Download the JSON or CSV format for complete details of all {len(findings)} findings.',
                    callout_style,
                ))

        # ============ SECTION 8: REMEDIATION ROADMAP ============
        story.append(CondPageBreak(2.6 * inch))
        add_section('08', 'Remediation Roadmap')

        story.append(Paragraph(
            'A prioritized sequence for reducing exposure, followed by the practices that prevent recurrence.',
            normal_style,
        ))
        story.append(Spacer(1, 6))

        roadmap_data = [
            [
                Paragraph('PRIORITY', table_header_style),
                Paragraph('TIMEFRAME', table_header_style),
                Paragraph('ACTION', table_header_style),
                Paragraph('COUNT', table_header_style),
            ],
            [Paragraph('P1 - Critical', table_label_style), 'Within 24 hours', 'Address all critical vulnerabilities immediately', str(critical_count)],
            [Paragraph('P2 - High', table_label_style), 'Within 7 days', 'Fix high-severity issues in the current sprint', str(high_count)],
            [Paragraph('P3 - Medium', table_label_style), 'Within 30 days', 'Schedule medium issues for the next maintenance window', str(medium_count)],
            [Paragraph('P4 - Low', table_label_style), 'Within 90 days', 'Monitor and address during regular updates', str(low_count)],
        ]
        roadmap_table = Table(
            roadmap_data,
            colWidths=[1.25 * inch, 1.2 * inch, 3.05 * inch, 0.8 * inch],
            repeatRows=1,
        )
        roadmap_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ink),
            ('BACKGROUND', (0, 1), (-1, -1), paper_card),
            ('LINEBEFORE', (0, 1), (0, 1), 2.5, critical),
            ('LINEBEFORE', (0, 2), (0, 2), 2.5, high),
            ('LINEBEFORE', (0, 3), (0, 3), 2.5, medium),
            ('LINEBEFORE', (0, 4), (0, 4), 2.5, low),
            ('BOX', (0, 0), (-1, -1), 0.6, border_color),
            ('INNERGRID', (0, 0), (-1, -1), 0.4, border_color),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 8.5),
            ('TEXTCOLOR', (0, 1), (-1, -1), ink_text),
            ('ALIGN', (1, 0), (1, -1), 'CENTER'),
            ('ALIGN', (3, 0), (3, -1), 'CENTER'),
            ('ALIGN', (2, 0), (2, -1), 'LEFT'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
            ('TOPPADDING', (0, 0), (-1, -1), 7),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        story.append(roadmap_table)
        story.append(Spacer(1, 16))

        # Next steps
        story.append(Paragraph('Recommended next steps', subheading_style))
        next_steps = [
            'Review all critical and high-severity findings with the development team.',
            'Create tickets for each vulnerability in the project tracker.',
            'Assign owners and set deadlines based on the remediation SLAs above.',
            'Implement fixes following secure coding practice and the finding guidance.',
            'Re-scan after remediation to verify the fixes are effective.',
            'Add automated security scanning to the CI/CD pipeline.',
        ]
        for index, step in enumerate(next_steps, 1):
            story.append(Paragraph(f'<font name="Courier-Bold" size="8" color="#8a6423">{index:02d}</font>&nbsp;&nbsp;{_text(step)}', normal_style))

        story.append(Spacer(1, 18))
        story.append(Paragraph('General security practices', subheading_style))
        practices = [
            'Keep dependencies current and remove packages that are no longer maintained.',
            'Use parameterized queries and context-aware output encoding by default.',
            'Store secrets in a managed secret store; never commit credentials to source control.',
            'Validate untrusted input at the boundary and enforce least privilege for service identities.',
            'Re-scan after remediation and keep the evidence with the release record.',
        ]
        for practice in practices:
            story.append(Paragraph(f'&bull;&nbsp;&nbsp;{_text(practice)}', normal_style))

        story.append(Spacer(1, 8))

        # ============ SECTION 9: APPENDIX ============
        story.append(CondPageBreak(3.0 * inch))
        add_section('09', 'Appendix')

        story.append(Paragraph('Glossary of terms', subheading_style))
        glossary_data = [
            [Paragraph('TERM', table_header_style), Paragraph('DEFINITION', table_header_style)],
            [Paragraph('SAST', table_label_style), Paragraph('Static Application Security Testing - analyzes source code for vulnerabilities', table_value_style)],
            [Paragraph('DAST', table_label_style), Paragraph('Dynamic Application Security Testing - tests running applications', table_value_style)],
            [Paragraph('CWE', table_label_style), Paragraph('Common Weakness Enumeration - standardized list of software weaknesses', table_value_style)],
            [Paragraph('CVE', table_label_style), Paragraph('Common Vulnerabilities and Exposures - known security vulnerabilities', table_value_style)],
            [Paragraph('SLA', table_label_style), Paragraph('Service Level Agreement - target timeframe for addressing issues', table_value_style)],
            [Paragraph('OWASP', table_label_style), Paragraph('Open Web Application Security Project - security standards organization', table_value_style)],
        ]
        glossary_table = Table(glossary_data, colWidths=[1.1 * inch, 5.4 * inch], repeatRows=1)
        glossary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ink),
            ('BACKGROUND', (0, 1), (0, -1), paper_alt),
            ('BACKGROUND', (1, 1), (1, -1), paper_card),
            ('BOX', (0, 0), (-1, -1), 0.6, border_color),
            ('INNERGRID', (0, 0), (-1, -1), 0.4, border_color),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))
        story.append(glossary_table)
        story.append(Spacer(1, 10))

        story.append(Paragraph('Scan methodology', subheading_style))
        story.append(Paragraph(
            'This security assessment was performed using the ONYX Security Intelligence Platform '
            'automated scanning engine. The scan included multiple analyzers covering static code '
            'analysis, dependency vulnerability checking, secret detection, and infrastructure '
            'configuration review. Generated analysis adds context and prioritization guidance based '
            'on threat intelligence and industry practice.',
            normal_style,
        ))
        story.append(Spacer(1, 6))
        story.append(Paragraph('Limitations', subheading_style))
        story.append(Paragraph(
            'Automated analysis can miss vulnerabilities that require business context, runtime '
            'state, or manual review. A clean result does not prove the absence of defects. Treat '
            'this document as one input to a broader security review and re-scan after remediation.',
            normal_style,
        ))
        story.append(Spacer(1, 3))

        # ---- Document notes / closing block ----
        final_label_style = ParagraphStyle(
            'FinalLabel', parent=styles['Normal'], fontName='Courier',
            fontSize=6.8, leading=10, textColor=faint, spaceAfter=0,
        )
        final_value_style = ParagraphStyle(
            'FinalValue', parent=styles['Normal'], fontName='Courier',
            fontSize=7.2, leading=10.5, textColor=bone, spaceAfter=0,
        )
        final_wordmark = _BrandLockup(
            24,
            word_color=white,
            ring_color=white,
            bg_color=ink,
            light=HexColor('#e0c06d'),
            dark=HexColor('#a37128'),
            edge=HexColor('#e0c06d'),
            seam=HexColor('#8a6423'),
        )
        final_brass_style = ParagraphStyle(
            'FinalBrass', parent=styles['Normal'], fontName='Courier-Bold',
            fontSize=6.8, leading=10, textColor=brass, spaceAfter=0,
        )
        final_notice_style = ParagraphStyle(
            'FinalNotice', parent=styles['Normal'], fontName='Helvetica',
            fontSize=8, leading=12, textColor=bone, spaceAfter=0,
        )
        generated_at = datetime.now().strftime('%B %d, %Y at %H:%M')

        footer_data = [
            [
                final_wordmark,
                Paragraph('SECURITY INTELLIGENCE PLATFORM', final_label_style),
                Paragraph('REPORT ID', final_label_style),
                Paragraph('GENERATED', final_label_style),
            ],
            [
                Paragraph('CONFIDENTIAL', final_brass_style),
                '',
                Paragraph(_text(report_id), final_value_style),
                Paragraph(_text(generated_at), final_value_style),
            ],
            [
                Paragraph(
                    'This document contains sensitive security information. Distribution should be '
                    'limited to authorized personnel. Unauthorized disclosure may result in legal action.',
                    final_notice_style,
                ),
                '',
                '',
                '',
            ],
        ]
        footer_table = Table(
            footer_data,
            colWidths=[1.45 * inch, 2.0 * inch, 1.75 * inch, 1.3 * inch],
        )
        footer_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), ink),
            ('SPAN', (0, 2), (-1, 2)),
            ('LINEABOVE', (0, 1), (-1, 1), 0.5, border_dark),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 11),
            ('RIGHTPADDING', (0, 0), (-1, -1), 11),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ]))
        story.append(KeepTogether([
            HRFlowable(
                width='100%', thickness=1, color=brass,
                spaceBefore=0, spaceAfter=6, hAlign='LEFT',
            ),
            footer_table,
        ]))

        # Build PDF
        doc.build(story, onFirstPage=draw_cover, onLaterPages=draw_inner_page)
        pdf_content = pdf_buffer.getvalue()
        pdf_buffer.close()

        return pdf_content

    except Exception as e:
        logger.error(f"Failed to generate PDF for report {sanitize_log_value(report_id)}: {sanitize_log_value(e)}")
        import traceback
        logger.error(f"PDF generation traceback: {traceback.format_exc()}")
        return None
