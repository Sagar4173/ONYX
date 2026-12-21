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
      "python -m cli.onyx scan --path .",
      "python -m cli.onyx scan --path . --staged",
      "python -m cli.onyx hooks install --path .",
    ]);
    expect(byId["pull-request"].commands[0].code).toBe(
      'python -m cli.onyx gate --repository "$BASE_REPO" --head-repository "$HEAD_REPO" --base-sha "$BASE_SHA" --head-sha "$HEAD_SHA"'
    );
    expect(byId["pull-request"].commands[1].code).toContain("--sarif onyx.sarif");
    expect(byId["ci-pipeline"].commands[0].code).toContain(
      '-d \'{"repository_url":"https://github.com/acme/app","base_sha":"<base-sha>","head_sha":"<head-sha>"}\''
    );
    expect(byId["ci-pipeline"].commands[2].code).toContain("/sarif");
    expect(byId["local-fix"].commands.map((command) => command.code)).toEqual([
      "python -m cli.onyx fix --path . --rule-id B101 --file app.py",
      "python -m cli.onyx fix --path . --rule-id B101 --file app.py --apply",
      "python -m cli.onyx fix --path . --rule-id B101 --file app.py --apply --run-tests",
    ]);
    expect(byId.mcp.commands[0].code).toBe("python -m cli.onyx mcp");
    expect(byId.mcp.commands[1].code).toContain('"mcpServers"');
    expect(byId.mcp.commands[1].code).toContain("<your ONYX API token>");
    expect(byId["self-host"].commands.map((command) => command.code)).toEqual([
      "git clone https://github.com/Sagar4173/ONYX.git",
      "cd ONYX",
      "cp backend/.env.example backend/.env",
      "docker compose up -d --build",
    ]);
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
