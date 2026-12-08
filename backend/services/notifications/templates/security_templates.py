"""
Security Email Templates
Handles scan results, security alerts, vulnerability notifications, and weekly digests
All templates follow the ONYX Obsidian & Brass design language:
stone surfaces, bone type, flat brass accents, serif headings, mono labels.
"""

from .base_template import (
    BONE,
    BORDER,
    BRASS,
    DIM,
    DISPLAY_FONT,
    FAINT,
    MONO_FONT,
    MUTED,
    SANS_FONT,
    WELL,
    get_base_template,
)
from .components import (
    GREEN,
    ORANGE,
    RED,
    btn,
    card,
    eyebrow,
    h2,
    info_row,
    info_table,
    notice,
    p,
)

# Legible warm severity tones used for text and thin borders on dark surfaces.
CRITICAL_TONE = "#d98a80"
HIGH_TONE = "#d9a06b"
MEDIUM_TONE = "#d6bd70"
LOW_TONE = "#92b38c"


def _severity_grid(*items) -> str:
    cells = ""
    for count_var, border, text_color, label in items:
        cells += f'''
        <td class="badge-cell" style="padding: 4px; width: 25%;">
            <div style="padding: 14px 6px; background-color: {WELL}; border: 1px solid {border}; border-radius: 10px; text-align: center;">
                <div style="font-family: {DISPLAY_FONT}; font-size: 26px; line-height: 1.1; color: {text_color};">{{{{ {count_var} }}}}</div>
                <div style="padding-top: 4px; font-family: {MONO_FONT}; font-size: 8px; line-height: 1.3; letter-spacing: 0.16em; text-transform: uppercase; color: {FAINT};">{label}</div>
            </div>
        </td>'''
    return f'''
    <table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin: 22px 0; width: 100%;">
        <tr>{cells}</tr>
    </table>'''


def _severity_bar(label: str, count_var: str, percent_var: str, color: str) -> str:
    return f'''
    <tr>
        <td style="padding: 0 0 14px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                    <td style="font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.14em; text-transform: uppercase; color: {color};">{label}</td>
                    <td align="right" style="font-family: {SANS_FONT}; font-size: 12px; font-weight: 600; color: {color};">{{{{ {count_var} }}}}</td>
                </tr>
            </table>
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top: 5px;">
                <tr>
                    <td width="100%" style="padding: 0; background-color: {BORDER}; font-size: 1px; line-height: 1px;">
                        <table role="presentation" width="{{{{ {percent_var}|round|int }}}}%" cellpadding="0" cellspacing="0" border="0">
                            <tr>
                                <td style="height: 4px; background-color: {color}; font-size: 1px; line-height: 1px;">&nbsp;</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>
        </td>
    </tr>'''


def _alert_strip(text: str) -> str:
    return f'''
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin: 0 0 22px;">
        <tr>
            <td style="padding: 10px 14px; background-color: {WELL}; border: 1px solid {BORDER}; border-left: 2px solid {RED}; border-radius: 8px;">
                <p style="margin: 0; font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.16em; text-transform: uppercase; color: {RED};">{text}</p>
            </td>
        </tr>
    </table>'''


def get_scan_completed_template():
    return get_base_template(
        title="Scan Completed — ONYX",
        header_label="Scan complete",
        header_subtitle="Security scan completed — review your findings",
        content=f'''
        {h2("Scan complete: {{ project_name }}")}
        {p("Your {{ scan_type }} scan has finished. Here is the summary of findings.")}
        {_severity_grid(
            ("critical_count", "rgba(168, 67, 58, 0.4)", CRITICAL_TONE, "Critical"),
            ("high_count", "rgba(164, 97, 44, 0.4)", HIGH_TONE, "High"),
            ("medium_count", "rgba(132, 106, 34, 0.45)", MEDIUM_TONE, "Medium"),
            ("low_count", "rgba(79, 116, 85, 0.45)", LOW_TONE, "Low"),
        )}
        {card(
            eyebrow("Scan details", BRASS)
            + info_table(
                info_row("Scan type", "scan_type")
                + info_row("Duration", "duration")
                + info_row("Files scanned", "files_scanned")
                + info_row("Completed at", "completed_at")
            ),
            accent=BRASS,
        )}
        {btn("report_url", "View Full Report")}
        ''',
        footer_text="You received this because scan notifications are enabled for your project.",
        accent=BRASS,
    )


def get_security_alert_template():
    details = info_table(
        f'''
        <tr>
            <td style="padding: 9px 0; border-bottom: 1px solid #1b1c1e; font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.14em; text-transform: uppercase; color: {DIM};">Severity</td>
            <td style="padding: 9px 0; border-bottom: 1px solid #1b1c1e; text-align: right;">
                <span style="display: inline-block; padding: 3px 10px; background-color: {{{{ severity_color }}}}; border-radius: 999px; font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.12em; text-transform: uppercase; color: #ffffff;">{{{{ severity }}}}</span>
            </td>
        </tr>'''
        + info_row("Project", "project_name")
        + info_row("File", "file_path")
        + info_row("Detected at", "detected_at")
    )

    vuln_details = info_table(
        f'''
        <tr>
            <td style="padding: 5px 0; font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.12em; text-transform: uppercase; color: {DIM};">Type</td>
            <td style="padding: 5px 0; font-family: {SANS_FONT}; font-size: 13px; color: {BONE};">{{{{ vulnerability_type }}}}</td>
        </tr>
        <tr>
            <td style="padding: 5px 0; font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.12em; text-transform: uppercase; color: {DIM};">CWE</td>
            <td style="padding: 5px 0; font-family: {SANS_FONT}; font-size: 13px; color: {BONE};">{{{{ cwe_id }}}}</td>
        </tr>
        <tr>
            <td style="padding: 5px 0; font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.12em; text-transform: uppercase; color: {DIM};">CVSS</td>
            <td style="padding: 5px 0; font-family: {SANS_FONT}; font-size: 13px; color: {BONE};">{{{{ cvss_score }}}}</td>
        </tr>'''
    )

    return get_base_template(
        title="Security Alert — ONYX",
        header_label="Security alert",
        header_subtitle="Immediate attention required",
        content=f'''
        {_alert_strip("Immediate attention required")}
        {h2("{{ alert_title }}")}
        {p("{{ alert_description }}")}
        {card(eyebrow("Alert details", RED) + details, accent=RED)}
        {card(eyebrow("Vulnerability details") + vuln_details)}
        {notice("Recommended action", "{{ recommendation }}", GREEN)}
        {btn("alert_url", "View &amp; Remediate")}
        ''',
        footer_text="This is an automated security alert. Please review and act immediately.",
        accent=RED,
    )


def get_new_vulnerability_template():
    location = f'''
    <div style="padding: 14px 16px; background-color: #0b0c0d; border: 1px solid {BORDER}; border-radius: 8px;">
        <p style="margin: 0 0 6px; font-family: {MONO_FONT}; font-size: 12px; line-height: 1.5; color: {BONE};">
            <span style="color: {DIM};">File:</span> {{{{ file_path }}}}
        </p>
        <p style="margin: 0; font-family: {MONO_FONT}; font-size: 12px; line-height: 1.5; color: {BONE};">
            <span style="color: {DIM};">Line:</span> {{{{ line_number }}}}
        </p>
    </div>'''

    severity_pill = f'''
    <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 20px auto;">
        <tr>
            <td style="padding: 5px 14px; background-color: {{{{ severity_color }}}}; border-radius: 999px; font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.16em; text-transform: uppercase; color: #ffffff;">
                {{{{ severity }}}} severity
            </td>
        </tr>
    </table>'''

    return get_base_template(
        title="New Vulnerability Found — ONYX",
        header_label="New finding",
        header_subtitle="A new vulnerability has been detected",
        content=f'''
        {h2("{{ vulnerability_title }}")}
        {p("A vulnerability was found in <strong style=\"color: #e9e7e1;\">{{ project_name }}</strong>.")}
        {severity_pill}
        {card(eyebrow("Location", ORANGE) + location, accent=ORANGE)}
        {card(eyebrow("Description") + f'<p style="margin: 0; font-family: {SANS_FONT}; font-size: 13px; line-height: 1.6; color: {MUTED};">{{{{ description }}}}</p>')}
        {notice("How to fix", "{{ fix_suggestion }}", GREEN)}
        {btn("vulnerability_url", "View Details &amp; Fix")}
        ''',
        footer_text="Act quickly on high and critical vulnerabilities to maintain your security posture.",
        accent=ORANGE,
    )


def get_weekly_digest_template():
    overview = f'''
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse: collapse;">
        <tr>
            <td class="stat-cell" width="33%" align="center" style="padding: 10px 6px; width: 33%;">
                <div style="font-family: {DISPLAY_FONT}; font-size: 30px; line-height: 1.1; color: {BONE};">{{{{ total_scans }}}}</div>
                <div style="padding-top: 4px; font-family: {MONO_FONT}; font-size: 8px; letter-spacing: 0.14em; text-transform: uppercase; color: {FAINT};">Scans run</div>
            </td>
            <td class="stat-cell" width="33%" align="center" style="padding: 10px 6px; width: 33%; border-left: 1px solid {BORDER}; border-right: 1px solid {BORDER};">
                <div style="font-family: {DISPLAY_FONT}; font-size: 30px; line-height: 1.1; color: {CRITICAL_TONE};">{{{{ total_vulnerabilities }}}}</div>
                <div style="padding-top: 4px; font-family: {MONO_FONT}; font-size: 8px; letter-spacing: 0.14em; text-transform: uppercase; color: {FAINT};">Vulnerabilities</div>
            </td>
            <td class="stat-cell" width="33%" align="center" style="padding: 10px 6px; width: 33%;">
                <div style="font-family: {DISPLAY_FONT}; font-size: 30px; line-height: 1.1; color: {LOW_TONE};">{{{{ resolved_count }}}}</div>
                <div style="padding-top: 4px; font-family: {MONO_FONT}; font-size: 8px; letter-spacing: 0.14em; text-transform: uppercase; color: {FAINT};">Resolved</div>
            </td>
        </tr>
    </table>'''

    breakdown = f'''
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse: collapse;">
        {_severity_bar("Critical", "critical_count", "critical_percent", CRITICAL_TONE)}
        {_severity_bar("High", "high_count", "high_percent", HIGH_TONE)}
        {_severity_bar("Medium", "medium_count", "medium_percent", MEDIUM_TONE)}
        <tr>
            <td style="padding: 0;">
                <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                    <tr>
                        <td style="font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.14em; text-transform: uppercase; color: {LOW_TONE};">Low</td>
                        <td align="right" style="font-family: {SANS_FONT}; font-size: 12px; font-weight: 600; color: {LOW_TONE};">{{{{ low_count }}}}</td>
                    </tr>
                </table>
                <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top: 5px;">
                    <tr>
                        <td width="100%" style="padding: 0; background-color: {BORDER}; font-size: 1px; line-height: 1px;">
                            <table role="presentation" width="{{{{ low_percent|round|int }}}}%" cellpadding="0" cellspacing="0" border="0">
                                <tr>
                                    <td style="height: 4px; background-color: {LOW_TONE}; font-size: 1px; line-height: 1px;">&nbsp;</td>
                                </tr>
                            </table>
                        </td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>'''

    return get_base_template(
        title="Weekly Security Digest — ONYX",
        header_label="Weekly digest",
        header_subtitle="Your weekly security summary",
        content=f'''
        {h2("Week of {{ week_start }} — {{ week_end }}")}
        {p("Here is your security summary for the past week across all projects.")}
        {card(eyebrow("Overview", BRASS) + overview, accent=BRASS)}
        {card(eyebrow("Severity breakdown") + breakdown)}
        {card(eyebrow("Top issues", RED) + "{{ top_issues_html|safe }}", accent=RED)}
        {btn("dashboard_url", "View Full Dashboard")}
        ''',
        footer_text="You're receiving this weekly digest based on your notification preferences.",
        accent=BRASS,
    )


def get_scan_report_attachment_template():
    return get_base_template(
        title="Security Scan Report — ONYX",
        header_label="Scan report",
        header_subtitle="Detailed security scan report attached",
        content='''
        <h2 style="margin: 0 0 12px; font-family: Georgia, 'Iowan Old Style', 'Times New Roman', serif; font-size: 25px; line-height: 1.25; font-weight: 400; letter-spacing: -0.01em; color: #f4f1ea;">
            Scan report: {{ project_name }}
        </h2>
        <p style="margin: 0 0 18px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 14px; line-height: 1.65; color: #b1ada2;">
            Generated on {{ generated_at }} &mdash; {{ total_findings }} finding(s) across {{ scanner_count }} scanner(s).
        </p>

        {{ severity_section }}

        {{ findings_section }}

        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin: 22px 0;">
            <tr>
                <td style="padding: 18px 20px; background-color: #111314; border: 1px solid #232426; border-radius: 10px;">
                    <p style="margin: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 12px; line-height: 1.6; color: #8b877c;">
                        This report was generated automatically by ONYX Security Intelligence Platform.
                    </p>
                </td>
            </tr>
        </table>
        ''',
        footer_text="Detailed security scan report attached to this email.",
        accent=BRASS,
    )


def get_scan_report_email_template():
    score_tile = f'''
    <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 24px auto;">
        <tr>
            <td align="center" style="padding: 22px 40px; background-color: {{{{ score_bg }}}}; border: 1px solid {{{{ score_border }}}}; border-radius: 12px;">
                <div style="font-family: {DISPLAY_FONT}; font-size: 42px; line-height: 1; letter-spacing: -0.02em; color: {{{{ score_color }}}};">
                    {{{{ risk_score }}}}
                </div>
                <div style="padding-top: 6px; font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.18em; text-transform: uppercase; color: {{{{ score_label_color }}}};">
                    Security score / 100
                </div>
            </td>
        </tr>
    </table>'''

    return get_base_template(
        title="Security Scan Report — ONYX",
        header_label="Scan report",
        header_subtitle="Your security scan report is ready",
        content=f'''
        {card(
            eyebrow("Executive summary", BRASS)
            + f'<p style="margin: 0; font-family: {SANS_FONT}; font-size: 13px; line-height: 1.6; color: {MUTED};">Security scan completed for <strong style="color: #f4f1ea;">{{{{ project_name }}}}</strong>.</p>',
            accent=BRASS,
        )}

        {score_tile}

        {card(
            eyebrow("Scan details")
            + info_table(
                info_row("Project", "project_name")
                + info_row("Scan type", "scan_type")
                + info_row("Duration", "duration")
                + info_row("Total findings", "total_findings")
                + info_row("Completed", "completed_at")
            )
        )}

        {_severity_grid(
            ("critical_count", "rgba(168, 67, 58, 0.4)", CRITICAL_TONE, "Critical"),
            ("high_count", "rgba(164, 97, 44, 0.4)", HIGH_TONE, "High"),
            ("medium_count", "rgba(132, 106, 34, 0.45)", MEDIUM_TONE, "Medium"),
            ("low_count", "rgba(79, 116, 85, 0.45)", LOW_TONE, "Low"),
        )}

        {{{{ top_findings_html|safe }}}}

        {{% if has_critical %}}
        {notice(
            "Immediate action required",
            "{{ critical_count }} critical vulnerabilities require immediate attention. Review the full report and prioritize remediation.",
            RED,
        )}
        {{% endif %}}

        {btn("report_url", "View Full Report")}

        {card(
            f'<p style="margin: 0; font-family: {SANS_FONT}; font-size: 11px; line-height: 1.6; color: {DIM};">{{% if has_attachment %}}A detailed PDF report is attached to this email. {{% endif %}}This report was generated by ONYX Security Intelligence Platform.</p>'
        )}
        ''',
        footer_text="You received this because scan notifications are enabled for your project.",
        accent=BRASS,
    )
