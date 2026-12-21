#!/usr/bin/env node
"use strict";

const { spawnSync } = require("node:child_process");
const { existsSync } = require("node:fs");
const path = require("node:path");

const platform = process.platform;
const arch = process.arch;
const packageName = `onyx-cli-${platform}-${arch}`;
const supported = "Windows x64, Linux x64, macOS arm64, macOS x64";

let packageRoot;
try {
  packageRoot = path.dirname(require.resolve(`${packageName}/package.json`));
} catch {
  console.error(
    `ONYX does not have a build for ${platform}-${arch}, or ${packageName} was not installed.`
  );
  console.error(`Supported targets: ${supported}.`);
  console.error("Try reinstalling without --omit=optional: npm install -g onyx-cli");
  process.exit(2);
}

const binary = path.join(
  packageRoot,
  "bin",
  platform === "win32" ? "onyx.exe" : "onyx"
);
if (!existsSync(binary)) {
  console.error(`The ONYX binary is missing from ${packageName}: ${binary}`);
  console.error("Reinstall with: npm install -g onyx-cli");
  process.exit(2);
}

const result = spawnSync(binary, process.argv.slice(2), {
  stdio: "inherit",
  windowsHide: false,
});
if (result.error) {
  console.error(`ONYX failed to start: ${result.error.message}`);
  process.exit(2);
}
if (result.signal) {
  process.kill(process.pid, result.signal);
}
process.exit(result.status === null ? 2 : result.status);
