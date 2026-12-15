"""Tests for deterministic Python dependency upgrades."""
import pytest

from services.ai.dependency_upgrade import (
    DependencyUpgradeError,
    ResolvedUpgrade,
    parse_pinned_requirement,
    render_upgraded_requirement,
    resolve_fixed_version,
)


class TestParsePinnedRequirement:
    def test_accepts_a_simple_pin(self):
        parsed = parse_pinned_requirement("django==4.2.0\n", "django")

        assert parsed.name == "django"
        assert parsed.extras == ""
        assert parsed.version == "4.2.0"
        assert parsed.line_index == 0

    def test_accepts_extras_spacing_and_a_comment(self):
        parsed = parse_pinned_requirement(
            "Django [argon2] == 4.2.0  # web framework\n", "django"
        )

        assert parsed.name == "Django"
        assert parsed.extras == "[argon2]"
        assert parsed.version == "4.2.0"

    def test_finds_the_package_among_other_lines(self):
        content = "flask==3.0.0\n# comment\n\ndjango==4.2.0\n"

        parsed = parse_pinned_requirement(content, "django")

        assert parsed.line_index == 3

    @pytest.mark.parametrize(
        "line",
        [
            "django>=4.2\n",
            "django==4.2 ; python_version<'3.12'\n",
            "django==4.2.*\n",
            "django @ https://example.com/django.whl\n",
            "-e git+https://example.com/django.git#egg=django\n",
            "django==4.2 \\\n",
        ],
    )
    def test_rejects_unsupported_requirements(self, line):
        with pytest.raises(DependencyUpgradeError, match="pinned"):
            parse_pinned_requirement(line, "django")

    def test_ignores_include_lines_and_reports_the_package_missing(self):
        with pytest.raises(DependencyUpgradeError, match="not found"):
            parse_pinned_requirement("-r base.txt\n", "django")

    def test_rejects_duplicate_package_lines(self):
        content = "django==4.2.0\ndjango==4.2.1\n"

        with pytest.raises(DependencyUpgradeError, match="more than one line"):
            parse_pinned_requirement(content, "django")

    def test_rejects_a_missing_package(self):
        with pytest.raises(DependencyUpgradeError, match="not found"):
            parse_pinned_requirement("flask==3.0.0\n", "django")

    def test_matches_normalized_names(self):
        parsed = parse_pinned_requirement(
            "Django.REST_framework==0.1\n", "django-rest-framework"
        )

        assert parsed.version == "0.1"


class TestRenderUpgradedRequirement:
    def test_replaces_only_the_version(self):
        content = "flask==3.0.0\nDjango [argon2] == 4.2.0  # web\n"
        parsed = parse_pinned_requirement(content, "django")

        updated = render_upgraded_requirement(content, parsed, "4.2.14")

        assert updated == (
            "flask==3.0.0\nDjango [argon2] == 4.2.14  # web\n"
        )

    def test_preserves_crlf_and_missing_final_newline(self):
        content = "flask==3.0.0\r\ndjango==4.2.0"
        parsed = parse_pinned_requirement(content, "django")

        updated = render_upgraded_requirement(content, parsed, "4.2.14")

        assert updated == "flask==3.0.0\r\ndjango==4.2.14"


class TestResolveFixedVersion:
    async def test_picks_the_lowest_fixed_version_above_current(self):
        async def lookup(name, version):
            return [
                {"id": "GHSA-1", "fixed_versions": ["4.2.14", "4.2.9"]},
                {"id": "GHSA-2", "fixed_versions": ["4.2.10"]},
            ]

        result = await resolve_fixed_version(
            "django", "4.2.0", lookup=lookup
        )

        assert isinstance(result, ResolvedUpgrade)
        assert result.version == "4.2.9"
        assert result.advisory_ids == ["GHSA-1", "GHSA-2"]

    async def test_ignores_invalid_and_older_versions(self):
        async def lookup(name, version):
            return [
                {"id": "GHSA-1", "fixed_versions": ["not-a-version", "4.1.9"]},
                {"id": "GHSA-2", "fixed_versions": ["4.2.1"]},
            ]

        result = await resolve_fixed_version(
            "django", "4.2.0", lookup=lookup
        )

        assert result.version == "4.2.1"

    async def test_fails_closed_without_fixed_versions(self):
        async def lookup(name, version):
            return [{"id": "GHSA-1", "fixed_versions": []}]

        with pytest.raises(DependencyUpgradeError, match="no fixed version"):
            await resolve_fixed_version("django", "4.2.0", lookup=lookup)

    async def test_fails_closed_on_an_invalid_current_version(self):
        async def lookup(name, version):
            return [{"id": "GHSA-1", "fixed_versions": ["4.2.14"]}]

        with pytest.raises(DependencyUpgradeError, match="invalid version"):
            await resolve_fixed_version("django", "latest", lookup=lookup)

    async def test_fails_closed_when_the_lookup_errors(self):
        async def lookup(name, version):
            raise RuntimeError("network down")

        with pytest.raises(DependencyUpgradeError, match="OSV lookup failed"):
            await resolve_fixed_version("django", "4.2.0", lookup=lookup)
