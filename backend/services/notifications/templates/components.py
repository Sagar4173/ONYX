"""
Shared Email Components
Reusable HTML fragments for the ONYX Obsidian & Brass email templates.

Everything here is table-based and inline-styled so it survives Outlook,
Gmail, and Apple Mail without external stylesheets or webfonts.
"""

from .base_template import (
    BONE,
    BORDER,
    BORDER_SUBTLE,
    BRASS,
    DIM,
    DISPLAY_FONT,
    FAINT,
    INK,
    MONO_FONT,
    MUTED,
    SANS_FONT,
    WELL,
    WHITE,
)

# Severity-adjacent accents for account and security states.
RED = "#d06f66"
GREEN = "#7fb08a"
ORANGE = "#cf8c52"
AMBER = "#d3a747"


def btn(url_var: str, label: str) -> str:
    """Primary flat brass button."""
    return f'''
    <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 28px auto;">
        <tr>
            <td align="center" bgcolor="{BRASS}" style="border-radius: 10px;">
                <a href="{{{{ {url_var} }}}}"
                   style="display: inline-block; padding: 13px 30px; font-family: {SANS_FONT}; font-size: 12px; font-weight: 700; letter-spacing: 0.12em; text-transform: uppercase; color: {INK}; text-decoration: none; border-radius: 10px;">
                    {label}
                </a>
            </td>
        </tr>
    </table>'''


def btn_secondary(url_var: str, label: str) -> str:
    """Quiet stone button for a secondary action."""
    return f'''
    <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 10px auto 4px;">
        <tr>
            <td align="center" bgcolor="{WELL}" style="border: 1px solid {BORDER}; border-radius: 10px;">
                <a href="{{{{ {url_var} }}}}"
                   style="display: inline-block; padding: 12px 26px; font-family: {SANS_FONT}; font-size: 11px; font-weight: 600; letter-spacing: 0.1em; text-transform: uppercase; color: {BONE}; text-decoration: none; border-radius: 10px;">
                    {label}
                </a>
            </td>
        </tr>
    </table>'''


def card(content: str, accent: str = None) -> str:
    """Inset well with an optional hairline accent."""
    border = f"border-left: 2px solid {accent};" if accent else ""
    return f'''
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin: 22px 0;">
        <tr>
            <td style="padding: 20px 22px; background-color: {WELL}; border: 1px solid {BORDER}; border-radius: 10px; {border}">
                {content}
            </td>
        </tr>
    </table>'''


def eyebrow(text: str, color: str = FAINT) -> str:
    """Monospace uppercase label."""
    return (
        f'<p style="margin: 0 0 10px; font-family: {MONO_FONT}; font-size: 9px; '
        f'line-height: 1.4; letter-spacing: 0.16em; text-transform: uppercase; color: {color};">'
        f"{text}</p>"
    )


def h2(text: str) -> str:
    """Serif display heading."""
    return (
        f'<h2 style="margin: 0 0 12px; font-family: {DISPLAY_FONT}; font-size: 25px; '
        f'line-height: 1.25; font-weight: 400; letter-spacing: -0.01em; color: {WHITE};">'
        f"{text}</h2>"
    )


def p(text: str, color: str = MUTED) -> str:
    return (
        f'<p style="margin: 0 0 18px; font-family: {SANS_FONT}; font-size: 14px; '
        f'line-height: 1.65; color: {color};">{text}</p>'
    )


def info_row(label: str, value_var: str, value_color: str = BONE) -> str:
    return f'''
    <tr>
        <td style="padding: 9px 0; border-bottom: 1px solid {BORDER_SUBTLE}; font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.14em; text-transform: uppercase; color: {DIM};">{label}</td>
        <td style="padding: 9px 0; border-bottom: 1px solid {BORDER_SUBTLE}; font-family: {SANS_FONT}; font-size: 13px; color: {value_color}; text-align: right;">{{{{ {value_var} }}}}</td>
    </tr>'''


def info_table(rows: str) -> str:
    return (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        f'style="border-collapse: collapse;">{rows}</table>'
    )


def list_rows(items, marker_color: str = BRASS, marker: str = "&#10003;") -> str:
    rows = "".join(
        f'''
        <tr>
            <td valign="top" style="padding: 4px 10px 4px 0; font-family: {MONO_FONT}; font-size: 11px; line-height: 1.6; color: {marker_color};">{marker}</td>
            <td valign="top" style="padding: 4px 0; font-family: {SANS_FONT}; font-size: 13px; line-height: 1.6; color: {MUTED};">{item}</td>
        </tr>'''
        for item in items
    )
    return (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        f'style="border-collapse: collapse;">{rows}</table>'
    )


def status(label: str, value: str, color: str) -> str:
    """Centered state tile with a serif value."""
    return f'''
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin: 24px 0;">
        <tr>
            <td align="center" style="padding: 22px 20px; background-color: {WELL}; border: 1px solid {BORDER}; border-radius: 10px;">
                <p style="margin: 0 0 6px; font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.18em; text-transform: uppercase; color: {FAINT};">{label}</p>
                <p style="margin: 0; font-family: {DISPLAY_FONT}; font-size: 24px; line-height: 1.2; color: {color};">{value}</p>
            </td>
        </tr>
    </table>'''


def notice(title: str, body: str, accent: str = RED) -> str:
    """Accent-ruled callout for warnings and recommendations."""
    return card(
        f'''
        {eyebrow(title, accent)}
        <p style="margin: 0; font-family: {SANS_FONT}; font-size: 13px; line-height: 1.6; color: {MUTED};">{body}</p>
        ''',
        accent=accent,
    )
