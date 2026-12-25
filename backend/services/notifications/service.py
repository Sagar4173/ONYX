"""
Email Service for ONYX Security Intelligence Platform
Handles email sending via SMTP with deliverability best practices:
- Proper email headers (Message-ID, Date, List-Unsubscribe)
- Multipart alternative (HTML + plain text)
- DKIM/SPF aligned From address
- Secure TLS connections
"""
import html as html_utils
import logging
import re
import ssl
from datetime import datetime
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional

import aiosmtplib

from config import settings
from utils.log_sanitization import sanitize_log_value

from .templates import get_jinja_environment
from .templates.base_template import SEVERITY_COLORS

logger = logging.getLogger(__name__)


def _sanitize_header(value: str) -> str:
    """Collapse CR/LF so user text cannot break email headers."""
    return re.sub(r"[\r\n]+", " ", str(value)).strip()


class _PlainTextExtractor(HTMLParser):
    """Convert alert HTML into a readable text/plain alternative.

    A real parser is used instead of tag-stripping regexes so script/style
    content, comments, and malformed markup cannot leak into the plain-text
    part. Link targets are preserved in parentheses for clients that prefer
    plain text.
    """

    _SKIP_TAGS = {"head", "script", "style", "title"}
    _BLOCK_TAGS = {"div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "p", "tr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: List[str] = []
        self._skip_depth = 0
        self._link_href: Optional[str] = None
        self._link_text: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag == "a":
            self._link_href = dict(attrs).get("href") or ""
            self._link_text = []
        elif tag == "br":
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self._SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth:
            return
        if tag == "a":
            text = " ".join("".join(self._link_text).split())
            if self._link_href:
                self._parts.append(f"{text} ({self._link_href})")
            elif text:
                self._parts.append(text)
            self._link_href = None
            self._link_text = []
        elif tag in self._BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if self._link_href is not None:
            self._link_text.append(data)
        else:
            self._parts.append(data)

    def text(self) -> str:
        text = "".join(self._parts).replace("\xa0", " ")
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
        return text.strip()


class EmailService:
    """Production-ready email service using SMTP with anti-spam best practices"""
    
    def __init__(self):
        """Initialize email service with configured templates"""
        self.jinja_env = get_jinja_environment()
        self._configure_provider()
    
    def _configure_provider(self):
        """Configure email settings based on provider or custom settings"""
        if not settings.email_enabled:
            logger.info("Email service disabled")
            return
        
        # Provider-specific SMTP configurations
        if settings.email_provider:
            provider_configs = {
                'gmail': {
                    'smtp_server': 'smtp.gmail.com',
                    'smtp_port': 587,
                    'smtp_use_tls': True,
                    'smtp_use_ssl': False
                },
                'outlook': {
                    'smtp_server': 'smtp-mail.outlook.com',
                    'smtp_port': 587,
                    'smtp_use_tls': True,
                    'smtp_use_ssl': False
                },
                'yahoo': {
                    'smtp_server': 'smtp.mail.yahoo.com',
                    'smtp_port': 587,
                    'smtp_use_tls': True,
                    'smtp_use_ssl': False
                },
                'sendgrid': {
                    'smtp_server': 'smtp.sendgrid.net',
                    'smtp_port': 587,
                    'smtp_use_tls': True,
                    'smtp_use_ssl': False
                }
            }
            
            provider = settings.email_provider.lower()
            if provider in provider_configs:
                config = provider_configs[provider]
                self.smtp_server = config['smtp_server']
                self.smtp_port = config['smtp_port']
                self.smtp_use_tls = config['smtp_use_tls']
                self.smtp_use_ssl = config['smtp_use_ssl']
                logger.info(f"Configured email for provider: {provider}")
            else:
                logger.warning(f"Unknown email provider: {provider}, using custom settings")
                self._use_custom_settings()
        else:
            self._use_custom_settings()
            
        # Credentials and sender info
        self.smtp_username = settings.smtp_username
        self.smtp_password = settings.smtp_password
        self.email_from = settings.email_from or settings.smtp_username
        self.email_from_name = settings.email_from_name
        
        if not all([self.smtp_server, self.smtp_username, self.smtp_password, self.email_from]):
            logger.error("Incomplete email configuration. Please check SMTP settings.")
    
    def _use_custom_settings(self):
        """Use custom SMTP settings from environment"""
        self.smtp_server = settings.smtp_server
        self.smtp_port = settings.smtp_port
        self.smtp_use_tls = settings.smtp_use_tls
        self.smtp_use_ssl = settings.smtp_use_ssl
    
    async def send_email(
        self,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: Optional[str] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        reply_to: Optional[str] = None,
    ) -> bool:
        """
        Send email using Resend API or SMTP
        
        Args:
            to_email: Recipient email address
            subject: Email subject
            html_body: HTML body content
            text_body: Optional plain text body
            attachments: Optional list of attachments
            reply_to: Optional address replies should go to (defaults to EMAIL_FROM)
            
        Returns:
            bool: True if email sent successfully
        """
        if not settings.email_enabled:
            logger.info(f"📧 Email service disabled. Would send to: {sanitize_log_value(to_email)}")
            logger.info(f"📧 Subject: {sanitize_log_value(subject)}")
            return True
        
        try:
            message = self._build_message(
                to_email, subject, html_body, text_body, attachments, reply_to
            )
            await self._send_smtp_email(message, to_email)

            logger.info(f"✅ Email sent successfully to: {sanitize_log_value(to_email)}")
            return True

        except Exception as e:
            logger.error(f"❌ Failed to send email to {sanitize_log_value(to_email)}: {sanitize_log_value(e)}")
            return False

    def _build_message(
        self,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: Optional[str] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        reply_to: Optional[str] = None,
    ) -> MIMEMultipart:
        """Assemble the MIME message. Kept separate so headers are testable."""
        if not text_body:
            text_body = self._html_to_text(html_body) or subject

        message = MIMEMultipart('alternative')
        message['Subject'] = subject
        message['From'] = formataddr((self.email_from_name, self.email_from))
        message['To'] = to_email
        message['Reply-To'] = formataddr((self.email_from_name, reply_to or self.email_from))
        message['Message-ID'] = make_msgid(domain=self.email_from.split('@')[-1] if '@' in self.email_from else 'onyx.local')
        message['Date'] = formatdate(localtime=True)
        message['X-Mailer'] = 'ONYX'
        message['Auto-Submitted'] = 'auto-generated'

        # List-Unsubscribe is a trust signal for mailbox providers. Transactional
        # mail must not carry Precedence: bulk, which pushes it out of the inbox.
        unsubscribe_url = f"{settings.frontend_url}/settings?tab=notifications"
        message['List-Unsubscribe'] = f'<{unsubscribe_url}>'
        message['List-Unsubscribe-Post'] = 'List-Unsubscribe=One-Click'

        message.attach(MIMEText(text_body, 'plain', 'utf-8'))
        message.attach(MIMEText(html_body, 'html', 'utf-8'))

        if attachments:
            for attachment in attachments:
                self._add_attachment(message, attachment)

        return message

    @staticmethod
    def _html_to_text(html_body: str) -> str:
        """Plain-text alternative that keeps link targets and line structure."""
        parser = _PlainTextExtractor()
        parser.feed(html_body)
        parser.close()
        return parser.text()

    
    async def _send_smtp_email(self, message: MIMEMultipart, to_email: str):
        """Send email via SMTP with secure TLS connection"""
        try:
            context = ssl.create_default_context()
            
            if self.smtp_use_ssl:
                smtp_client = aiosmtplib.SMTP(
                    hostname=self.smtp_server,
                    port=self.smtp_port,
                    use_tls=True,
                    tls_context=context
                )
            else:
                smtp_client = aiosmtplib.SMTP(
                    hostname=self.smtp_server,
                    port=self.smtp_port,
                    use_tls=False,
                    start_tls=self.smtp_use_tls,
                    tls_context=context
                )
            
            await smtp_client.connect()
            
            # Say HELO/EHLO explicitly for better deliverability
            await smtp_client.ehlo()
            
            if self.smtp_username and self.smtp_password:
                await smtp_client.login(self.smtp_username, self.smtp_password)
            
            await smtp_client.send_message(message)
            await smtp_client.quit()
            
        except Exception as e:
            logger.error(f"SMTP error: {str(e)}")
            raise
    
    def _add_attachment(self, message: MIMEMultipart, attachment: Dict[str, Any]):
        """Add attachment to email message"""
        try:
            filename = attachment.get('filename', 'attachment')
            content = attachment.get('content', b'')
            part = MIMEBase('application', 'octet-stream')
            part.set_payload(content)
            encoders.encode_base64(part)
            part.add_header(
                'Content-Disposition',
                'attachment',
                filename=_sanitize_header(filename),
            )
            message.attach(part)
            
        except Exception as e:
            logger.error(f"Failed to add attachment {attachment.get('filename')}: {str(e)}")
    
    async def send_verification_email(self, email: str, verification_token: str) -> bool:
        """Send email verification email"""
        try:
            verification_url = f"{settings.frontend_url}/verify-email?token={verification_token}"
            
            template = self.jinja_env.get_template('verification')
            html_body = template.render(
                verification_url=verification_url,
                platform_name="ONYX"
            )
            
            return await self.send_email(
                to_email=email,
                subject="Verify your email — ONYX",
                html_body=html_body
            )
            
        except Exception as e:
            logger.error(f"Failed to send verification email: {str(e)}")
            return False
    
    async def send_password_reset_email(self, email: str, reset_token: str) -> bool:
        """Send password reset email"""
        try:
            reset_url = f"{settings.frontend_url}/reset-password?token={reset_token}"
            
            template = self.jinja_env.get_template('password_reset')
            html_body = template.render(
                reset_url=reset_url,
                platform_name="ONYX"
            )
            
            return await self.send_email(
                to_email=email,
                subject="Reset your password — ONYX",
                html_body=html_body
            )
            
        except Exception as e:
            logger.error(f"Failed to send password reset email: {str(e)}")
            return False
    
    async def send_welcome_email(self, email: str, user_name: str) -> bool:
        """Send welcome email to new users"""
        try:
            dashboard_url = f"{settings.frontend_url}/dashboard"
            
            template = self.jinja_env.get_template('welcome')
            html_body = template.render(
                user_name=user_name,
                dashboard_url=dashboard_url,
                platform_name="ONYX"
            )
            
            return await self.send_email(
                to_email=email,
                subject="Welcome to ONYX",
                html_body=html_body
            )
            
        except Exception as e:
            logger.error(f"Failed to send welcome email: {str(e)}")
            return False
    
    async def send_scan_completed_email(
        self, 
        email: str, 
        project_name: str,
        scan_type: str,
        critical_count: int = 0,
        high_count: int = 0,
        medium_count: int = 0,
        low_count: int = 0,
        duration: str = "N/A",
        files_scanned: int = 0,
        report_id: str = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        detailed_findings: Optional[List[Dict[str, Any]]] = None
    ) -> bool:
        """Send scan completion notification email with optional report attachment"""
        try:
            report_url = f"{settings.frontend_url}/report/{report_id}" if report_id else f"{settings.frontend_url}/dashboard"
            total_findings = critical_count + high_count + medium_count + low_count
            
            # Calculate risk score (0-100, higher = more secure)
            risk_score = max(0, 100 - (critical_count * 25 + high_count * 15 + medium_count * 5 + low_count * 1))
            
            # Determine score styling based on risk level
            if risk_score >= 80:
                score_bg = "rgba(93, 175, 120, 0.08)"
                score_border = "rgba(93, 175, 120, 0.3)"
                score_color = "#92b38c"
                score_label_color = "#9e9a8f"
            elif risk_score >= 60:
                score_bg = "rgba(211, 167, 71, 0.08)"
                score_border = "rgba(211, 167, 71, 0.3)"
                score_color = "#e0c06d"
                score_label_color = "#9e9a8f"
            else:
                score_bg = "rgba(208, 111, 102, 0.08)"
                score_border = "rgba(208, 111, 102, 0.3)"
                score_color = "#d98a80"
                score_label_color = "#9e9a8f"
            
            # Generate top findings HTML from detailed_findings
            top_findings_html = ""
            if detailed_findings:
                sev_colors = {"critical": "#a8433a", "high": "#a4612c", "medium": "#846a22", "low": "#4f7455", "info": "#55534c"}
                # Show top 5 critical/high findings
                priority_findings = sorted(
                    detailed_findings,
                    key=lambda f: {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}.get(
                        str(f.get("severity", "info")).lower(), 5
                    )
                )[:5]
                
                for f in priority_findings:
                    sev = str(f.get("severity", "medium")).lower()
                    sc = sev_colors.get(sev, "#6d6a61")
                    title = html_utils.escape(str(f.get("title", "Unknown Finding"))[:80])
                    desc = html_utils.escape(str(f.get("description", ""))[:150])
                    file_path = html_utils.escape(str(f.get("file_path", "")))
                    sev_label = html_utils.escape(sev.upper())
                    
                    top_findings_html += f'''
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin: 0 0 10px;">
                        <tr>
                            <td style="padding: 14px 16px; background-color: #0b0c0d; border: 1px solid #232426; border-left: 2px solid {sc}; border-radius: 8px;">
                                <div style="margin-bottom: 6px;">
                                    <span style="color: #e9e7e1; font-size: 14px; font-weight: 600;">{title}</span>
                                    <span style="background: {sc}; color: white; padding: 2px 10px; border-radius: 10px; font-size: 10px; font-weight: 600; margin-left: 8px; display: inline-block;">{sev_label}</span>
                                </div>
                                {"<p style='color: #8b877c; font-size: 12px; margin: 0 0 4px 0; line-height: 1.5;'>" + desc + "</p>" if desc else ""}
                                {"<p style='color: #6d6a61; font-size: 11px; margin: 0; font-family: monospace;'>" + file_path + "</p>" if file_path else ""}
                            </td>
                        </tr>
                    </table>'''
            
            # Use the premium scan report email template
            template = self.jinja_env.get_template('scan_report_email')
            html_body = template.render(
                project_name=project_name,
                scan_type=scan_type,
                critical_count=critical_count,
                high_count=high_count,
                medium_count=medium_count,
                low_count=low_count,
                total_findings=total_findings,
                duration=duration,
                risk_score=risk_score,
                score_bg=score_bg,
                score_border=score_border,
                score_color=score_color,
                score_label_color=score_label_color,
                completed_at=datetime.now().strftime("%B %d, %Y at %I:%M %p"),
                report_url=report_url,
                top_findings_html=top_findings_html,
                has_critical=critical_count > 0,
                has_attachment=attachments is not None and len(attachments) > 0
            )
            
            # Determine urgency based on findings
            if critical_count > 0:
                subject = f"Critical findings in {_sanitize_header(project_name)}: scan complete"
            elif high_count > 0:
                subject = f"High severity findings in {_sanitize_header(project_name)}: scan complete"
            elif total_findings > 0:
                subject = f"Scan complete — {total_findings} findings in {_sanitize_header(project_name)}"
            else:
                subject = f"Scan complete — no issues found in {_sanitize_header(project_name)}"
            
            return await self.send_email(
                to_email=email,
                subject=subject,
                html_body=html_body,
                attachments=attachments
            )
            
        except Exception as e:
            logger.error(f"Failed to send scan completed email: {str(e)}")
            return False
    
    async def send_security_alert_email(
        self,
        email: str,
        alert_title: str,
        alert_description: str,
        severity: str,
        project_name: str,
        file_path: str = "N/A",
        vulnerability_type: str = "Unknown",
        cwe_id: str = "N/A",
        cvss_score: str = "N/A",
        recommendation: str = "Review the finding and apply appropriate fixes.",
        alert_id: str = None
    ) -> bool:
        """Send security alert notification email"""
        try:
            alert_url = f"{settings.frontend_url}/dashboard"
            severity_color = SEVERITY_COLORS.get(severity.lower(), "#6b7280")
            
            template = self.jinja_env.get_template('security_alert')
            html_body = template.render(
                alert_title=alert_title,
                alert_description=alert_description,
                severity=severity.upper(),
                severity_color=severity_color,
                project_name=project_name,
                file_path=file_path,
                detected_at=datetime.now().strftime("%B %d, %Y at %I:%M %p"),
                vulnerability_type=vulnerability_type,
                cwe_id=cwe_id,
                cvss_score=cvss_score,
                recommendation=recommendation,
                alert_url=alert_url
            )
            
            return await self.send_email(
                to_email=email,
                subject=f"Security alert: {severity.upper()} — {_sanitize_header(alert_title)}",
                html_body=html_body
            )
            
        except Exception as e:
            logger.error(f"Failed to send security alert email: {str(e)}")
            return False
    
    async def send_new_vulnerability_email(
        self,
        email: str,
        vulnerability_title: str,
        severity: str,
        project_name: str,
        file_path: str,
        line_number: int = 0,
        description: str = "",
        fix_suggestion: str = "",
        vulnerability_id: str = None
    ) -> bool:
        """Send new vulnerability notification email"""
        try:
            vulnerability_url = f"{settings.frontend_url}/reports"
            severity_color = SEVERITY_COLORS.get(severity.lower(), "#6b7280")
            
            template = self.jinja_env.get_template('new_vulnerability')
            html_body = template.render(
                vulnerability_title=vulnerability_title,
                severity=severity,
                severity_color=severity_color,
                project_name=project_name,
                file_path=file_path,
                line_number=line_number,
                description=description,
                fix_suggestion=fix_suggestion,
                vulnerability_url=vulnerability_url
            )
            
            return await self.send_email(
                to_email=email,
                subject=f"New {severity.upper()} vulnerability: {_sanitize_header(vulnerability_title)}",
                html_body=html_body
            )
            
        except Exception as e:
            logger.error(f"Failed to send new vulnerability email: {str(e)}")
            return False
    
    async def send_login_alert_email(
        self,
        email: str,
        login_time: str,
        location: str = "Unknown",
        device: str = "Unknown",
        browser: str = "Unknown",
        ip_address: str = "Unknown"
    ) -> bool:
        """Send new login alert email"""
        try:
            secure_account_url = f"{settings.frontend_url}/settings?tab=security"
            
            template = self.jinja_env.get_template('login_alert')
            html_body = template.render(
                login_time=login_time,
                location=location,
                device=device,
                browser=browser,
                ip_address=ip_address,
                secure_account_url=secure_account_url
            )
            
            return await self.send_email(
                to_email=email,
                subject="New sign-in to your ONYX account",
                html_body=html_body
            )
            
        except Exception as e:
            logger.error(f"Failed to send login alert email: {str(e)}")
            return False
    
    async def send_weekly_digest_email(
        self,
        email: str,
        week_start: str,
        week_end: str,
        total_scans: int,
        total_vulnerabilities: int,
        resolved_count: int,
        critical_count: int,
        high_count: int,
        medium_count: int,
        low_count: int,
        top_issues: List[Dict[str, Any]] = None
    ) -> bool:
        """Send weekly security digest email"""
        try:
            dashboard_url = f"{settings.frontend_url}/dashboard"
            
            # Calculate percentages
            total = critical_count + high_count + medium_count + low_count
            if total > 0:
                critical_percent = (critical_count / total) * 100
                high_percent = (high_count / total) * 100
                medium_percent = (medium_count / total) * 100
                low_percent = (low_count / total) * 100
            else:
                critical_percent = high_percent = medium_percent = low_percent = 0
            
            # Generate top issues HTML
            top_issues_html = ""
            if top_issues:
                for issue in top_issues[:5]:
                    color = SEVERITY_COLORS.get(str(issue.get('severity', '')).lower(), '#6d6a61')
                    title = html_utils.escape(str(issue.get('title', 'Unknown Issue')))
                    severity = html_utils.escape(str(issue.get('severity', 'Unknown')).upper())
                    top_issues_html += f'''
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin: 0 0 8px;">
                        <tr>
                            <td style="padding: 12px 14px; background-color: #0b0c0d; border: 1px solid #232426; border-radius: 8px;">
                                <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                                    <tr>
                                        <td style="color: #e9e7e1; font-size: 13px;">{title}</td>
                                        <td align="right" style="padding-left: 10px;">
                                            <span style="background: {color}; color: white; padding: 2px 8px; border-radius: 10px; font-size: 9px; letter-spacing: 0.08em;">{severity}</span>
                                        </td>
                                    </tr>
                                </table>
                            </td>
                        </tr>
                    </table>
                    '''
            else:
                top_issues_html = '<p style="margin: 0; color: #92b38c; font-size: 13px;">No critical issues this week.</p>'
            
            template = self.jinja_env.get_template('weekly_digest')
            html_body = template.render(
                week_start=week_start,
                week_end=week_end,
                total_scans=total_scans,
                total_vulnerabilities=total_vulnerabilities,
                resolved_count=resolved_count,
                critical_count=critical_count,
                high_count=high_count,
                medium_count=medium_count,
                low_count=low_count,
                critical_percent=critical_percent,
                high_percent=high_percent,
                medium_percent=medium_percent,
                low_percent=low_percent,
                top_issues_html=top_issues_html,
                dashboard_url=dashboard_url
            )
            
            return await self.send_email(
                to_email=email,
                subject=f"Weekly security digest — {_sanitize_header(week_start)} to {_sanitize_header(week_end)}",
                html_body=html_body
            )
            
        except Exception as e:
            logger.error(f"Failed to send weekly digest email: {str(e)}")
            return False

    async def send_2fa_enabled_email(self, email: str, user_name: str, enabled_at: str, device_info: str = None) -> bool:
        """Send email when 2FA is enabled"""
        try:
            security_url = f"{settings.frontend_url}/settings?tab=security"
            
            template = self.jinja_env.get_template('2fa_enabled')
            html_body = template.render(
                user_name=user_name,
                enabled_at=enabled_at,
                device_info=device_info or "Unknown Device",
                security_settings_url=security_url,
                platform_name="ONYX"
            )
            
            return await self.send_email(
                to_email=email,
                subject="Two-factor authentication enabled — ONYX",
                html_body=html_body
            )
            
        except Exception as e:
            logger.error(f"Failed to send 2FA enabled email: {str(e)}")
            return False

    async def send_2fa_disabled_email(self, email: str, user_name: str, disabled_at: str, ip_address: str = None) -> bool:
        """Send warning email when 2FA is disabled"""
        try:
            security_url = f"{settings.frontend_url}/settings?tab=security"
            enable_2fa_url = f"{settings.frontend_url}/settings?tab=security"
            
            template = self.jinja_env.get_template('2fa_disabled')
            html_body = template.render(
                user_name=user_name,
                disabled_at=disabled_at,
                ip_address=ip_address or "Unknown",
                enable_2fa_url=enable_2fa_url,
                secure_account_url=security_url,
                platform_name="ONYX"
            )
            
            return await self.send_email(
                to_email=email,
                subject="Two-factor authentication disabled — ONYX",
                html_body=html_body
            )
            
        except Exception as e:
            logger.error(f"Failed to send 2FA disabled email: {str(e)}")
            return False

    async def send_2fa_recovery_used_email(self, email: str, user_name: str, used_at: str, ip_address: str = None, remaining_codes: int = 0) -> bool:
        """Send alert when a 2FA recovery code is used"""
        try:
            security_url = f"{settings.frontend_url}/settings?tab=security"
            
            template = self.jinja_env.get_template('2fa_recovery_used')
            html_body = template.render(
                user_name=user_name,
                used_at=used_at,
                ip_address=ip_address or "Unknown",
                remaining_codes=remaining_codes,
                security_url=security_url,
                platform_name="ONYX"
            )
            
            return await self.send_email(
                to_email=email,
                subject="Recovery code used — ONYX",
                html_body=html_body
            )
            
        except Exception as e:
            logger.error(f"Failed to send 2FA recovery used email: {str(e)}")
            return False

    async def send_password_changed_email(self, email: str, user_name: str, changed_at: str, ip_address: str = None, device: str = None) -> bool:
        """Send notification when password is changed"""
        try:
            security_url = f"{settings.frontend_url}/settings?tab=security"
            
            template = self.jinja_env.get_template('password_changed')
            html_body = template.render(
                user_name=user_name,
                changed_at=changed_at,
                ip_address=ip_address or "Unknown",
                device=device or "Unknown",
                secure_account_url=security_url,
                platform_name="ONYX"
            )
            
            return await self.send_email(
                to_email=email,
                subject="Password changed — ONYX",
                html_body=html_body
            )
            
        except Exception as e:
            logger.error(f"Failed to send password changed email: {str(e)}")
            return False

    async def test_connection(self) -> bool:
        """Test SMTP connection"""
        if not settings.email_enabled:
            logger.info("Email service disabled, skipping connection test")
            return False
            
        try:
            context = ssl.create_default_context()
            
            # Configure SMTP client based on settings
            if self.smtp_use_ssl:
                # Direct SSL connection (port 465)
                smtp_client = aiosmtplib.SMTP(
                    hostname=self.smtp_server,
                    port=self.smtp_port,
                    use_tls=True,
                    tls_context=context
                )
            else:
                # Regular connection with STARTTLS (port 587)
                smtp_client = aiosmtplib.SMTP(
                    hostname=self.smtp_server,
                    port=self.smtp_port,
                    use_tls=False,
                    start_tls=self.smtp_use_tls,
                    tls_context=context
                )
            
            await smtp_client.connect()
            
            if self.smtp_username and self.smtp_password:
                await smtp_client.login(self.smtp_username, self.smtp_password)
            
            await smtp_client.quit()
            logger.info("✅ SMTP connection test successful")
            return True
            
        except Exception as e:
            logger.error(f"❌ SMTP connection test failed: {str(e)}")
            return False


# Global email service instance
email_service = EmailService()
