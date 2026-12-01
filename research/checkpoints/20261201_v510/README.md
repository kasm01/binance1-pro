# V5.10 research pause — 2026-12-01

Status: RESEARCH_PAUSED. No profitable or live-authorized strategy has been established.

## Scope

LONG and SHORT share the public-market research engine in this repository. The
legacy LONG/SHORT runtime executors remain separate and disarmed. The latest
research contract is config/research_checkpoint_v1.json, not a live .env.
config/paused_runtime.env.example is a partial, sanitized snapshot of the
legacy runtime configuration; never use it as a complete credentials file.
config/RESEARCH_PAUSED blocks the unified stack launcher. Real runtime .env
files and credentials remain local, with protected pre-pause backups.

## Evidence

- 310 source archive shards, 250 financial-label shards, 40 full-reference model
  artifacts. The exact archive checksums, model packages and report manifest
  preserve lineage. Model scores are ranking proxies, not validated expected
  net return estimates for the latest exit rules.
- Six-day fixed-TP replay: 17 Nov 2026 22:40 – 23 Nov 2026 22:40 Turkey time.
  All nine combinations lost money. BASE 0.997 opened 108 positions (54 wins,
  54 losses), net -82.46 USDT on 2,000 synthetic USDT.
- BASE 0.992 fixed TP: 176 TP triggers, 130 net winners, 46 net losers after
  TP triggers, 72 stop exits, two time exits. Net -157.74 USDT.
- No-time exit replay: balanced/wider/early protection and fixed-TP reference
  all remain negative. Different measurable cohorts require paired comparisons.
- Of 72 BASE 0.992 stop exits, 68 had adequate recovery observation; 56 later
  touched +0.35% gross ROI in the 30-minute observation. This is not a
  counterfactual executable profit: intervening adverse moves and barrier
  ordering must be measured before changing the stop. Full-window dips can
  occur after recovery.
- Latest selected public-market replay outputs and summaries are archived here.
  Bulk raw datasets, private account and operational records stay on the VM;
  the report manifest points to original locations and hashes.

## Resume only after an investigation, not another blind parameter search

1. Audit data coverage, clock alignment, feature contract and decision-to-fill
   latency. Verify actual order-book spread, available depth, fee tier and
   slippage with read-only/paper evidence. Historical prints are not fills.
2. Distinguish continuation and reversal by directional regime; test whether
   pre-move information predicts a *net executable* outcome rather than a
   future signal. Compare against a constant baseline and simple causal rules.
3. Reconstruct first-hit sequence after a stop: minimum ROI before first target
   and time to recovery, plus non-recovering tail risk. Compare a confirmed
   re-entry against holding through the dip; do not assume wider stops help.
4. Use new chronologically untouched dates, frozen rules and full portfolio
   accounting. Prior six-day results have already informed development.
5. Keep EV, liquidity guard, correlation limits, durable risk ownership,
   exact exchange reconciliation and protective stop lifecycle fail-closed.
   Require positive cost-stressed out-of-sample evidence and explicit approval
   before any live execution. Do not remove the pause marker merely to resume
   research.

## Verification at pause

43 new research test modules: 159 tests passed. No authenticated exchange order
or live startup was executed by the checkpoint procedure. These unit tests
demonstrate behavior, not profitability or production readiness.

Public market research model binaries are versioned for reproducibility;
only load trusted local artifacts. Secret-bearing .env files are excluded
from Git. Never copy private account logs or credentials to this directory.
