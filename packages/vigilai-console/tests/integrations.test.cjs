const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const ts = require("typescript");
const compiled = ts.transpileModule(fs.readFileSync("src/lib/integrations.ts", "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS },
}).outputText;
const context = { exports: {} };
vm.runInNewContext(compiled, context);
const { generateIntegration } = context.exports;

test("CI formats use implemented scan options and install from source", () => {
  for (const kind of ["github", "gitlab", "precommit"]) {
    const content = generateIntegration(kind, "main", true);
    assert.match(content, /vigilai scan \. --output results\.sarif --fail-on-gate/);
    assert.match(content, /#subdirectory=packages\/vigilai-scanner/);
    assert.doesNotMatch(content, /--name|--sarif|--aibom|--local-only|--verify|vigilai_redteam|v0\.2\.0/);
    assert.doesNotMatch(generateIntegration(kind, "main", false), /--fail-on-gate/);
  }
});
test("branch values cannot insert YAML keys or shell commands", () => {
  const branch = 'release"\n  injected: true\n$(echo unsafe)';
  const output = generateIntegration("github", branch, true);
  const lines = output.split("\n").filter((line) => line.trimStart().startsWith("branches:"));
  assert.equal(lines.length, 2);
  for (const line of lines) assert.equal(JSON.parse(line.slice(line.indexOf("[")))[0], branch);
  assert.equal(output.includes("\n  injected:"), false);
  assert.equal(output.split("\n").filter((line) => line.includes("run:")).some((line) => line.includes("unsafe")), false);
});
test("pre-commit scans the repository once; GitLab does not label SARIF as SAST", () => {
  assert.match(generateIntegration("precommit", "main", true), /pass_filenames: false/);
  assert.match(generateIntegration("precommit", "main", true), /repo: local/);
  assert.doesNotMatch(generateIntegration("gitlab", "main", true), /reports:|sast:/);
});
test("webhook output discloses that no delivery occurs", () => {
  const payload = JSON.parse(generateIntegration("webhooks", "main", true));
  assert.equal(payload.example_only, true);
  assert.match(payload.note, /delivery is not implemented/);
});
