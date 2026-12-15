"""Rotation guidance mapping for secret response."""

import pytest

from services.scanning.secrets.secret_playbooks import PLAYBOOKS, get_playbook


@pytest.mark.parametrize(
    ("secret_type", "rule_id", "expected"),
    [
        ("AWS Access Key", "SECRET_AWSKEYDETECTOR", "aws"),
        ("GitHub Token", "github-pat", "github"),
        ("Google API Key", "google-api-key", "google"),
        ("Azure Storage Key", "azure-storage-key", "azure"),
        ("Stripe Access Key", "stripe-access-token", "stripe"),
        ("Slack Token", "slack-bot-token", "slack"),
        ("Private Key", "private-key", "private_key"),
        ("MongoDB URI", "SECRET_BASIC_AUTH", "database"),
        ("JSON Web Token", "jwt", "jwt"),
        ("High Entropy String", "SECRET_HIGH_ENTROPY_STRING", "generic"),
    ],
)
def test_playbook_mapping(secret_type, rule_id, expected):
    playbook = get_playbook(secret_type, rule_id)
    assert playbook["id"] == expected


def test_playbook_mapping_is_case_insensitive():
    assert get_playbook("", "GITHUB-PAT")["id"] == "github"


def test_unknown_type_falls_back_to_generic():
    assert get_playbook("Something New", "")["id"] == "generic"


def test_playbooks_are_complete():
    ids = set()
    for playbook_id, playbook in PLAYBOOKS.items():
        assert playbook["id"] == playbook_id
        ids.add(playbook_id)
        assert playbook["title"]
        assert playbook["summary"]
        assert len(playbook["steps"]) >= 4
        assert playbook["provider_url"].startswith("https://")
        for step in playbook["steps"]:
            assert step["title"]
            assert step["body"]

    assert ids == {
        "aws",
        "github",
        "google",
        "azure",
        "stripe",
        "slack",
        "private_key",
        "database",
        "jwt",
        "generic",
    }


def test_returned_playbook_is_a_copy():
    playbook = get_playbook("AWS Access Key", "")
    playbook["title"] = "mutated"
    assert PLAYBOOKS["aws"]["title"] == "AWS access key"
