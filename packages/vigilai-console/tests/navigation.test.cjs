const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const ts = require("typescript");
const context = { exports: {}, URL };
vm.runInNewContext(ts.transpileModule(fs.readFileSync("src/lib/navigation.ts", "utf8"), { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText, context);
test("login redirects reject external and backslash URL forms", () => {
  for (const target of ["https://evil.example", "//evil.example", "/\\evil.example", "/\nevil.example", "javascript:alert(1)"]) assert.equal(context.exports.safeReturnPath(target), "/console");
  assert.equal(context.exports.safeReturnPath("/workloads/abc?tab=evidence"), "/workloads/abc?tab=evidence");
});
