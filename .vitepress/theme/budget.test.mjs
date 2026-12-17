import test from "node:test";
import assert from "node:assert/strict";
import { PRESETS, computeBudget, buildCliCommand } from "./budget.mjs";

test("preset budgets match latency_budget.py exact figures", () => {
  const naive = computeBudget(PRESETS["cascade-naive"]);
  assert.equal(naive.normalContent, 3.6);
  assert.equal(naive.normalSound, 3.6);

  const opt = computeBudget(PRESETS["cascade-optimized"]);
  assert.equal(opt.normalContent, 1.08);

  const btn = computeBudget(PRESETS["cascade-button"]);
  assert.equal(btn.normalContent, 1.32);

  const half = computeBudget(PRESETS["half-cascade-button"]);
  assert.equal(half.normalContent, 0.96);

  const s2s = computeBudget(PRESETS["s2s-button"]);
  assert.equal(s2s.normalContent, 0.92);
  assert.equal(s2s.toolSound, 0.87);
  assert.equal(s2s.toolContent, 2.1);
});

test("skipRegen local verbatim closure saves ~0.78s on S2S tool turns", () => {
  const normalTool = computeBudget(PRESETS["s2s-button"], { skipRegen: false });
  const verbatimTool = computeBudget(PRESETS["s2s-button"], { skipRegen: true });
  assert.equal(normalTool.toolContent, 2.1);
  assert.equal(verbatimTool.toolContent, 1.32);
  assert.equal(verbatimTool.toolSound, 0.87);
});

test("buildCliCommand emits reproducible latency_budget.py invocation", () => {
  const cmd = buildCliCommand(PRESETS["cascade-optimized"]);
  assert.match(cmd, /latency_budget\.py --link cascade --endpoint 0\.35/);
  assert.match(cmd, /--tts 0\.25/);
});
