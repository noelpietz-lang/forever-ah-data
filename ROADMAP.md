# Development and verification — 2026-12-04

Scope: WoW Forever EU PvP Alliance (eu-2-110), manual trading only. Budget proxy 100g is not confirmed account cash. No automatic in-game purchases or sales.

## Verified baseline
- Live workflow [47232423577](https://github.com/noelpietz-lang/forever-ah-data/actions/runs/47232423577): 29 tests passed, recipe analysis and cache restore succeeded. 2,494 recipes, 1,260 priceable, 589 materials, 329 materials with observed active output exposure. These are counts, not proof of actual demand.
- Offline CI [47234520330](https://github.com/noelpietz-lang/forever-ah-data/actions/runs/47234520330): 57 tests passed, including an end-to-end synthetic pipeline. Source changes are not evidence of live execution.
- Live scans are now scheduled hourly, separate from push-triggered offline tests. This avoids unnecessary provider polling.

## Acceptance checklist
| Area | Implementation | Remaining evidence |
| --- | --- | --- |
| Regression tests | 57 passed in CI | Keep passing after changes |
| Market coverage | All overview items screened, bounded rotating details | Distinct real snapshots and measured rotation coverage |
| Recipes | Productive analysis and cache hit verified | Verify actual cache data source and continued coverage |
| Historical data | Read and deduplicate provider hourly and daily history in memory, aggregate operational history | Real history_status report; no public per-item archive without rights |
| Demand/supply | Past-only daily forecasts and walk-forward comparison | Real coverage and accuracy, independent validation; not target-price demand |
| Virtual trades | Cash-constrained conditional replay and forward observation | Real replay/forward reports; no proven individual fills or real profits |
| Strategy | Training/holdout comparison with independent budgets | Live prospective validation; ex-post item selection is biased |
| TSM | Manual price calculator, documented fields and unit tests | Installed client/version and manual entry checks, no claimed import |
| Diagnostics | Cross-report snapshot checks, atomic writes, stale-data warning, duplicate detection | Verify next scheduled live run and failure handling |

## Files to check after scheduled market run
market_status.json, opportunities.json, depth_report.json, recipe_status.json, health_report.json, research_status.json, research_history.json, history_status.json, paper_status.json, strategy_status.json, forward_status.json.

All new research reports expose aggregate diagnostics only. Historical series are transient; provider retains daily data. Public redistribution rights for a separate item database are not explicitly documented. Existing recipe cache is a public-API cache, not a confidential store. No credentials or private player records belong in this repo.

## TSM manual parameters
Official TSM 4.15 introduced Forever support. Use `paper_engine.manual_tsm` with verified unit cost, target price, available budget, quantity, fee assumption and deposit allowance. It returns manual Shopping max, Auctioning min/normal/max and a scenario quantity, not import strings or instructions to execute trades automatically. Check actual stack/commodity mechanics, fees, deposits and inventory in-game before any purchase. The purchase cap is a maximum unit price, not proof that all quantities are offered at it. If the player does not use TSM, these same parameters can be applied manually in the default AH.

References:
- https://auctionhouse.tk.gg/data/ — documented units, history, sale inference and fair use (once hourly per market; sequential item requests; cache recipes).
- https://tradeskillmaster.com/news/tsm-4-15-brings-wow-forever-support-plus-new-desktop-app-1180
- https://support.tradeskillmaster.com/tsm-addon-documentation/tsm-addon-shopping-operations
- https://support.tradeskillmaster.com/tsm-addon-documentation/1072146-tsm-addon-auctioning-operations

## Next real evidence
Inspect next scheduled workflow, not another rapid market fetch. Verify matching source timestamps, actual cache source, historical coverage, and genuine new snapshots before calling any model validated. No artificial historical backfill, guaranteed gains or forced strategy improvements.
