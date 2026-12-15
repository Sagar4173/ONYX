"""Static rotation guidance for common secret types.

ONYX never contacts providers or verifies whether a leaked credential is live.
These playbooks only tell the user what to do in the provider console.
"""
import copy
from typing import Any, Dict, Iterable, Tuple

DISCLAIMER = (
    "ONYX cannot confirm whether this credential is still active. Treat it as "
    "exposed until the provider invalidates it."
)

_GENERIC_STEPS = [
    {
        "title": "Revoke the exposed credential",
        "body": (
            "Invalidate the credential in the provider console before creating a "
            "replacement. Creating a new key without revoking the old one leaves "
            "the leak exploitable."
        ),
    },
    {
        "title": "Review provider activity",
        "body": (
            "Check the provider's audit or access logs for unexpected use, source "
            "addresses, or permissions. Preserve relevant log entries as evidence."
        ),
    },
    {
        "title": "Create a least-privilege replacement",
        "body": (
            "Issue a replacement scoped to the minimum permissions and environment "
            "the application needs. Prefer short-lived credentials where supported."
        ),
    },
    {
        "title": "Deploy and verify the replacement",
        "body": (
            "Store the replacement in the deployment secret manager, redeploy the "
            "affected service, and confirm normal operation before closing the item."
        ),
    },
    {
        "title": "Remove the value from source and history",
        "body": (
            "Delete the value from the working tree. If the repository is public or "
            "forked, purge it from git history and treat any other credentials in "
            "the same file as exposed."
        ),
    },
]

PLAYBOOKS: Dict[str, Dict[str, Any]] = {
    "aws": {
        "id": "aws",
        "title": "AWS access key",
        "summary": "Invalidate the IAM access key, review CloudTrail, then issue a scoped replacement.",
        "steps": [
            {
                "title": "Deactivate and delete the access key",
                "body": (
                    "In IAM, deactivate the exposed key first, review recent use, "
                    "then delete it. Deactivation stops new requests immediately."
                ),
            },
            {
                "title": "Review CloudTrail and billing activity",
                "body": (
                    "Check CloudTrail for API calls made with the key, including "
                    "regions and services the application does not use. Check for "
                    "new IAM users, roles, or billing changes."
                ),
            },
            {
                "title": "Create a scoped replacement",
                "body": (
                    "Create a new access key for a dedicated IAM user or move to an "
                    "IAM role with temporary credentials. Apply least privilege."
                ),
            },
            {
                "title": "Deploy and verify",
                "body": (
                    "Store the new key in the deployment secret manager, redeploy, "
                    "and verify the service can reach only the AWS resources it needs."
                ),
            },
            {
                "title": "Remove the key from source and history",
                "body": (
                    "Delete the key from code and purge it from git history if the "
                    "repository was shared. Check for other AWS keys in the same file."
                ),
            },
        ],
        "provider_url": "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_access-keys.html",
    },
    "github": {
        "id": "github",
        "title": "GitHub token",
        "summary": "Revoke the token, review audit events, and issue a fine-grained replacement.",
        "steps": [
            {
                "title": "Revoke the token",
                "body": (
                    "Delete the personal access token, OAuth token, or app token in "
                    "GitHub settings. Revocation takes effect immediately."
                ),
            },
            {
                "title": "Review GitHub audit log",
                "body": (
                    "Check organization and user audit events for repository access, "
                    "pushes, workflow changes, or new deploy keys from unexpected sources."
                ),
            },
            {
                "title": "Create a fine-grained replacement",
                "body": (
                    "Prefer a fine-grained token or GitHub App installation scoped to "
                    "specific repositories and permissions, with an expiry date."
                ),
            },
            {
                "title": "Deploy and verify",
                "body": (
                    "Update the deployment secret, redeploy, and confirm automation "
                    "can access only the intended repositories."
                ),
            },
            {
                "title": "Remove the token from source and history",
                "body": (
                    "Delete the token from code and purge it from git history where "
                    "required. Search for other GitHub tokens in the repository."
                ),
            },
        ],
        "provider_url": "https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens",
    },
    "google": {
        "id": "google",
        "title": "Google Cloud credential",
        "summary": "Delete the API key or service-account key, review Cloud Audit Logs, and replace it.",
        "steps": [
            {
                "title": "Delete the exposed key",
                "body": (
                    "Delete the API key or service-account key in Google Cloud. For "
                    "service accounts, disable the key before deleting it if you need "
                    "a short investigation window."
                ),
            },
            {
                "title": "Review Cloud Audit Logs",
                "body": (
                    "Check for calls from unexpected projects, regions, or service "
                    "accounts. Review IAM changes and billing activity."
                ),
            },
            {
                "title": "Create a scoped replacement",
                "body": (
                    "Restrict API keys by API, application, and referrer. Prefer "
                    "Workload Identity or short-lived credentials over long-lived keys."
                ),
            },
            {
                "title": "Deploy and verify",
                "body": (
                    "Store the replacement in the deployment secret manager, redeploy, "
                    "and verify the application only reaches the intended APIs."
                ),
            },
            {
                "title": "Remove the value from source and history",
                "body": (
                    "Delete the key from code and purge it from git history when the "
                    "repository was shared. Check for other Google credentials nearby."
                ),
            },
        ],
        "provider_url": "https://cloud.google.com/docs/authentication/api-keys",
    },
    "azure": {
        "id": "azure",
        "title": "Azure credential",
        "summary": "Rotate the storage key or client secret, review sign-in and activity logs, and redeploy.",
        "steps": [
            {
                "title": "Rotate or revoke the credential",
                "body": (
                    "Rotate the storage account key, regenerate the SAS token, or "
                    "remove the client secret in Microsoft Entra ID."
                ),
            },
            {
                "title": "Review sign-in and activity logs",
                "body": (
                    "Check Entra ID sign-in logs, Azure Activity Log, and storage "
                    "logs for unexpected access or configuration changes."
                ),
            },
            {
                "title": "Create a scoped replacement",
                "body": (
                    "Prefer managed identities or workload identity federation. If a "
                    "secret is required, scope it to the minimum resource and lifetime."
                ),
            },
            {
                "title": "Deploy and verify",
                "body": (
                    "Update the deployment secret, redeploy, and confirm the service "
                    "can access only the intended Azure resources."
                ),
            },
            {
                "title": "Remove the value from source and history",
                "body": (
                    "Delete the credential from code and purge it from git history if "
                    "the repository was shared. Check for connection strings nearby."
                ),
            },
        ],
        "provider_url": "https://learn.microsoft.com/en-us/azure/storage/common/storage-account-keys-manage",
    },
    "stripe": {
        "id": "stripe",
        "title": "Stripe API key",
        "summary": "Roll the API key, review Stripe activity, and update the deployment secret.",
        "steps": [
            {
                "title": "Roll or revoke the key",
                "body": (
                    "In the Stripe Dashboard, roll the exposed secret key or delete "
                    "the restricted key. Rolling immediately expires the old key."
                ),
            },
            {
                "title": "Review Stripe activity",
                "body": (
                    "Check payments, refunds, customers, and webhook changes for "
                    "unexpected activity. Review team and API key changes."
                ),
            },
            {
                "title": "Create a restricted replacement",
                "body": (
                    "Use a restricted key with only the permissions the integration "
                    "needs, or Stripe Connect/scoped keys where applicable."
                ),
            },
            {
                "title": "Deploy and verify",
                "body": (
                    "Update the deployment secret, redeploy, and run a low-risk "
                    "transaction or webhook test to verify the new key."
                ),
            },
            {
                "title": "Remove the key from source and history",
                "body": (
                    "Delete the key from code and purge it from git history if the "
                    "repository was shared. Search for other live or test keys."
                ),
            },
        ],
        "provider_url": "https://docs.stripe.com/keys#rolling-keys",
    },
    "slack": {
        "id": "slack",
        "title": "Slack token",
        "summary": "Revoke the token, review Slack audit logs, and install a scoped replacement.",
        "steps": [
            {
                "title": "Revoke the token",
                "body": (
                    "Revoke the bot, user, or webhook token in the Slack app "
                    "configuration. Regenerate webhook URLs if one was exposed."
                ),
            },
            {
                "title": "Review Slack audit logs",
                "body": (
                    "Check for unexpected messages, app installations, channel "
                    "changes, or admin actions. Review workspace access logs."
                ),
            },
            {
                "title": "Create a scoped replacement",
                "body": (
                    "Install the app with only the scopes and channels it needs. "
                    "Prefer a dedicated bot user over personal user tokens."
                ),
            },
            {
                "title": "Deploy and verify",
                "body": (
                    "Update the deployment secret, redeploy, and confirm the "
                    "integration can post only to the intended channels."
                ),
            },
            {
                "title": "Remove the token from source and history",
                "body": (
                    "Delete the token from code and purge it from git history if "
                    "the repository was shared. Check for other Slack tokens."
                ),
            },
        ],
        "provider_url": "https://api.slack.com/authentication/rotation",
    },
    "private_key": {
        "id": "private_key",
        "title": "Private key",
        "summary": "Revoke the public key or certificate, generate a new key pair, and redeploy.",
        "steps": [
            {
                "title": "Revoke the corresponding public key or certificate",
                "body": (
                    "Remove the public key from the service, revoke the certificate, "
                    "or disable the key pair. Generating a new key without revoking "
                    "the old one does not close the exposure."
                ),
            },
            {
                "title": "Review access logs",
                "body": (
                    "Check SSH, TLS, VPN, and application logs for authentication "
                    "from unexpected addresses or at unexpected times."
                ),
            },
            {
                "title": "Generate a replacement key pair",
                "body": (
                    "Use a modern algorithm and key size, protect the private key "
                    "with a passphrase where supported, and keep it out of the repo."
                ),
            },
            {
                "title": "Deploy and verify",
                "body": (
                    "Install the new key or certificate, reload the service, and "
                    "verify the old key no longer authenticates."
                ),
            },
            {
                "title": "Purge the key from source and history",
                "body": (
                    "Delete the key material from the working tree and purge it from "
                    "git history. Treat any passphrase in the same file as exposed."
                ),
            },
        ],
        "provider_url": "https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html",
    },
    "database": {
        "id": "database",
        "title": "Database connection string",
        "summary": "Rotate the database password, review database logs, and update the connection secret.",
        "steps": [
            {
                "title": "Rotate the database credential",
                "body": (
                    "Change the password or revoke the database user's credentials. "
                    "If the user is shared, create a dedicated replacement user."
                ),
            },
            {
                "title": "Review database and network logs",
                "body": (
                    "Check connection logs, slow-query logs, and network flow logs "
                    "for unexpected source addresses or bulk reads."
                ),
            },
            {
                "title": "Create a least-privilege user",
                "body": (
                    "Grant only the schemas and operations the application needs. "
                    "Restrict network access to known application hosts."
                ),
            },
            {
                "title": "Deploy and verify",
                "body": (
                    "Update the deployment connection secret, redeploy, and verify "
                    "the application connects and the old password fails."
                ),
            },
            {
                "title": "Remove the URI from source and history",
                "body": (
                    "Delete the connection string from code and purge it from git "
                    "history if the repository was shared. Check backups and logs."
                ),
            },
        ],
        "provider_url": "https://cheatsheetseries.owasp.org/cheatsheets/Database_Security_Cheat_Sheet.html",
    },
    "jwt": {
        "id": "jwt",
        "title": "JSON Web Token / signing secret",
        "summary": "Rotate the signing key, invalidate outstanding tokens, and redeploy.",
        "steps": [
            {
                "title": "Rotate the signing key",
                "body": (
                    "Replace the signing secret or private key and publish the new "
                    "verification key. Invalidate outstanding tokens where possible."
                ),
            },
            {
                "title": "Review authentication logs",
                "body": (
                    "Check for token use from unexpected clients, privilege changes, "
                    "or abnormal session lifetimes."
                ),
            },
            {
                "title": "Use a managed key",
                "body": (
                    "Prefer a managed signing key with rotation support and a key id "
                    "in the token header. Avoid shared static secrets."
                ),
            },
            {
                "title": "Deploy and verify",
                "body": (
                    "Update the deployment secret, redeploy, and verify old tokens "
                    "are rejected while new logins work."
                ),
            },
            {
                "title": "Remove the secret from source and history",
                "body": (
                    "Delete the secret from code and purge it from git history if "
                    "the repository was shared."
                ),
            },
        ],
        "provider_url": "https://datatracker.ietf.org/doc/html/rfc8725",
    },
    "generic": {
        "id": "generic",
        "title": "API credential",
        "summary": "Identify the provider, revoke the credential, review activity, and deploy a replacement.",
        "steps": _GENERIC_STEPS,
        "provider_url": "https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html",
    },
}

_MATCHERS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("private_key", ("private key", "private_key", "privatekey", "rsa", "ssh", "pgp")),
    ("database", ("mongodb", "postgres", "mysql", "database", "connection string", "db_uri", "jdbc", "redis://", "amqp")),
    ("jwt", ("jwt", "json web token", "signing secret")),
    ("aws", ("aws", "amazon", "akia", "secret access key")),
    ("github", ("github", "ghp_", "github_pat", "gho_", "ghs_")),
    ("google", ("google", "gcp", "googleapis", "google api")),
    ("azure", ("azure", "microsoft", "storage account", "sas token")),
    ("stripe", ("stripe", "sk_live", "rk_live")),
    ("slack", ("slack", "xox")),
)


def _match_keys(secret_type: str, rule_id: str) -> Iterable[str]:
    haystack = f"{secret_type or ''} {rule_id or ''}".lower()
    for playbook_id, tokens in _MATCHERS:
        if any(token in haystack for token in tokens):
            yield playbook_id


def get_playbook(secret_type: str, rule_id: str) -> Dict[str, Any]:
    """Return a copy of the best playbook for a finding type."""
    for playbook_id in _match_keys(secret_type, rule_id):
        return copy.deepcopy(PLAYBOOKS[playbook_id])
    return copy.deepcopy(PLAYBOOKS["generic"])


__all__ = ["DISCLAIMER", "PLAYBOOKS", "get_playbook"]
