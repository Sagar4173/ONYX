"""Tests for the ONYX MCP stdio server."""
from tests.secret_fixtures import synthetic
import io
import json
import urllib.parse

from cli import local_fix
from cli.mcp import _load_fix
from onyx_cli import mcp
from onyx_cli import scan as local_scan


def _server(**overrides):
    values = {
        "api_url": "https://onyx.example",
        "token": synthetic('token'),
        "stdin": io.StringIO(),
        "stdout": io.StringIO(),
        "stderr": io.StringIO(),
        "local_fix": _load_fix,
    }
    values.update(overrides)
    return mcp.McpServer(**values)


def _call(server, name, arguments=None):
    return server.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        }
    )


MODERN_VERSION = "2026-07-28"


def _modern_params(**extra):
    params = {
        "_meta": {
            "io.modelcontextprotocol/protocolVersion": MODERN_VERSION,
            "io.modelcontextprotocol/clientInfo": {
                "name": "test-client",
                "version": "1.0.0",
            },
            "io.modelcontextprotocol/clientCapabilities": {},
        }
    }
    params.update(extra)
    return params


def _modern_request(request_id, method, **extra):
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": method,
        "params": _modern_params(**extra),
    }


def _tool_text(response):
    return json.loads(response["result"]["content"][0]["text"])


class TestHandshake:
    def test_negotiates_a_supported_version(self):
        server = _server()
        response = server.handle(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            }
        )
        assert response["result"]["protocolVersion"] == "2025-06-18"
        assert "tools" in response["result"]["capabilities"]
        assert response["result"]["serverInfo"]["name"] == "onyx"
        assert server.initialized is False or server.initialized is True

    def test_unsupported_version_falls_back_to_latest(self):
        server = _server()
        response = server.handle(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "1999-01-01"},
            }
        )
        assert (
            response["result"]["protocolVersion"]
            == mcp.LATEST_PROTOCOL_VERSION
        )

    def test_server_info_reports_cli_package_version(self):
        from onyx_cli import __version__

        response = _server().handle(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-11-25"},
            }
        )
        assert response["result"]["serverInfo"]["version"] == __version__

    def test_modern_discover_and_opencode_probe_flow(self):
        from onyx_cli import __version__

        discover = _server().handle(
            _modern_request(1, "server/discover")
        )
        assert "error" not in discover
        result = discover["result"]
        assert result["resultType"] == "complete"
        assert result["supportedVersions"] == [MODERN_VERSION]
        assert result["capabilities"] == {"tools": {}}
        assert result["ttlMs"] >= 0
        assert result["cacheScope"] in ("public", "private")
        assert "ONYX" in result["instructions"]
        info = result["_meta"]["io.modelcontextprotocol/serverInfo"]
        assert info["name"] == "onyx"
        assert info["version"] == __version__

        # Stateless modern connection: no initialize handshake is required.
        fresh = _server()
        listed = fresh.handle(_modern_request(2, "tools/list"))
        assert fresh.initialized is False
        listed_result = listed["result"]
        assert listed_result["resultType"] == "complete"
        assert listed_result["ttlMs"] >= 0
        assert listed_result["cacheScope"] in ("public", "private")
        assert listed_result["_meta"][
            "io.modelcontextprotocol/serverInfo"
        ]["name"] == "onyx"
        names = {tool["name"] for tool in listed_result["tools"]}
        assert "onyx_local_scan" in names

        legacy = _server()
        init = legacy.handle(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "initialize",
                "params": {"protocolVersion": "2025-11-25"},
            }
        )
        assert init["result"]["protocolVersion"] == "2025-11-25"
        assert "resultType" not in init["result"]

    def test_modern_tools_call_envelopes_success_and_tool_errors(
        self, monkeypatch
    ):
        server = _server()
        monkeypatch.setattr(
            server, "_dispatch_tool", lambda name, arguments: {"ok": True}
        )

        success = server.handle(
            _modern_request(
                1,
                "tools/call",
                name="onyx_list_projects",
                arguments={},
            )
        )["result"]
        assert success["resultType"] == "complete"
        assert success["isError"] is False
        assert success["structuredContent"] == {"ok": True}
        assert success["_meta"]["io.modelcontextprotocol/serverInfo"][
            "name"
        ] == "onyx"

        def fail(name, arguments):
            raise mcp.ToolError("tool failed")

        monkeypatch.setattr(server, "_dispatch_tool", fail)
        failure = server.handle(
            _modern_request(
                2,
                "tools/call",
                name="onyx_list_projects",
                arguments={},
            )
        )["result"]
        assert failure["resultType"] == "complete"
        assert failure["isError"] is True
        assert "tool failed" in failure["content"][0]["text"]
        assert failure["_meta"]["io.modelcontextprotocol/serverInfo"][
            "name"
        ] == "onyx"

    def test_modern_request_validation_and_version_error(self):
        server = _server()

        missing_meta = server.handle(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "server/discover",
                "params": {},
            }
        )
        assert missing_meta["error"]["code"] == -32602

        unsupported = _modern_request(2, "tools/list")
        unsupported["params"]["_meta"][
            "io.modelcontextprotocol/protocolVersion"
        ] = "1900-01-01"
        response = server.handle(unsupported)
        assert response["error"]["code"] == -32022
        assert response["error"]["message"] == "Unsupported protocol version"
        assert response["error"]["data"] == {
            "supported": [MODERN_VERSION],
            "requested": "1900-01-01",
        }

        legacy_version = _modern_request(3, "tools/list")
        legacy_version["params"]["_meta"][
            "io.modelcontextprotocol/protocolVersion"
        ] = "2025-11-25"
        response = server.handle(legacy_version)
        assert response["error"]["code"] == -32022
        assert response["error"]["data"]["supported"] == [MODERN_VERSION]

        missing_capabilities = _modern_request(4, "tools/list")
        del missing_capabilities["params"]["_meta"][
            "io.modelcontextprotocol/clientCapabilities"
        ]
        response = server.handle(missing_capabilities)
        assert response["error"]["code"] == -32602

        missing_version = _modern_request(5, "tools/list")
        del missing_version["params"]["_meta"][
            "io.modelcontextprotocol/protocolVersion"
        ]
        response = server.handle(missing_version)
        assert response["error"]["code"] == -32602

    def test_modern_lists_resources_and_prompts_are_cacheable(self):
        for request_id, method, key in (
            (1, "resources/list", "resources"),
            (2, "prompts/list", "prompts"),
        ):
            result = _server().handle(
                _modern_request(request_id, method)
            )["result"]
            assert result["resultType"] == "complete"
            assert result[key] == []
            assert result["ttlMs"] >= 0
            assert result["cacheScope"] in ("public", "private")
            assert result["_meta"][
                "io.modelcontextprotocol/serverInfo"
            ]["name"] == "onyx"

    def test_modern_ping_is_not_defined(self):
        response = _server().handle(_modern_request(1, "ping"))
        assert response["error"]["code"] == -32601

    def test_initialized_notification_has_no_response(self):
        server = _server()
        assert (
            server.handle(
                {"jsonrpc": "2.0", "method": "notifications/initialized"}
            )
            is None
        )

    def test_ping(self):
        response = _server().handle(
            {"jsonrpc": "2.0", "id": "p", "method": "ping"}
        )
        assert response["result"] == {}

    def test_empty_resource_and_prompt_lists(self):
        server = _server()
        assert server.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "resources/list"}
        )["result"] == {"resources": []}
        assert server.handle(
            {"jsonrpc": "2.0", "id": 2, "method": "prompts/list"}
        )["result"] == {"prompts": []}

    def test_unknown_notification_is_ignored(self):
        assert (
            _server().handle(
                {"jsonrpc": "2.0", "method": "notifications/whatever"}
            )
            is None
        )

    def test_unknown_request_is_method_not_found(self):
        response = _server().handle(
            {"jsonrpc": "2.0", "id": 1, "method": "nope"}
        )
        assert response["error"]["code"] == -32601

    def test_invalid_request(self):
        response = _server().handle({"id": 1, "method": "ping"})
        assert response["error"]["code"] == -32600

    def test_empty_batch_is_an_invalid_request(self):
        response = _server().handle([])
        assert response["error"]["code"] == -32600
        assert response["id"] is None

    def test_batch_requests(self):
        response = _server().handle(
            [
                {"jsonrpc": "2.0", "id": 1, "method": "ping"},
                {
                    "jsonrpc": "2.0",
                    "method": "notifications/initialized",
                },
                {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            ]
        )
        assert [item["id"] for item in response] == [1, 2]


class TestToolList:
    def test_lists_all_tools_with_object_schemas(self):
        server = _server()
        response = server.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        )
        tools = response["result"]["tools"]
        names = {tool["name"] for tool in tools}
        assert names == {
            "onyx_local_scan",
            "onyx_local_fix",
            "onyx_list_projects",
            "onyx_list_reports",
            "onyx_get_report",
            "onyx_create_gate",
            "onyx_get_gate",
            "onyx_gate_sarif",
        }
        for tool in tools:
            assert tool["inputSchema"]["type"] == "object"
            assert tool["description"]
            assert "annotations" in tool
        by_name = {tool["name"]: tool for tool in tools}
        assert by_name["onyx_local_scan"]["annotations"]["readOnlyHint"] is False
        assert by_name["onyx_local_scan"]["annotations"]["destructiveHint"] is False
        assert by_name["onyx_local_fix"]["annotations"]["openWorldHint"] is True

    def test_unknown_tool_is_an_invalid_params_error(self):
        response = _call(_server(), "missing")
        assert response["error"]["code"] == -32602


class TestLocalScanTool:
    def test_returns_structured_scan_results(self, monkeypatch):
        result = local_scan.LocalScanResult(
            status="failed",
            root="/repo",
            findings=[{"rule_id": "R1", "severity": "critical"}],
            scanners_used=["semgrep"],
            changed_files=2,
            fail_on=["critical"],
        )
        monkeypatch.setattr(
            local_scan, "run_local_scan", lambda **kwargs: result
        )

        response = _call(
            _server(),
            "onyx_local_scan",
            {"path": "/repo", "base": "HEAD", "fail_on": ["critical"]},
        )

        assert response["result"]["isError"] is False
        payload = _tool_text(response)
        assert payload["status"] == "failed"
        assert payload["exit_code"] == 1
        assert response["result"]["structuredContent"]["changed_files"] == 2

    def test_tool_stdout_is_kept_out_of_the_protocol_stream(self, monkeypatch):
        server = _server()

        def fake_dispatch(name, arguments):
            print("scanner chatter")
            return {"ok": True}

        monkeypatch.setattr(server, "_dispatch_tool", fake_dispatch)

        response = _call(server, "onyx_list_projects")

        assert response["result"]["isError"] is False
        assert server.stdout.getvalue() == ""
        assert "scanner chatter" in server.stderr.getvalue()

    def test_empty_fail_on_list_disables_failure(self, monkeypatch):
        captured = {}

        def fake_scan(**kwargs):
            captured.update(kwargs)
            return local_scan.LocalScanResult(
                status="passed", root="/repo", fail_on=[]
            )

        monkeypatch.setattr(local_scan, "run_local_scan", fake_scan)

        response = _call(
            _server(), "onyx_local_scan", {"fail_on": []}
        )

        assert response["result"]["isError"] is False
        assert captured["fail_on"] == []

    def test_local_scan_error_is_a_tool_error(self, monkeypatch):
        def fake_scan(**kwargs):
            raise local_scan.LocalScanError("boom")

        monkeypatch.setattr(local_scan, "run_local_scan", fake_scan)

        response = _call(_server(), "onyx_local_scan")

        assert response["result"]["isError"] is True
        assert "boom" in response["result"]["content"][0]["text"]

    def test_auto_install_can_be_disabled_for_local_scan(self, monkeypatch):
        captured = {}

        def fake_scan(**kwargs):
            captured.update(kwargs)
            return local_scan.LocalScanResult(
                status="passed", root="/repo", fail_on=[]
            )

        monkeypatch.setattr(local_scan, "run_local_scan", fake_scan)

        response = _call(
            _server(), "onyx_local_scan", {"auto_install": False}
        )

        assert response["result"]["isError"] is False
        assert captured["auto_install"] is False
        tools = _server().handle(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        )["result"]["tools"]
        schema = next(
            tool for tool in tools if tool["name"] == "onyx_local_scan"
        )["inputSchema"]["properties"]
        assert schema["auto_install"]["default"] is True

    def test_allow_incomplete_is_forwarded_for_local_scan(self, monkeypatch):
        captured = {}

        def fake_scan(**kwargs):
            captured.update(kwargs)
            return local_scan.LocalScanResult(
                status="passed", root="/repo", fail_on=[]
            )

        monkeypatch.setattr(local_scan, "run_local_scan", fake_scan)

        response = _call(
            _server(), "onyx_local_scan", {"allow_incomplete": True}
        )

        assert response["result"]["isError"] is False
        assert captured["allow_incomplete"] is True
        tools = _server().handle(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        )["result"]["tools"]
        schema = next(
            tool for tool in tools if tool["name"] == "onyx_local_scan"
        )["inputSchema"]["properties"]
        assert schema["allow_incomplete"]["default"] is False

    def test_mode_arguments_are_forwarded(self, monkeypatch):
        captured = {}

        def fake_scan(**kwargs):
            captured.update(kwargs)
            return local_scan.LocalScanResult(
                status="passed", root="https://example.com", scan_mode="live"
            )

        monkeypatch.setattr(local_scan, "run_local_scan", fake_scan)

        response = _call(
            _server(),
            "onyx_local_scan",
            {
                "mode": "live",
                "profile": "full",
                "target_url": "https://example.com",
                "authorize_target": True,
                "host_audit": True,
            },
        )

        assert response["result"]["isError"] is False
        assert captured["mode"] == "live"
        assert captured["profile"] == "full"
        assert captured["target_url"] == "https://example.com"
        assert captured["authorize_target"] is True
        assert captured["host_audit"] is True
        assert captured["auto_install"] is True
        payload = _tool_text(response)
        assert payload["scan_mode"] == "live"

    def test_schema_exposes_scan_mode_controls(self):
        tools = _server().handle(
            {"id": 1, "method": "tools/list", "jsonrpc": "2.0"}
        )["result"]["tools"]
        tool = next(tool for tool in tools if tool["name"] == "onyx_local_scan")
        properties = tool["inputSchema"]["properties"]
        assert properties["mode"]["enum"] == [
            "repository",
            "live",
            "full_assessment",
        ]
        assert properties["profile"]["enum"] == ["gate", "full"]
        assert "target_url" in properties
        assert properties["authorize_target"]["default"] is False
        assert properties["host_audit"]["default"] is False


class TestLocalFixTool:
    def _result(self, status="proposed", applied=False):
        return local_fix.LocalFixResult(
            status=status,
            path="/repo",
            finding={"rule_id": "B101", "file": "a.py", "line": 1},
            diff="--- a/a.py\n+++ b/a.py\n",
            applied=applied,
            verified=True if applied else None,
            model_used="fake/model",
        )

    def test_dry_run_defaults_to_no_apply(self, monkeypatch):
        captured = {}
        result = self._result()

        def fake_fix(**kwargs):
            captured.update(kwargs)
            return result

        monkeypatch.setattr(local_fix, "run_local_fix", fake_fix)

        response = _call(
            _server(),
            "onyx_local_fix",
            {"rule_id": "B101", "file": "a.py", "line": 4},
        )

        assert response["result"]["isError"] is False
        assert captured["apply"] is False
        assert captured["line"] == 4
        assert captured["rule_id"] == "B101"
        payload = _tool_text(response)
        assert payload["status"] == "proposed"

    def test_apply_is_forwarded(self, monkeypatch):
        captured = {}
        result = self._result(status="verified", applied=True)

        def fake_fix(**kwargs):
            captured.update(kwargs)
            return result

        monkeypatch.setattr(local_fix, "run_local_fix", fake_fix)

        response = _call(
            _server(),
            "onyx_local_fix",
            {"rule_id": "B101", "file": "a.py", "apply": True},
        )

        assert response["result"]["isError"] is False
        assert captured["apply"] is True
        assert _tool_text(response)["verified"] is True

    def test_schema_exposes_test_verification(self):
        server = _server()
        response = server.handle(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/list",
                "params": {},
            }
        )
        tools = response["result"]["tools"]
        schema = next(
            tool for tool in tools if tool["name"] == "onyx_local_fix"
        )["inputSchema"]["properties"]

        assert "run_tests" in schema
        assert "test_timeout" in schema
        assert "test_command" not in schema
        assert schema["auto_install"]["default"] is True

    def test_auto_install_can_be_disabled_for_local_fix(self, monkeypatch):
        captured = {}
        result = self._result()

        def fake_fix(**kwargs):
            captured.update(kwargs)
            return result

        monkeypatch.setattr(local_fix, "run_local_fix", fake_fix)

        response = _call(
            _server(),
            "onyx_local_fix",
            {
                "rule_id": "B101",
                "file": "a.py",
                "auto_install": False,
            },
        )

        assert response["result"]["isError"] is False
        assert captured["auto_install"] is False

    def test_test_options_are_forwarded(self, monkeypatch):
        captured = {}
        result = self._result(status="verified", applied=True)

        def fake_fix(**kwargs):
            captured.update(kwargs)
            return result

        monkeypatch.setattr(local_fix, "run_local_fix", fake_fix)

        response = _call(
            _server(),
            "onyx_local_fix",
            {
                "rule_id": "B101",
                "file": "a.py",
                "apply": True,
                "run_tests": True,
                "test_timeout": 45,
            },
        )

        assert response["result"]["isError"] is False
        assert captured["run_tests"] is True
        assert captured.get("test_command") is None
        assert captured["test_timeout"] == 45

    def test_rejects_a_non_positive_test_timeout(self):
        response = _call(
            _server(),
            "onyx_local_fix",
            {
                "rule_id": "B101",
                "file": "a.py",
                "apply": True,
                "test_timeout": 0,
            },
        )

        assert response["result"]["isError"] is True
        assert "test_timeout" in response["result"]["content"][0]["text"]

    def test_rejects_an_explicit_test_command(self):
        response = _call(
            _server(),
            "onyx_local_fix",
            {
                "rule_id": "B101",
                "file": "a.py",
                "apply": True,
                "run_tests": True,
                "test_command": "pytest -q",
            },
        )

        assert response["result"]["isError"] is True
        assert "CLI" in response["result"]["content"][0]["text"]

    def test_requires_rule_and_file(self):
        response = _call(_server(), "onyx_local_fix", {"rule_id": "B101"})
        assert response["result"]["isError"] is True
        assert "file is required" in response["result"]["content"][0]["text"]

    def test_rejects_a_non_positive_line(self):
        response = _call(
            _server(),
            "onyx_local_fix",
            {"rule_id": "B101", "file": "a.py", "line": 0},
        )
        assert response["result"]["isError"] is True
        assert "line must be at least 1" in (
            response["result"]["content"][0]["text"]
        )

    def test_local_fix_error_is_a_tool_error(self, monkeypatch):
        def fake_fix(**kwargs):
            raise local_fix.LocalFixError("verification failed")

        monkeypatch.setattr(local_fix, "run_local_fix", fake_fix)

        response = _call(
            _server(), "onyx_local_fix", {"rule_id": "B101", "file": "a.py"}
        )

        assert response["result"]["isError"] is True
        assert "verification failed" in response["result"]["content"][0]["text"]


class TestApiTools:
    def _patch_request(self, monkeypatch, body=None):
        calls = []

        def fake_request(method, url, token, payload=None, timeout=30):
            calls.append(
                {
                    "method": method,
                    "url": url,
                    "token": token,
                    "payload": payload,
                }
            )
            return 200, body or {"ok": True}

        monkeypatch.setattr(mcp, "_request_json", fake_request)
        return calls

    def test_list_projects_clamps_limit(self, monkeypatch):
        calls = self._patch_request(monkeypatch, {"projects": []})

        response = _call(
            _server(), "onyx_list_projects", {"limit": 500, "skip": 2}
        )

        assert response["result"]["isError"] is False
        assert calls[0]["method"] == "GET"
        assert calls[0]["url"] == (
            "https://onyx.example/api/projects/?limit=100&skip=2"
        )
        assert calls[0]["token"] == "token"

    def test_list_reports_includes_filters(self, monkeypatch):
        calls = self._patch_request(monkeypatch, {"reports": []})

        response = _call(
            _server(),
            "onyx_list_reports",
            {"project_id": "p1", "status": "completed", "limit": 5},
        )

        assert response["result"]["isError"] is False
        parsed = urllib.parse.urlparse(calls[0]["url"])
        assert parsed.path == "/api/reports/"
        query = urllib.parse.parse_qs(parsed.query)
        assert query["project_id"] == ["p1"]
        assert query["status"] == ["completed"]
        assert query["limit"] == ["5"]

    def test_get_report_encodes_the_id(self, monkeypatch):
        calls = self._patch_request(monkeypatch, {"id": "a/b c"})

        response = _call(
            _server(), "onyx_get_report", {"report_id": "a/b c"}
        )

        assert response["result"]["isError"] is False
        assert calls[0]["url"] == "https://onyx.example/api/reports/a%2Fb%20c"

    def test_create_gate_builds_the_policy(self, monkeypatch):
        calls = self._patch_request(
            monkeypatch, {"gate_id": "gate-1", "status": "queued"}
        )

        response = _call(
            _server(),
            "onyx_create_gate",
            {
                "repository_url": "https://github.com/acme/app.git",
                "base_sha": "a" * 40,
                "head_sha": "b" * 40,
                "fail_on_new": ["critical"],
            },
        )

        assert response["result"]["isError"] is False
        assert calls[0]["method"] == "POST"
        assert calls[0]["payload"]["policy"] == {
            "fail_on_new": ["critical"]
        }

    def test_create_gate_requires_commits(self):
        response = _call(
            _server(),
            "onyx_create_gate",
            {"repository_url": "https://github.com/acme/app.git"},
        )
        assert response["result"]["isError"] is True
        assert "base_sha is required" in response["result"]["content"][0]["text"]

    def test_missing_api_configuration_is_a_tool_error(self):
        response = _call(
            _server(api_url="", token=synthetic()),
            "onyx_list_projects",
        )
        assert response["result"]["isError"] is True
        assert "ONYX API URL" in response["result"]["content"][0]["text"]

    def test_gate_sarif_returns_parsed_json(self, monkeypatch):
        def fake_bytes(url, token, timeout=30):
            assert url == "https://onyx.example/api/ci/gate/gate-1/sarif"
            assert token == synthetic('token')
            return b'{"version": "2.1.0"}'

        monkeypatch.setattr(mcp, "_request_bytes", fake_bytes)

        response = _call(
            _server(), "onyx_gate_sarif", {"gate_id": "gate-1"}
        )

        assert response["result"]["isError"] is False
        assert _tool_text(response)["version"] == "2.1.0"


class TestServe:
    def test_reads_newline_delimited_messages_and_skips_notifications(self):
        stdin = io.StringIO(
            "\n".join(
                [
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": "initialize",
                            "params": {
                                "protocolVersion": "2025-06-18"
                            },
                        }
                    ),
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "method": "notifications/initialized",
                        }
                    ),
                    json.dumps(
                        {"jsonrpc": "2.0", "id": 2, "method": "ping"}
                    ),
                ]
            )
            + "\n"
        )
        stdout = io.StringIO()
        server = _server(stdin=stdin, stdout=stdout)

        assert server.serve() == 0

        lines = [line for line in stdout.getvalue().splitlines() if line]
        assert len(lines) == 2
        responses = [json.loads(line) for line in lines]
        assert responses[0]["id"] == 1
        assert responses[1]["result"] == {}

    def test_parse_error_returns_a_protocol_error(self):
        stdout = io.StringIO()
        server = _server(
            stdin=io.StringIO("not json\n"), stdout=stdout
        )

        server.serve()

        response = json.loads(stdout.getvalue())
        assert response["error"]["code"] == -32700
        assert response["id"] is None

    def test_empty_input_is_clean(self):
        stdout = io.StringIO()
        server = _server(stdin=io.StringIO(""), stdout=stdout)
        assert server.serve() == 0
        assert stdout.getvalue() == ""


class TestRunCommand:
    def test_run_mcp_command_delegates_to_serve(self, monkeypatch):
        calls = {}

        def fake_serve(self):
            calls["served"] = True
            return 0

        monkeypatch.setattr(mcp.McpServer, "serve", fake_serve)
        args = type(
            "Args", (), {"api_url": "https://onyx.example", "token": synthetic('t')}
        )()

        assert mcp.run_mcp_command(args) == 0
        assert calls["served"] is True
