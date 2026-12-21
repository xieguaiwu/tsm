// Cross-validation: JS port vs Python original on the repo's fixtures.
// Run: node pwa/tests/run_tests.mjs  (requires python3; no npm deps)
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";
import assert from "node:assert/strict";

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));
const TSM = require(path.join(here, "..", "tsm_core.js"));
const fs = await import("node:fs");

const repoRoot = path.resolve(here, "..", "..");
const FIX = path.join(repoRoot, "tests", "fixtures");
const read = (f) => fs.readFileSync(path.join(FIX, f), "utf-8");

const expected = JSON.parse(
  execFileSync("python3", [path.join(here, "dump_expected.py")], {
    encoding: "utf-8", cwd: repoRoot,
  }));

let n = 0;
function eq(name, a, b) {
  assert.deepStrictEqual(a, b, name);
  n++;
  console.log(`  ok ${name}`);
}

// 1. list page
eq("parseListPage", TSM.parseListPage(read("list_page.html")),
   expected.list_page);

// 2. detail page
const pyDetail = { ...expected.detail_page };
const jsDetail = TSM.parseDetailPage(read("detail_page.html"));
eq("parseDetailPage", jsDetail, pyDetail);

// 3. MODA cable faults
eq("parseFaults", TSM.parseFaults(read("moda_fault.html")),
   expected.moda_faults);

// 4. GZEI spot checks (thresholds + UNAVAIL semantics)
const g1 = TSM.computeGzei({
  air_norm: 1, crossed_norm: 0, naval_notam_norm: 0.5,
  sea_state_invasion_favor: 0, month_factor: 0, zones_present: true,
  air_fallback: false,
});
assert.equal(g1.gzei, 50, "gzei weights 0.40 + 0.20*0.5");
assert.equal(g1.level, "中");   // 50 → 中 boundary (matches Python level_of)
assert.equal(g1.confidence, "medium");
n++;
const g2 = TSM.computeGzei({
  air_norm: 1, crossed_norm: 0, naval_notam_norm: 0.5,
  sea_state_invasion_favor: 0, month_factor: 0, zones_present: false,
  air_fallback: true,
});
assert.equal(g2.parts.naval_notam_norm.status, "UNAVAIL");
assert.equal(g2.confidence, "low");
assert.equal(g2.gzei, 40.0);
n++;
console.log(`\n${n} assertions passed — JS port == Python output`);
