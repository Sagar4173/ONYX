"""
Base Email Template and Styles
Provides the foundation for all email templates with ONYX design language

Design language: Obsidian & Brass
- Warm near-black stone surfaces (#0e1011 panels, #0b0c0d wells)
- Bone typography (#f4f1ea / #e9e7e1) with muted stone secondary text
- Restrained brass accent (#d3a747), flat surfaces only
- Serif display headings, monospace eyebrow labels
"""

from datetime import datetime

from config import settings

# Email-safe font stacks. Georgia is present on every major desktop client,
# so the serif display voice survives without a webfont request.
DISPLAY_FONT = "Georgia, 'Iowan Old Style', 'Times New Roman', serif"
MONO_FONT = "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace"
SANS_FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

# Palette mirrors the frontend theme.
INK = "#0b0c0d"
PANEL = "#0e1011"
WELL = "#111314"
BORDER = "#232426"
BORDER_SUBTLE = "#1b1c1e"
BONE = "#e9e7e1"
WHITE = "#f4f1ea"
MUTED = "#b1ada2"
FAINT = "#8b877c"
DIM = "#6d6a61"
BRASS = "#d3a747"
BRASS_DEEP = "#c08d33"

BASE_STYLES = '''
<style>
  @media only screen and (max-width: 480px) {
    .email-container { width: 100% !important; }
    .header-padding { padding: 24px 20px 20px !important; }
    .email-padding { padding: 26px 20px !important; }
    .footer-padding { padding: 22px 20px !important; }
    .stack-cell { display: block !important; width: 100% !important; }
    .stack-item { display: block !important; width: 100% !important; margin-bottom: 8px !important; }
    .hide-mobile { display: none !important; }
    .badge-grid { display: block !important; }
    .badge-cell { display: block !important; width: 100% !important; padding: 4px 0 !important; }
    .stat-cell { display: block !important; width: 100% !important; border-left: none !important; border-right: none !important; border-top: 1px solid #232426 !important; }
  }
</style>
'''


def get_base_template(
    title: str,
    header_label: str,
    header_subtitle: str,
    content: str,
    footer_text: str = "",
    accent: str = BRASS,
) -> str:
    current_year = datetime.now().year
    base_url = settings.frontend_url

    return f'''<!DOCTYPE html>
<html lang="en" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta http-equiv="X-UA-Compatible" content="IE=edge">
    <meta name="color-scheme" content="dark">
    <meta name="supported-color-schemes" content="dark">
    <title>{title}</title>
    {BASE_STYLES}
</head>
<body style="margin: 0; padding: 0; width: 100%; background-color: {INK}; font-family: {SANS_FONT}; -webkit-font-smoothing: antialiased;">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color: {INK};">
        <tr>
            <td align="center" style="padding: 36px 16px 28px;">

                <!-- Preheader -->
                <div style="display: none; max-height: 0; overflow: hidden; mso-hide: all;">
                    {header_subtitle} &mdash; {footer_text if footer_text else 'ONYX Security Intelligence Platform'}
                </div>
                <div style="display: none; max-height: 0; overflow: hidden; mso-hide: all;">&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;</div>

                <!-- Main Card -->
                <table class="email-container" role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; width: 100%; background-color: {PANEL}; border: 1px solid {BORDER}; border-radius: 14px; overflow: hidden;">

                    <!-- Accent rule -->
                    <tr>
                        <td style="height: 2px; background-color: {accent}; font-size: 0; line-height: 0;">&nbsp;</td>
                    </tr>

                    <!-- Header -->
                    <tr>
                        <td class="header-padding" style="padding: 28px 32px 24px; border-bottom: 1px solid {BORDER_SUBTLE};">
                            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                                <tr>
                                    <td width="48" valign="middle" style="width: 48px;">
                                        <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                                            <tr>
                                                <td width="38" height="38" align="center" valign="middle" style="width: 38px; height: 38px; background-color: {WELL}; border: 1px solid {accent}; border-radius: 9px; font-family: {DISPLAY_FONT}; font-size: 17px; line-height: 36px; color: {accent};">
                                                    O
                                                </td>
                                            </tr>
                                        </table>
                                    </td>
                                    <td valign="middle" style="padding-left: 14px;">
                                        <div style="font-family: {DISPLAY_FONT}; font-size: 15px; line-height: 1.2; letter-spacing: 0.28em; color: {BONE};">
                                            ONYX
                                        </div>
                                        <div style="padding-top: 4px; font-family: {MONO_FONT}; font-size: 8px; line-height: 1.4; letter-spacing: 0.18em; text-transform: uppercase; color: {DIM};">
                                            Security Intelligence Platform
                                        </div>
                                    </td>
                                </tr>
                            </table>

                            <div style="height: 26px; font-size: 0; line-height: 0;">&nbsp;</div>

                            <p style="margin: 0 0 8px; font-family: {MONO_FONT}; font-size: 9px; line-height: 1.4; letter-spacing: 0.2em; text-transform: uppercase; color: {accent};">
                                {header_label}
                            </p>
                            <p style="margin: 0; font-family: {DISPLAY_FONT}; font-size: 21px; line-height: 1.35; color: {WHITE};">
                                {header_subtitle}
                            </p>
                        </td>
                    </tr>

                    <!-- Content -->
                    <tr>
                        <td class="email-padding" style="padding: 32px; background-color: {PANEL};">
                            {content}
                        </td>
                    </tr>

                    <!-- Footer -->
                    <tr>
                        <td class="footer-padding" style="padding: 24px 32px; background-color: {INK}; border-top: 1px solid {BORDER};">
                            {f'<p style="margin: 0 0 14px; font-family: {SANS_FONT}; font-size: 12px; line-height: 1.65; color: {MUTED};">{footer_text}</p>' if footer_text else ''}
                            <p style="margin: 0 0 14px; font-family: {SANS_FONT}; font-size: 11px; line-height: 1.6; color: {DIM};">
                                &copy; {current_year} ONYX Security Intelligence Platform. All rights reserved.
                            </p>
                            <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                                <tr>
                                    <td style="padding: 0 10px 0 0; font-family: {MONO_FONT}; font-size: 10px; letter-spacing: 0.08em;">
                                        <a href="{base_url}/privacy" style="color: {MUTED}; text-decoration: none;">Privacy</a>
                                    </td>
                                    <td style="padding: 0 10px; color: {BORDER}; font-size: 10px;">&bull;</td>
                                    <td style="padding: 0 10px; font-family: {MONO_FONT}; font-size: 10px; letter-spacing: 0.08em;">
                                        <a href="{base_url}/terms" style="color: {MUTED}; text-decoration: none;">Terms</a>
                                    </td>
                                    <td style="padding: 0 10px; color: {BORDER}; font-size: 10px;">&bull;</td>
                                    <td style="padding: 0 0 0 10px; font-family: {MONO_FONT}; font-size: 10px; letter-spacing: 0.08em;">
                                        <a href="{base_url}/settings?tab=notifications" style="color: {MUTED}; text-decoration: none;">Email preferences</a>
                                    </td>
                                </tr>
                            </table>
                        </td>
                    </tr>
                </table>

                <!-- Postscript -->
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; width: 100%; margin-top: 14px;">
                    <tr>
                        <td style="text-align: center; padding: 8px;">
                            <p style="margin: 0; font-family: {SANS_FONT}; font-size: 10px; line-height: 1.6; color: {DIM};">
                                This is an automated message from ONYX Security Intelligence Platform. Please do not reply to this email.
                            </p>
                        </td>
                    </tr>
                </table>

            </td>
        </tr>
    </table>
</body>
</html>'''


# Badge backgrounds. These sit behind white text in notifications, so they stay
# dark enough for contrast while keeping the warm stone tone.
SEVERITY_COLORS = {
    "critical": "#a8433a",
    "high": "#a4612c",
    "medium": "#846a22",
    "low": "#4f7455",
    "info": "#55534c",
}

# Legible severity tones for text and thin borders on dark surfaces.
SEVERITY_TEXT = {
    "critical": "#d98a80",
    "high": "#d9a06b",
    "medium": "#d6bd70",
    "low": "#92b38c",
    "info": "#b1ada2",
}
