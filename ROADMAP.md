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

## Operational incident — 2026-12-04 01:40 CET
- Latest market overview fetch published at 01:04:30 CET; its underlying snapshot is 00:18:39 CET (one unique stored snapshot). These are distinct timestamps. Next provider fetch permitted by the hourly guard at 02:04:30 CET, absent a later reservation.
- Last confirmed full CI: [58 tests passed](https://github.com/noelpietz-lang/forever-ah-data/actions/runs/47235088032). 66 tests are now implemented; GitHub has not returned runs for the latest changes. Eight grouped isolated local checks against exact Git blob hashes of scan_guard.py (4d5182edfa87d947adeef3927fb8547d305400bc) and watchdog.py (32b53748c92c881811341835709bdae4c0b8679c) passed with synthetic fixtures and a stub market constant. This is not a full-suite or live test.
- Guarded dual cron and wakeup mechanism [2d2f785](https://github.com/noelpietz-lang/forever-ah-data/commit/2d2f78537214ae8c0625f74901866134d3aed0a5) implemented. Wakeup smoke commit [6b95558](https://github.com/noelpietz-lang/forever-ah-data/commit/6b95558ab53e43c045019dde6619dc99a3015230) has no observed push run. No scan reservation file is present. Trigger delivery and full live execution are unverified. Do not retry the pending trigger blindly; no new API request before cooldown expires.
- Read-only `python3 watchdog.py` now distinguishes stale source data, last fetch age, missing/mismatched reports and reservation cooldown without touching the provider. Tests: [0345e35](https://github.com/noelpietz-lang/forever-ah-data/commit/0345e3582ac8dcebc829bbc545b32f68a7b5e7e8).
- GitHub documents delayed/dropped schedule events: https://docs.github.com/en/actions/how-tos/troubleshoot-workflows . The connector offers commit-scoped workflow run lookup but no direct dispatch or repository-wide list; lack of returned runs is not proof of no running job.
- Next: verify current workflow delivery and fresh results when eligible; do not call experimental modules validated until real reports exist. No new provider fetch during this development pass.

## Verified recovery — 2026-12-04 02:34 CET
- [Live run 47239801480](https://github.com/noelpietz-lang/forever-ah-data/actions/runs/47239801480) completed successfully; job logs show a 346-second guarded wait, 66 regression tests, successful recipe cache restore and recipe status ok. Published HEAD before this documentation change: 56bcb4f85faadbe1455275f5ac7e084556046e9b.
- Actual overview fetch 02:05:57 CET, source snapshot 01:18:06 CET, 7,346 items screened, 7,309 priced, 10/10 detail requests, matching report snapshots, no health issues. Two distinct aggregate snapshots recorded. Next allowed fetch 03:05:57 CET; no extra wakeup now.
- Recipe cache source and hit confirmed; 2,494 recipes, 1,267 priced, 336 materials with active output exposure. No measured causal demand claim. No new raw-data persistence authorized.
- Historical analysis: 10 items with hourly/daily history, zero history errors; 34 evaluated demand/supply item-days each, only 8 adaptive walk-forward item-days each, zero forecastable items. Not validated.
- Paper replay: zero modeled sales in all eight scenarios, substantial tied inventory; no actual profit. Holdout comparison ran but is exploratory and no strategy superiority is established. Forward report has no prior eligible snapshot; TSM client validation remains outstanding.
- Next: verify subsequent scheduled run and rotation, investigate forward eligibility and capital concentration before claiming trade readiness. Existing provider cache rights remain unresolved.


## Acceptance extension — 30 recurring tradeable items
User requirement, 2026-12-04: do not enter maintenance solely because technical modules pass. Require at least 30 distinct EU PvP Alliance item IDs with evidence of recurring profitable trading opportunities, in addition to the existing nine acceptance criteria. This is a research coverage target, not a simultaneous purchase quota.

Qualification requires repeated actual market observations of affordable entry, target-price activity with visible competition and replenishment considered, positive modeled net after fees and plausible lost deposits, practical manual workload and capital turnover, documented conditional TSM limits, and later independent chronological evidence. Distinguish model-supported profitability from real user-confirmed profit. No fixed margin, position or yield threshold; no fabricated fills or historical backfill. Missing evidence remains missing, and item IDs are deduplicated. Previously reported Thorium Shells success is qualitative only; earlier unsuccessful purchases remain negative evidence.

Track qualified, provisional and currently actionable markets separately. Report verified count against 30, new/removed qualifications and evidence links. Current count: not established; no verified recurring-market inventory has yet been audited against these criteria. The 74-test offline run [47296237456](https://github.com/noelpietz-lang/forever-ah-data/actions/runs/47296237456) verified the improved discovery and detail ranking code, not live profitability. Keep the existing hourly scan guard, EU Alliance scope, no extra raw data publication, no automatic in-game actions and actual budget constraints. Use only permitted storage and existing evidence; investigate data rights before creating any new persistent item database. Resume active development if qualification count later falls below 30. Continue useful work in scheduled runs without further user approval.

## Verified partial-buy selection — 2026-12-04 09:28 CET
- Offline regression workflow [47297804610](https://github.com/noelpietz-lang/forever-ah-data/actions/runs/47297804610): 77 tests passed and compilation succeeded. [Tests a463409](https://github.com/noelpietz-lang/forever-ah-data/commit/a463409362b734841286c8f13cfcf8ed177f7b4b), [implementation 22255b6](https://github.com/noelpietz-lang/forever-ah-data/commit/22255b6308c9c0df58f9c73393e2f244ac5bd84e). Per target, compare cheapest-first level prefixes and sampled partial quantities, rank with existing confirmed-activity/competition/supply proxy, keep maximum theoretical profit separately. No new report fields or API calls. Workload penalty is a proxy, not measured minutes. Reject fractional book quantities and inconsistent auction counts; unknown tail cannot prove completeness beyond the last visible price. Synthetic fixture: 10 cheap units outrank a 100-unit reset; no real profit claim.
- At verification, published fetch still 07:55:25 CET, source snapshot 07:17:43 CET, 7,223 items, 65 discovery candidates, 10/10 detail responses; matching reports but stale at inspection. Reservation 07:55:23 CET predates successful fetch, so the stipulated failed-reservation wakeup condition is not met. No additional provider fetch or wakeup. Latest confirmed live job remains [47276795544](https://github.com/noelpietz-lang/forever-ah-data/actions/runs/47276795544). Improved ranking not yet confirmed live. No new candidate purchases recommended on stale data.
- 30-item qualification count remains not established: no forward-evaluated hypotheses in latest published report, and all eight modeled portfolio scenarios have zero sales. Do not equate 65 discovery candidates or 10 detail responses with validated markets. Thorium Shells remains qualitative evidence only. Next evidence: new guarded live run, followup overlap and repeated item-level observations using permitted storage. The [provider documentation](https://auctionhouse.tk.gg/data/) confirms integer copper/unit prices, aggregate book rows, 200 trade-row cap, and that non-commodity sales are estimated; it permits hourly polling and versioned caching but gives no explicit general redistribution license. No extra provider data published.

## Recurring-market evidence audit — 2026-12-04 09:38 CET
- Independently read 15 existing depth-report versions from 18 market-publication commits; three older versions unavailable (404). Deduplicated to six actual snapshots and 52 distinct item IDs. Eight IDs observed more than once; five IDs show positive pre-deposit scenarios with historical sample volume sufficient to cover hypothetical purchased units plus then-visible competition in at least two snapshots. These are legacy, potentially overlapping seven-day samples, NOT independent forward observations, fills, or qualified markets. Qualification count remains not established; no new fully qualified item. [Latest historical report](https://github.com/noelpietz-lang/forever-ah-data/blob/cd11b1f6ac768594207998c842e5883c93968d44/depth_report.json).
- [Audit implementation be75811](https://github.com/noelpietz-lang/forever-ah-data/commit/be758116c96f04421f23f644abe8b360e161a1f7) and [tests 69788af](https://github.com/noelpietz-lang/forever-ah-data/commit/69788af27c189c0d60a441afe65b6aabc027211f): existing Git report history reused in memory, aggregate counts only, no additional provider price archive or API calls; [80 tests passed](https://github.com/noelpietz-lang/forever-ah-data/actions/runs/47299073920).
- [Forward queue comparison af92297](https://github.com/noelpietz-lang/forever-ah-data/commit/af9229763e50a60f26737599340cd19ad1597420), [tests ee5e341](https://github.com/noelpietz-lang/forever-ah-data/commit/ee5e3414b18765c9965d708e75c5652d73c6b2d4): subsequent target-price volume must cover hypothetical units plus prior visible competition for the new queue-support indicator. Missing competition remains unknown; not FIFO, new supply or individual fills. [82 tests passed and compilation succeeded](https://github.com/noelpietz-lang/forever-ah-data/actions/runs/47299267953). Both changes await live execution.
- Published market status remained 07:55:25 CET at inspection; no newer failed reservation and no guard bypass. No new buy recommendation based on stale reports.
