#!/usr/bin/env node
// Run the browser verifier embedded in a SharkByte proof-bundle report.html under Node, with no DOM:
// it extracts the page's own verifier core and bundle data, so tests exercise the exact shipped code.
//   node tools/mobile_report_verify.js REPORT.html [--brute] [--frontier] [--trust-test-root SHA256]
//   node tools/mobile_report_verify.js --legacy OLD_REPORT.html DATA_FROM.html
// --legacy runs the 0.5.0-alpha page's own checkReceipt() (kept only to record what it accepted) on the
// receipts embedded in DATA_FROM.html.
"use strict";
const fs = require("fs");
const vm = require("vm");

const args = process.argv.slice(2);
const file = args.find((a, i) => !a.startsWith("--") && args[i - 1] !== "--trust-test-root");
if (!file) { console.error("usage: mobile_report_verify.js REPORT.html [--brute] [--frontier]"); process.exit(2); }
if (args.includes("--legacy")) {
  const [oldPage, dataPage] = args.filter(a => !a.startsWith("--"));
  const old = fs.readFileSync(oldPage, "utf8"), src = fs.readFileSync(dataPage, "utf8");
  const main = /<script>([\s\S]*?)<\/script>/.exec(old)[1];
  const payload = /<script id="bundle-data"[^>]*>([\s\S]*?)<\/script>/.exec(src)[1];
  const lctx = { TextEncoder, performance, setTimeout: () => 0, console };
  vm.createContext(lctx);
  vm.runInContext(main + "\n;this.checkReceipt = checkReceipt;", lctx, { filename: "legacy-report" });
  const results = JSON.parse(payload).receipts.map(r => {
    let checks;
    try { checks = lctx.checkReceipt(Object.assign({}, r)); } catch (e) { checks = [{ s: "FAIL", name: "exception", detail: String(e) }]; }
    return { id: r.id, failed: checks.filter(c => c.s === "FAIL").length, checks };
  });
  const failed = results.reduce((a, r) => a + r.failed, 0);
  console.log(JSON.stringify({ legacy: true, failed, results }, null, 2));
  process.exit(failed ? 1 : 0);
}
const html = fs.readFileSync(file, "utf8");
const grab = id => {
  const m = new RegExp('<script id="' + id + '"[^>]*>([\\s\\S]*?)</script>').exec(html);
  if (!m) { console.error("no <script id=\"" + id + "\"> in " + file); process.exit(2); }
  return m[1];
};
const core = grab("sharkbyte-verifier-core"), data = grab("bundle-data");
const ctx = { TextEncoder, console };
vm.createContext(ctx);
vm.runInContext(core + "\n;this.SharkVerify = SharkVerify;", ctx, { filename: "sharkbyte-verifier-core" });
let out;
try {
  // --trust-test-root SHA256: tests only; adds a synthetic attestation root's key to the pinned roots.
  const tr = args.indexOf("--trust-test-root"), testRoots = {};
  if (tr >= 0) testRoots[args[tr + 1]] = "SharkByte TEST root";
  out = ctx.SharkVerify.verifyData(data, { brute: args.includes("--brute"), frontier: args.includes("--frontier"), testRoots });
} catch (e) {
  console.log(JSON.stringify({ error: String(e && e.message || e), failed: 1 }));
  process.exit(1);
}
const checks = [];
out.results.forEach(r => r.checks.forEach(c => checks.push(Object.assign({ receipt: r.id }, c))));
console.log(JSON.stringify({ verifier_version: out.version, verdicts: out.verdicts, failed: out.failed, checks }, null, 2));
process.exit(out.failed ? 1 : 0);
