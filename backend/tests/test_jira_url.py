from tests.secret_fixtures import synthetic

import ipaddress
import socket

import pytest

from services.integrations.jira_url import (
    JiraUrlError,
    ensure_public_jira_host,
    normalize_jira_site,
    resolve_public_addresses,
    resolve_public_jira_host,
)


def resolver_for(address, family=None):
    if family is None:
        family = socket.AF_INET6 if ":" in address else socket.AF_INET

    def resolve(host, port, type=socket.SOCK_STREAM):
        sockaddr = (address, port, 0, 0) if family == socket.AF_INET6 else (address, port)
        return [(family, type, 6, "", sockaddr)]

    return resolve


def test_accepts_cloud_site_and_strips_trailing_slash():
    assert (
        normalize_jira_site("https://acme.atlassian.net/")
        == "https://acme.atlassian.net"
    )


def test_accepts_server_context_path():
    assert (
        normalize_jira_site("https://jira.example.com/jira/")
        == "https://jira.example.com/jira"
    )


def test_lowercases_host_and_strips_trailing_dot():
    assert (
        normalize_jira_site("https://JIRA.Example.COM./")
        == "https://jira.example.com"
    )


def test_encodes_idna_host():
    assert (
        normalize_jira_site("https://b\u00fccher.example/")
        == "https://xn--bcher-kva.example"
    )


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "http://acme.atlassian.net",
        "ftp://acme.atlassian.net",
        "https://",
        synthetic("https://", "user:", "pass", "@acme.atlassian.net"),
        "https://acme.atlassian.net?x=1",
        "https://acme.atlassian.net#frag",
        "https://acme.atlassian.net/../x",
        "https://acme.atlassian.net/a/./b",
        "https://acme.atlassian.net/a//b",
        "https://acme.atlassian.net/%2e%2e/x",
        "https://acme.atlassian.net\\evil",
        "https://acme.atlassian.net/\x00",
        "https://acme.atlassian.net:99999",
        "https://[::1",
        "https://localhost",
        "https://jira.local",
        "https://jira.internal",
        "https://jira.localhost",
        "https://jira",
        "https://jira%2eexample.com",
        "https://jira_.example.com",
        "https://-jira.example.com",
        "https://jira-.example.com",
        "https://jira..example.com",
        "https://jira .example.com",
        "https://@jira.example.com",
    ],
)
def test_rejects_unsafe_or_malformed_urls(value):
    with pytest.raises(JiraUrlError):
        normalize_jira_site(value)


def test_accepts_custom_https_port():
    assert (
        normalize_jira_site("https://jira.example.com:8443/")
        == "https://jira.example.com:8443"
    )


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "169.254.169.254",
        str(ipaddress.IPv4Address(0)),
        "::1",
        "fc00::1",
        "fe80::1",
        "fec0::1",
        "ff02::1",
        "::ffff:127.0.0.1",
        "::ffff:0:127.0.0.1",
        "::a9fe:a9fe",
        "64:ff9b::7f00:1",
        "64:ff9b::a9fe:a9fe",
        "64:ff9b:1::127.0.0.1",
        "64:ff9b:1::8.8.8.8",
        "64:ff9b:1::808:808",
        "::8.8.8.8",
        "::a9fe:a9fe",
        "2001:20::1",
        "2001:30::1",
        "2001:2::1",
        "2001:3::1",
        "2002:7f00:1::1",
        "2001:0000:4136:e378:8000:63bf:3fff:fdd2",
    ],
)
def test_rejects_private_resolutions(address):
    with pytest.raises(JiraUrlError):
        ensure_public_jira_host(
            "https://jira.example.com",
            resolver=resolver_for(address),
        )


def test_accepts_public_resolution():
    ensure_public_jira_host(
        "https://jira.example.com",
        resolver=resolver_for("93.184.216.34"),
    )


def test_accepts_public_ipv6_resolution():
    ensure_public_jira_host(
        "https://jira.example.com",
        resolver=resolver_for("2606:4700::1111"),
    )
    ensure_public_jira_host(
        "https://jira.example.com",
        resolver=resolver_for("2001:4860:4860::8888"),
    )


def test_accepts_nat64_embedding_a_public_address():
    ensure_public_jira_host(
        "https://jira.example.com",
        resolver=resolver_for("64:ff9b::5db8:d822"),
    )


def test_returns_the_first_validated_address():
    assert (
        resolve_public_jira_host(
            "https://jira.example.com",
            resolver=resolver_for("93.184.216.34"),
        )
        == "93.184.216.34"
    )


def test_resolve_public_addresses_returns_every_validated_address():
    def dual_stack(host, port, type=socket.SOCK_STREAM):
        return [
            (socket.AF_INET, type, 6, "", ("93.184.216.34", port)),
            (
                socket.AF_INET6,
                type,
                6,
                "",
                ("2606:4700::1111", port, 0, 0),
            ),
        ]

    assert resolve_public_addresses(
        "jira.example.com",
        443,
        resolver=dual_stack,
    ) == ["93.184.216.34", "2606:4700::1111"]


def test_unresolvable_host_and_private_resolution_share_a_generic_error():
    def failing(host, port, type=socket.SOCK_STREAM):
        raise socket.gaierror("no such host")

    with pytest.raises(JiraUrlError) as failed:
        ensure_public_jira_host("https://jira.example.com", resolver=failing)
    with pytest.raises(JiraUrlError) as private:
        ensure_public_jira_host(
            "https://jira.example.com",
            resolver=resolver_for("127.0.0.1"),
        )

    assert "could not be resolved" not in str(failed.value)
    assert str(failed.value) == str(private.value)


def test_rejects_public_site_when_any_resolution_is_private():
    def mixed(host, port, type=socket.SOCK_STREAM):
        return [
            (socket.AF_INET, type, 6, "", ("93.184.216.34", port)),
            (socket.AF_INET, type, 6, "", ("10.0.0.7", port)),
        ]

    with pytest.raises(JiraUrlError):
        ensure_public_jira_host("https://jira.example.com", resolver=mixed)


def test_rejects_unresolvable_host():
    def failing(host, port, type=socket.SOCK_STREAM):
        raise socket.gaierror("no such host")

    with pytest.raises(JiraUrlError):
        ensure_public_jira_host("https://jira.example.com", resolver=failing)


def test_rejects_private_ip_literal():
    with pytest.raises(JiraUrlError):
        ensure_public_jira_host(
            "https://127.0.0.1",
            resolver=resolver_for("127.0.0.1"),
        )
