"""
Authentication Email Templates
Handles verification, password reset, login alerts, and 2FA notifications
All templates follow the ONYX Obsidian & Brass design language:
stone surfaces, bone type, flat brass accents, serif headings, mono labels.
"""

from .base_template import (
    BONE,
    BORDER_SUBTLE,
    BRASS,
    DIM,
    FAINT,
    MONO_FONT,
    SANS_FONT,
    get_base_template,
)
from .components import (
    AMBER,
    GREEN,
    ORANGE,
    RED,
    btn,
    btn_secondary,
    card,
    eyebrow,
    h2,
    info_row,
    info_table,
    list_rows,
    notice,
    p,
    status,
)


def get_verification_template():
    benefits = card(
        eyebrow("What you get", BRASS)
        + list_rows(
            [
                "Static analysis and secret scanning across your repositories",
                "AI-assisted vulnerability review with remediation guidance",
                "Compliance reporting and exportable evidence",
            ]
        ),
        accent=BRASS,
    )

    return get_base_template(
        title="Verify Your Email — ONYX",
        header_label="Account verification",
        header_subtitle="Verify your email address to activate your account",
        content=f'''
        {h2("Welcome to ONYX")}
        {p("You're almost there. Confirm your email address to activate your account and open the security workspace.")}
        {btn("verification_url", "Verify Email Address")}
        {benefits}
        ''',
        footer_text="This verification link expires in 2 hours. If you didn't create an account, you can ignore this email.",
        accent=BRASS,
    )


def get_password_reset_template():
    return get_base_template(
        title="Reset Your Password — ONYX",
        header_label="Password reset",
        header_subtitle="Reset your password to regain access",
        content=f'''
        {h2("Password reset request")}
        {p("We received a request to reset the password for your ONYX account. If you made this request, use the button below to choose a new password.")}
        {btn("reset_url", "Reset Password")}
        {notice(
            "Security notice",
            "If you didn't request this reset, no action is needed. Your password will not change and your account remains secure.",
            RED,
        )}
        ''',
        footer_text="This reset link expires in 1 hour. Never share this link with anyone.",
        accent=RED,
    )


def get_welcome_template():
    steps = f'''
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse: collapse;">
        <tr>
            <td width="34" valign="top" style="padding: 0 10px 18px 0; font-family: {MONO_FONT}; font-size: 11px; letter-spacing: 0.08em; color: {BRASS};">01</td>
            <td valign="top" style="padding: 0 0 18px; border-bottom: 1px solid {BORDER_SUBTLE};">
                <p style="margin: 0 0 3px; font-family: {SANS_FONT}; font-size: 13px; font-weight: 600; color: {BONE};">Add a project</p>
                <p style="margin: 0; font-family: {SANS_FONT}; font-size: 12px; line-height: 1.55; color: {FAINT};">Connect a repository or upload a codebase.</p>
            </td>
        </tr>
        <tr>
            <td width="34" valign="top" style="padding: 18px 10px 18px 0; font-family: {MONO_FONT}; font-size: 11px; letter-spacing: 0.08em; color: {BRASS};">02</td>
            <td valign="top" style="padding: 18px 0; border-bottom: 1px solid {BORDER_SUBTLE};">
                <p style="margin: 0 0 3px; font-family: {SANS_FONT}; font-size: 13px; font-weight: 600; color: {BONE};">Run your first scan</p>
                <p style="margin: 0; font-family: {SANS_FONT}; font-size: 12px; line-height: 1.55; color: {FAINT};">Choose scanners and analyze the code.</p>
            </td>
        </tr>
        <tr>
            <td width="34" valign="top" style="padding: 18px 10px 0 0; font-family: {MONO_FONT}; font-size: 11px; letter-spacing: 0.08em; color: {BRASS};">03</td>
            <td valign="top" style="padding: 18px 0 0;">
                <p style="margin: 0 0 3px; font-family: {SANS_FONT}; font-size: 13px; font-weight: 600; color: {BONE};">Review findings</p>
                <p style="margin: 0; font-family: {SANS_FONT}; font-size: 12px; line-height: 1.55; color: {FAINT};">Triage evidence and work through remediation.</p>
            </td>
        </tr>
    </table>
    '''

    return get_base_template(
        title="Welcome to ONYX — Let's Get Started",
        header_label="Welcome",
        header_subtitle="Your account is active — let's secure your codebase",
        content=f'''
        {h2("Welcome aboard, {{ user_name }}.")}
        {p("Your ONYX account is ready. Here is the short path from an empty workspace to your first reviewed scan.")}
        {btn("dashboard_url", "Go to Dashboard")}
        {card(steps)}
        {notice(
            "Pro tip",
            "Set up notifications in Settings to stay informed about scan results and security alerts in real time.",
            BRASS,
        )}
        ''',
        accent=GREEN,
    )


def get_login_alert_template():
    details = info_table(
        info_row("Time", "login_time")
        + info_row("Location", "location")
        + info_row("Device", "device")
        + info_row("Browser", "browser")
        + info_row("IP address", "ip_address")
    )

    return get_base_template(
        title="New Login Detected — ONYX",
        header_label="New sign-in",
        header_subtitle="A new sign-in to your ONYX account",
        content=f'''
        {h2("New login detected")}
        {p("We noticed a new sign-in to your ONYX account. If this was you, no further action is needed.")}
        {card(eyebrow("Login details", BRASS) + details, accent=BRASS)}
        {notice(
            "Wasn't you?",
            "Secure your account immediately, change your password, and enable two-factor authentication.",
            RED,
        )}
        {btn("secure_account_url", "Secure Account")}
        ''',
        footer_text="This is an automated security notification. If you recognize this activity, no action is needed.",
        accent=BRASS,
    )


def get_2fa_enabled_template():
    return get_base_template(
        title="Two-Factor Authentication Enabled — ONYX",
        header_label="Two-factor authentication",
        header_subtitle="Two-factor authentication is now active",
        content=f'''
        {h2("Two-factor authentication enabled")}
        {p("Two-factor authentication is now active on your ONYX account.")}
        {status("Status", "Active", GREEN)}
        {card(
            eyebrow("What changed", GREEN)
            + list_rows(
                [
                    "A 6-digit code is required when signing in",
                    "Codes are generated by your authenticator app",
                    "Each code expires after 30 seconds",
                ],
                marker_color=GREEN,
                marker="&#8226;",
            )
        )}
        {notice(
            "Save your backup codes",
            "Store your recovery codes in a secure place. You will need them if you lose access to your authenticator app.",
            AMBER,
        )}
        {btn("security_settings_url", "View Security Settings")}
        ''',
        footer_text="This is an automated security notification. If you did not enable 2FA, secure your account immediately.",
        accent=GREEN,
    )


def get_2fa_disabled_template():
    return get_base_template(
        title="Two-Factor Authentication Disabled — ONYX",
        header_label="Two-factor authentication",
        header_subtitle="Two-factor authentication has been turned off",
        content=f'''
        {h2("Two-factor protection removed")}
        {p("Two-factor authentication has been disabled on your ONYX account. Your account is now less secure.")}
        {status("Status", "Off", RED)}
        {card(
            eyebrow("What this means", ORANGE)
            + list_rows(
                [
                    "Only your password protects your account",
                    "No verification code is required to sign in",
                    "The risk of unauthorized access is higher",
                ],
                marker_color=ORANGE,
                marker="&#8226;",
            )
        )}
        {notice(
            "Recommendation",
            "Re-enable 2FA to protect your account. It is the most effective way to prevent unauthorized access.",
            GREEN,
        )}
        {btn("enable_2fa_url", "Re-enable 2FA")}
        {btn_secondary("secure_account_url", "Secure Account")}
        ''',
        footer_text="This is an automated security notification. If you did not disable 2FA, your account may be compromised.",
        accent=ORANGE,
    )


def get_2fa_recovery_used_template():
    remaining_row = f'''
    <tr>
        <td style="padding: 9px 0; font-family: {MONO_FONT}; font-size: 9px; letter-spacing: 0.14em; text-transform: uppercase; color: {DIM};">Remaining codes</td>
        <td style="padding: 9px 0; font-family: {SANS_FONT}; font-size: 13px; text-align: right; font-weight: 600; color: {{{{ '#d6bd70' if remaining_codes > 3 else '#d98a80' }}}};">{{{{ remaining_codes }}}} left</td>
    </tr>'''

    details = info_table(
        info_row("Used at", "used_at")
        + info_row("IP address", "ip_address")
        + remaining_row
    )

    return get_base_template(
        title="Recovery Code Used — ONYX",
        header_label="Account recovery",
        header_subtitle="A recovery code was used to access your account",
        content=f'''
        {h2("Recovery code used")}
        {p("A recovery code was used to sign in to your ONYX account. This may have been you, or someone with access to your backup codes.")}
        {card(eyebrow("Usage details", AMBER) + details, accent=AMBER)}
        {notice(
            "Generate new codes",
            "Each recovery code can only be used once. Generate a fresh set of backup codes so you always have access.",
            AMBER,
        )}
        {btn("security_url", "Manage Recovery Codes")}
        ''',
        footer_text="This is an automated security notification. If you didn't use a recovery code, secure your account immediately.",
        accent=AMBER,
    )


def get_password_changed_template():
    details = info_table(
        info_row("Changed at", "changed_at")
        + info_row("IP address", "ip_address")
        + info_row("Device", "device")
    )

    return get_base_template(
        title="Password Changed — ONYX",
        header_label="Account security",
        header_subtitle="Your password has been updated",
        content=f'''
        {h2("Password successfully changed")}
        {p("The password for your ONYX account was changed on {{ changed_at }}. If you made this change, no further action is needed.")}
        {status("Status", "Updated", GREEN)}
        {card(eyebrow("Change details", BRASS) + details, accent=BRASS)}
        {notice(
            "Didn't change your password?",
            "Your account may be compromised. Secure it immediately and review recent sessions.",
            RED,
        )}
        {btn("secure_account_url", "Secure My Account")}
        ''',
        footer_text="This is an automated security notification. If you didn't make this change, take action immediately.",
        accent=BRASS,
    )
