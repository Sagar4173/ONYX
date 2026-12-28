import { describe, expect, it } from "vitest";
import { fieldManualIntents } from "./fieldManualData";

const byId = Object.fromEntries(fieldManualIntents.map((intent) => [intent.id, intent]));

describe("field manual data", () => {
  it("contains the six intents in order with labels and docs anchors", () => {
    expect(fieldManualIntents.map((intent) => intent.id)).toEqual([
      "before-push",
      "pull-request",
      "ci-pipeline",
      "local-fix",
      "mcp",
      "self-host",
    ]);
    expect(fieldManualIntents.map((intent) => intent.label)).toEqual([
      "Before I push",
      "On every PR",
      "In my CI",
      "Fix locally",
      "With an AI agent",
      "Self-host",
    ]);
    for (const intent of fieldManualIntents) {
      expect(intent.title).toBeTruthy();
      expect(intent.description).toBeTruthy();
      expect(intent.prerequisites.length).toBeGreaterThan(0);
      expect(intent.commands.length).toBeGreaterThan(0);
      expect(intent.outcome).toBeTruthy();
      expect(intent.docsHrefs.length).toBeGreaterThan(0);
      expect(intent.docsHrefs.every((link) => link.href.startsWith("/documentation#"))).toBe(true);
    }
  });

  it("uses the approved fixed command strings", () => {
    expect(byId["before-push"].commands.map((command) => command.code)).toEqual([
      "npm install -g onyx-security-cli",
      "onyx scan",
      "onyx scan --staged",
      "onyx hooks install",
    ]);
    expect(byId["pull-request"].commands.map((command) => command.code)).toEqual([
      "onyx gate",
      "onyx gate --sarif onyx.sarif",
    ]);
    expect(byId["ci-pipeline"].commands[0].code).toContain("/api/ci/gate");
    expect(byId["ci-pipeline"].commands[0].code).toContain('"base_sha": "<base-sha>"');
    expect(byId["ci-pipeline"].commands[2].code).toContain("/sarif");
    expect(byId["local-fix"].commands.map((command) => command.code)).toEqual([
      "onyx fix",
      "onyx fix --apply",
      "onyx fix --apply --tests",
    ]);
    expect(byId.mcp.commands[0].code).toBe("onyx mcp");
    expect(byId.mcp.commands[1].code).toContain('"mcpServers"');
    expect(byId.mcp.commands[1].code).toContain('"command": "onyx"');
    expect(byId.mcp.commands[1].code).toContain("<your ONYX API token>");
    expect(byId.mcp.commands[1].code).not.toContain("/path/to/onyx");
    expect(byId["self-host"].commands.map((command) => command.code)).toEqual([
      "git clone https://github.com/Sagar4173/ONYX.git",
      "cd ONYX",
      "cp backend/.env.example backend/.env",
      "docker compose up -d --build",
    ]);
  });

  it("describes exact staged scans and managed pre-commit and pre-push hooks", () => {
    const commands = Object.fromEntries(
      byId["before-push"].commands.map((command) => [command.id, command])
    );
    expect(commands["scan-staged"].note).toContain("exact staged index contents");
    expect(commands["hooks-install"].note).toContain("pre-commit");
    expect(commands["hooks-install"].note).toContain("pre-push");
    expect(commands["hooks-install"].note).toContain("chained");
    expect(byId["before-push"].role).toContain("pre-commit");
    expect(JSON.stringify(fieldManualIntents)).not.toContain("working-tree contents");
  });

  it("keeps every command line copyable without horizontal clipping", () => {
    const lines = fieldManualIntents.flatMap((intent) =>
      intent.commands.flatMap((command) => command.code.split("\n"))
    );
    for (const line of lines) {
      expect(line.length).toBeLessThanOrEqual(80);
    }
  });

  it("documents every required docs anchor and never uses a real-looking token", () => {
    const anchors = fieldManualIntents.flatMap((intent) =>
      intent.docsHrefs.map((link) => link.href.replace("/documentation#", ""))
    );
    expect(new Set(anchors)).toEqual(
      new Set([
        "local-scan",
        "pre-push-hook",
        "pr-gate",
        "ci-gate-api",
        "local-fix",
        "mcp",
        "self-host",
      ])
    );
    expect(JSON.stringify(fieldManualIntents)).not.toMatch(/sk_live_|ghp_[A-Za-z0-9]{20,}/);
  });
});
