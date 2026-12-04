import unittest
from copy import deepcopy
from scan import scan, KEY
from depth import analyze, DAY, BUDGET, select_candidates

T=1796339919000
HOUSE={"key":KEY,"region":"eu","grp":1,"faction":"alliance"}
FIELDS=["ask","ask2","vol24","listed","value24","depth5","added24"]
def market():
    return {"house":dict(HOUSE),"t":T,"f":FIELDS,"items":[
        {"id":1,"name":"Synthetic material","o":[100,160,50,100,8000,10,60],"s":[150,160,170]},
        {"id":2,"name":"Synthetic false gap","o":[100,1000000,50,100,5000,10,60],"s":[100,100,100]},
        {"id":3,"name":"Unpriced","o":[None,None,0,0,0,0,0],"s":[]}
    ]}
def book():
    return {"house":dict(HOUSE),"item":{"id":1},"bookT":T,"book":[[100,10,2],[140,20,4],[200,100,5]],"bookMore":0,"trades":[[T-1000,150,12,5],[T-2*DAY,170,7,3],[T-8*DAY,200,99,99],[T+1000,200,99,99]]}
def candidate():
    return {"id":1,"name":"Synthetic material","ask":100,"supported_target_proxy":150,"source":"synthetic"}
class OverviewTests(unittest.TestCase):
    def test_market_and_unpriced(self):
        n,rows=scan(market())
        self.assertEqual(n,2)
        self.assertEqual(len(rows),2)
    def test_false_gap_not_supported(self):
        _,rows=scan(market())
        self.assertGreater(rows[0]["ranking_proxy"],0)
        self.assertEqual(rows[1]["ranking_proxy"],0)
        self.assertGreater(rows[1]["unit_margin_proxy"],0)
    def test_wrong_market(self):
        m=market();m["house"]["grp"]=2
        with self.assertRaises(ValueError):scan(m)
    def test_missing_fields(self):
        m=market();m["f"]=[]
        with self.assertRaises(ValueError):scan(m)
    def test_missing_timestamp(self):
        m=market();m["t"]=None
        with self.assertRaises(ValueError):scan(m)
class BargainPriorityTests(unittest.TestCase):
    def fixture(self):
        return {"ask":10000,"supported_target_proxy":20000,"depth5":30,
                "sure24":100,"added24":50,"listed":100,"estimated_only":False}
    def test_depth_and_confirmed_volume_bound_priority(self):
        from scan import bargain_priority
        c=self.fixture()
        self.assertGreater(bargain_priority(c),0)
        self.assertLess(bargain_priority(dict(c,depth5=1)),bargain_priority(c))
        self.assertLess(bargain_priority(dict(c,sure24=1)),bargain_priority(c))
    def test_missing_and_estimated_activity_not_promoted(self):
        from scan import bargain_priority
        c=self.fixture()
        for change in ({"sure24":0},{"sure24":None},{"added24":None},
                       {"estimated_only":True},{"supported_target_proxy":11000}):
            self.assertEqual(bargain_priority(dict(c,**change)),0)
    def test_supply_pressure_reduces_priority(self):
        from scan import bargain_priority
        c=self.fixture()
        self.assertLess(bargain_priority(dict(c,added24=1000)),bargain_priority(c))

class DepthTests(unittest.TestCase):
    def test_fee_and_quantities(self):
        r=analyze(candidate(),book(),T)
        s=next(x for x in r["scenarios"] if x["target_copper"]==150)
        self.assertEqual(s["hypothetical_units"],30)
        self.assertEqual(s["cost_copper"],3800)
        self.assertEqual(s["net_before_lost_deposits"],475)
        self.assertEqual(s["break_even_unit_copper"],134)
        self.assertEqual(s["remaining_units_at_or_below_target_visible"],0)
        self.assertEqual(s["observed_trade_units_at_or_above_target_24h"],12)
        self.assertEqual(s["observed_trade_units_at_or_above_target_7d"],19)
    def test_wrong_snapshot(self):
        with self.assertRaises(ValueError):analyze(candidate(),book(),T+1)
    def test_wrong_item(self):
        d=book();d["item"]["id"]=2
        with self.assertRaises(ValueError):analyze(candidate(),d,T)
    def test_wrong_best_ask(self):
        d=book();d["book"][0][0]=99
        with self.assertRaises(ValueError):analyze(candidate(),d,T)
    def test_unsorted_book(self):
        d=book();d["book"].reverse()
        with self.assertRaises(ValueError):analyze(candidate(),d,T)
    def test_empty_book(self):
        d=book();d["book"]=[]
        with self.assertRaises(ValueError):analyze(candidate(),d,T)
    def test_budget(self):
        d=book();d["book"][0][1]=100000
        r=analyze(candidate(),d,T)
        for s in r["scenarios"]:
            self.assertLessEqual(s["cost_copper"],BUDGET)
    def test_truncated_book(self):
        d=book();d["bookMore"]=1
        c=candidate();c["supported_target_proxy"]=250
        r=analyze(c,d,T)
        self.assertFalse(r["speculative_scenario"]["book_complete_to_target"])
    def test_unconfirmed_or_incomplete_book_cannot_rank_as_trade(self):
        c=dict(candidate(),added24=10)
        d=book()
        d["method"]={"v":2,"since":T-7*DAY}
        for row in d["trades"]: row[3]=0
        self.assertTrue(all(s["ranking_proxy"]==0 for s in analyze(c,d,T)["scenarios"]))
        d=book();d["method"]={"v":2,"since":T-7*DAY};d["bookMore"]=1
        c["supported_target_proxy"]=250
        self.assertEqual(analyze(c,d,T)["speculative_scenario"]["ranking_proxy"],0)
    def test_confirmed_daily_activity_and_supply_discount(self):
        d=book();d["method"]={"v":2,"since":T-7*DAY}
        def score(added):
            return max(s["ranking_proxy"] for s in analyze(dict(candidate(),added24=added),d,T)["scenarios"])
        self.assertGreater(score(10),0)
        self.assertLess(score(1000),score(10))
        self.assertEqual(score(None),0)

    def test_partial_buy_beats_full_reset_without_losing_speculative_alternative(self):
        c=dict(candidate(),supported_target_proxy=1000,added24=0)
        d=book()
        d["book"]=[[100,10,1],[940,90,9],[2000,1,1]]
        d["method"]={"v":2,"since":T-7*DAY}
        d["trades"]=[[T-1000,1000,500,500]]
        r=analyze(c,d,T)
        s=next(x for x in r["scenarios"] if x["target_copper"]==1000)
        self.assertEqual(s["hypothetical_units"],10)
        self.assertEqual(s["cost_copper"],1000)
        self.assertEqual(s["remaining_units_at_or_below_target_visible"],90)
        self.assertEqual(s["net_before_lost_deposits"],8500)
        self.assertEqual(r["speculative_scenario"]["hypothetical_units"],100)
    def test_fractional_book_quantity_is_invalid(self):
        d=book();d["book"][0][1]=1.5
        with self.assertRaises(ValueError): analyze(candidate(),d,T)
    def test_unknown_book_tail_fails_closed(self):
        d=book();d.pop("bookMore")
        r=analyze(dict(candidate(),supported_target_proxy=250),d,T)
        self.assertFalse(r["speculative_scenario"]["book_complete_to_target"])
class RotationTests(unittest.TestCase):
    def test_priority_and_limit(self):
        pool=[{"id":i} for i in range(68)]
        selected=select_candidates(pool,T)
        self.assertEqual(len(selected),10)
        self.assertEqual(selected[:4],pool[:4])
        self.assertEqual(len({x["id"] for x in selected}),10)
    def test_rotation_covers_stable_pool(self):
        pool=[{"id":i} for i in range(68)]
        seen=set()
        for hour in range(11):
            seen.update(x["id"] for x in select_candidates(pool,T+hour*3600000))
        self.assertEqual(seen,set(range(68)))
    def test_same_snapshot_deterministic(self):
        pool=[{"id":i} for i in range(68)]
        self.assertEqual(select_candidates(pool,T),select_candidates(pool,T))
    def test_small_pool_deduplicated(self):
        self.assertEqual(select_candidates([{"id":1},{"id":1},{"id":2}],T),[{"id":1},{"id":2}])
    def test_followup_preserves_discovery_and_limit(self):
        pool=[{"id":i} for i in range(68)]
        selected=select_candidates(pool,T,followup_ids=[60,61,62,63,64])
        ids=[x["id"] for x in selected]
        self.assertEqual(ids[:4],list(range(4)))
        self.assertEqual(ids[4:7],[60,61,62])
        self.assertEqual(len(set(ids)),10)
        self.assertTrue(any(i not in [0,1,2,3,60,61,62,63,64] for i in ids[7:]))
    def test_followup_missing_duplicate_and_small_limit(self):
        pool=[{"id":i} for i in range(20)]
        self.assertEqual(select_candidates(pool,T,followup_ids=[0,999,0]),select_candidates(pool,T))
        self.assertEqual(len(select_candidates(pool,T,limit=5,followup_ids=[19])),5)
        self.assertEqual(select_candidates(pool,T,limit=0,followup_ids=[19]),[])
class ResearchTests(unittest.TestCase):
    def fixtures(self):
        return ({"market":KEY,"snapshot_ms":T,"status":"ok"},
                {"market":KEY,"snapshot_ms":T,"items_seen":100,"signals_found":20},
                {"market":KEY,"snapshot_ms":T,"attempted":10,"succeeded":10,"errors":[]})
    def test_health(self):
        from research import health
        self.assertEqual(health(*self.fixtures(),T+1000)["status"],"ok")
    def test_stale(self):
        from research import health
        self.assertEqual(health(*self.fixtures(),T+91*60000)["status"],"warning")
    def test_mismatch(self):
        from research import health
        a,b,c=self.fixtures(); c["snapshot_ms"]+=1
        self.assertEqual(health(a,b,c,T+1000)["status"],"warning")
    def test_history_dedup(self):
        from research import health,append_history
        a,b,c=self.fixtures(); h=health(a,b,c,T+1000)
        history=append_history([],h,b,c)
        self.assertEqual(len(history),1)
        self.assertEqual(append_history(history,h,b,c),history)
    def test_no_fake_stack_sizes(self):
        from research import scenarios
        rows=scenarios({"results":[analyze(candidate(),book(),T)]})
        self.assertTrue(rows)
        self.assertTrue(all(x["stack_size"] is None and x["state"]=="research_only" for x in rows))
class CoverageAuditTests(unittest.TestCase):
    def report(self,stamp,market_key=KEY,queue=3,sure=8):
        s={"book_complete_to_target":True,"hypothetical_units":5,"cost_copper":100,"net_before_lost_deposits":20,"remaining_units_at_or_below_target_visible":queue,"confirmed_subset_7d":sure}
        return {"market":market_key,"snapshot_ms":stamp,"results":[{"id":7,"book_snapshot_ms":stamp,"scenarios":[s]}]}
    def test_duplicates_and_other_markets_do_not_count(self):
        from research import coverage_audit
        a=self.report(T-1000);b=self.report(T)
        r=coverage_audit([a,a,b,self.report(T-500,"other"),self.report(T+1)],T)
        self.assertEqual(r["distinct_snapshots"],2)
        self.assertEqual(r["distinct_items_reviewed"],1)
        self.assertEqual(r["repeated_sample_queue_supported_hypotheses"],1)
        self.assertIsNone(r["qualified_items"])
    def test_missing_activity_and_competition_not_supported(self):
        from research import coverage_audit
        a=self.report(T-1000,queue=5,sure=8);b=self.report(T)
        r=coverage_audit([a,b],T)
        self.assertEqual(r["repeated_positive_predeposit_hypotheses"],1)
        self.assertEqual(r["repeated_sample_queue_supported_hypotheses"],0)
        b["results"][0]["scenarios"][0]["confirmed_subset_7d"]=None
        self.assertEqual(coverage_audit([a,b],T)["repeated_positive_predeposit_hypotheses"],0)
    def test_wrong_item_snapshot_and_no_complete_book(self):
        from research import coverage_audit
        a=self.report(T-1000);b=self.report(T)
        a["results"][0]["book_snapshot_ms"]=T
        b["results"][0]["scenarios"][0]["book_complete_to_target"]=False
        r=coverage_audit([a,b],T)
        self.assertEqual(r["items_reviewed_multiple_snapshots"],0)
        self.assertEqual(r["repeated_positive_predeposit_hypotheses"],0)

class RecipeTests(unittest.TestCase):
    def data(self):
        return {"recipes":[{"id":10,"item":2,"qty":2,"r":[[1,2],[1,1]],"prof":"Synthetic"}],"vendor":{"1":80}}
    def test_vendor_and_duplicate_reagents(self):
        from recipe_engine import evaluate
        counts,rows,deps=evaluate(market(),self.data())
        self.assertEqual(rows[0]["cost_at_minimum_quotes"],240)
        self.assertEqual(rows[0]["theoretical_margin_before_deposits"],-50)
        self.assertEqual(deps[1],1)
        self.assertEqual(counts["recipes_priced"],1)
    def test_missing_prices(self):
        from recipe_engine import evaluate
        data=self.data();data["recipes"][0]["r"]=[[999,1]]
        counts,rows,_=evaluate(market(),data)
        self.assertEqual(counts["missing_prices"],1)
        self.assertEqual(rows,[])
    def test_non_item(self):
        from recipe_engine import evaluate
        data=self.data();data["recipes"][0]["item"]=None
        counts,rows,deps=evaluate(market(),data)
        self.assertEqual(counts["non_item_recipes"],1)
        self.assertEqual(deps[1],1)
    def test_cache_reuses_fetch(self):
        from recipe_engine import load_recipes
        from unittest.mock import patch
        import tempfile,os
        with tempfile.TemporaryDirectory() as d:
            with patch.dict(os.environ,{"AH_RECIPE_CACHE":d+"/recipes.json"}), patch("recipe_engine.get",return_value=self.data()) as fetch:
                self.assertEqual(load_recipes(),self.data())
                self.assertEqual(load_recipes(),self.data())
                self.assertEqual(fetch.call_count,1)
class MaterialSignalTests(unittest.TestCase):
    def fixture(self):
        m=market()
        data={"vendor":{},"recipes":[{"id":11,"item":2,"qty":2,"r":[[1,3]]},{"id":12,"item":2,"qty":1,"r":[[1,2]]}]}
        rows=[{"recipe_id":11,"theoretical_margin_before_deposits":10},{"recipe_id":12,"theoretical_margin_before_deposits":10}]
        return m,data,rows
    def test_alternatives_not_added(self):
        from recipe_engine import material_signals
        m,d,r=self.fixture()
        x=material_signals(m,d,r)[1]
        self.assertEqual(x["output_turnover_exposure"],100)
        self.assertEqual(x["active_products"],1)
    def test_unprofitable_not_counted(self):
        from recipe_engine import material_signals
        m,d,r=self.fixture()
        for row in r: row["theoretical_margin_before_deposits"]=0
        self.assertEqual(material_signals(m,d,r),{})
    def test_missing_additions_unknown(self):
        from recipe_engine import material_signals
        m,d,r=self.fixture()
        m["items"][0]["o"][m["f"].index("added24")]=None
        self.assertIsNone(material_signals(m,d,r)[1]["turnover_to_additions"])
class HistoryTests(unittest.TestCase):
    def test_hourly_unknown_future_duplicates(self):
        from history_engine import hourly_rows,HOUR
        d={"series":{"t":[T-HOUR,T-HOUR,T,T+HOUR],"ask":[100,100,200,999],"sold":[None,None,0,500],"added":[0,0,3,500]}}
        rows=hourly_rows(d,T)
        self.assertEqual(len(rows),2)
        self.assertIsNone(rows[0]["sold"])
        self.assertEqual(rows[1]["sold"],0)
    def test_conflicting_timestamp(self):
        from history_engine import hourly_rows
        d={"series":{"t":[T,T],"ask":[100,200],"sold":[0,0],"added":[0,0]}}
        with self.assertRaises(ValueError):hourly_rows(d,T)
    def test_daily_missing_not_zero(self):
        from history_engine import daily_blocks,HOUR,DAY
        t=T//DAY*DAY
        rows=[{"t":t+i*HOUR,"sold":2,"added":3} for i in range(24)]
        self.assertEqual(daily_blocks(rows,t-HOUR)[0]["sold"],48)
        rows[5]["sold"]=None
        self.assertEqual(daily_blocks(rows,t-HOUR),[])
    def test_method_boundary(self):
        from history_engine import daily_blocks,HOUR,DAY
        t=T//DAY*DAY
        rows=[{"t":t+i*HOUR,"sold":2,"added":3} for i in range(24)]
        self.assertEqual(daily_blocks(rows,t),[])
    def test_forecast_forward_only(self):
        from history_engine import forecast_test
        rows=[{"day":i,"sold":x} for i,x in enumerate([10,20,30,40,50])]
        r=forecast_test(rows,"sold")
        self.assertEqual(r["evaluated_days"],2)
        self.assertEqual(r["baseline_absolute_error"],20)
        self.assertEqual(r["mean3_absolute_error"],40)
    def test_forecast_gap_not_filled(self):
        from history_engine import forecast_test
        rows=[{"day":i,"sold":10} for i in [0,1,3,4,5]]
        self.assertEqual(forecast_test(rows,"sold")["evaluated_days"],0)
    def test_quote_replay_no_lookahead_no_realized_profit(self):
        from history_engine import quote_replay,HOUR
        rows=[{"t":T+i*HOUR,"ask":100} for i in range(12)]
        rows.append({"t":T+12*HOUR,"ask":50})
        before=quote_replay(rows)
        self.assertEqual(before["hypothetical_quote_entries"],1)
        self.assertEqual(before["later_quote_crossings_not_sales"],0)
        after=quote_replay(rows+[{"t":T+13*HOUR,"ask":100}])
        self.assertEqual(after["later_quote_crossings_not_sales"],1)
        self.assertIsNone(after["realized_profit"])
    def test_quote_replay_budget(self):
        from history_engine import quote_replay,HOUR
        rows=[{"t":T+i*HOUR,"ask":100} for i in range(12)]+[{"t":T+12*HOUR,"ask":50}]
        self.assertEqual(quote_replay(rows,budget=49)["hypothetical_quote_entries"],0)
class PaperTests(unittest.TestCase):
    def fixture(self):
        from history_engine import HOUR
        rows=[{"t":T+i*HOUR,"ask":100} for i in range(12)]
        rows.append({"t":T+12*HOUR,"ask":50})
        return rows,HOUR
    def test_paper_no_same_hour_fill(self):
        from paper_engine import replay_portfolio
        rows,H=self.fixture()
        r=replay_portfolio({1:{"rows":rows,"trades":[[T+12*H,100,100,100]]}},budget=100,deposit=10)
        self.assertEqual(r["ending_cash"],40)
        self.assertEqual(r["modeled_sales"],0)
        self.assertEqual(r["held_deposits"],10)
    def test_paper_confirmed_market_trade_only_model(self):
        from paper_engine import replay_portfolio
        rows,H=self.fixture()
        trades=[[T+13*H,100,20,10]]
        r=replay_portfolio({1:{"rows":rows,"trades":trades}},budget=100,deposit=10,queue_units=10)
        self.assertEqual(r["ending_cash"],145)
        self.assertEqual(r["modeled_sales"],1)
        self.assertIsNone(r["actual_profit"])
    def test_paper_unconfirmed_not_sale(self):
        from paper_engine import replay_portfolio
        rows,H=self.fixture()
        r=replay_portfolio({1:{"rows":rows,"trades":[[T+13*H,100,20,0]]}},budget=100)
        self.assertEqual(r["modeled_sales"],0)
    def test_paper_shared_budget(self):
        from paper_engine import replay_portfolio
        rows,H=self.fixture()
        r=replay_portfolio({1:{"rows":rows,"trades":[]},2:{"rows":rows,"trades":[]}},budget=60)
        self.assertEqual(r["modeled_entries"],1)
        self.assertEqual(r["ending_cash"],10)
    def test_paper_expired_inventory_not_cash(self):
        from paper_engine import replay_portfolio
        rows,H=self.fixture()
        rows.append({"t":T+40*H,"ask":500})
        r=replay_portfolio({1:{"rows":rows,"trades":[]}},budget=100,deposit=10)
        self.assertEqual(r["expired_positions"],1)
        self.assertEqual(r["modeled_lost_deposits"],10)
        self.assertEqual(r["unsold_inventory_cost"],50)
        self.assertEqual(r["ending_cash"],40)
    def test_tsm_fee_math(self):
        from paper_engine import manual_tsm
        r=manual_tsm(100,200,1000,3,10,5)
        self.assertEqual(r["shopping_max"],"1s75c")
        self.assertEqual(r["auctioning_min"],"1s22c")
        self.assertEqual(r["auctioning_normal"],"2s")
        self.assertIsNone(r["stack_size"])
    def test_tsm_shopping_cap_reserves_budget_for_all_units(self):
        from paper_engine import manual_tsm
        r=manual_tsm(100,300,360,3,10)
        self.assertEqual(r['shopping_max'],'1s10c')
        self.assertEqual(r['max_quantity_for_scenario'],3)
    def test_tsm_budget_rejected(self):
        from paper_engine import manual_tsm
        self.assertEqual(manual_tsm(100,200,300,3,10)["status"],"not_affordable_or_unprofitable")
    def test_daily_partial_and_duplicates(self):
        from history_engine import daily_prices,DAY
        t=T//DAY*DAY
        d={"daily":{"f":["d","close","hours"],"rows":[[t-DAY,100,24],[t-DAY,100,24],[t,200,2]]}}
        self.assertEqual(daily_prices(d,T),[{"t":t-DAY,"close":100,"hours":24}])
class PipelineTests(unittest.TestCase):
    def test_depth_pipeline_reuses_single_response(self):
        import json,tempfile,pathlib
        from unittest.mock import patch
        from history_engine import HOUR,DAY
        import depth
        c=candidate()
        d=book()
        d["series"]={"t":[T-HOUR,T],"ask":[100,100],"sold":[0,1],"added":[0,2],"sure":[0,1]}
        d["method"]={"v":2,"since":T-10*DAY}
        d["daily"]={"f":["d","close","hours"],"rows":[[T//DAY*DAY-DAY,100,24]]}
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            (root/"opportunities.json").write_text(json.dumps({"market":KEY,"snapshot_ms":T,"candidates":[c]}))
            outputs={}
            with patch("scan.ROOT",root),patch("depth.get",return_value=d) as fetch,patch("depth.time.sleep"),patch("depth.save",side_effect=lambda n,v:outputs.update({n:v})):
                depth.main()
            self.assertEqual(fetch.call_count,1)
            self.assertEqual(outputs["depth_report.json"]["succeeded"],1)
            self.assertEqual(outputs["history_status.json"]["items_with_hourly_history"],1)
            self.assertEqual(outputs["history_status.json"]["items_with_daily_price_history"],1)
            self.assertEqual(len(outputs["paper_status.json"]["scenarios"]),8)
            self.assertNotIn("series",json.dumps(outputs["history_status.json"]))
class StrategyTests(unittest.TestCase):
    def series(self):
        from history_engine import HOUR
        return [{"t":T-i*HOUR,"ask":100} for i in range(168,-1,-1)]
    def test_strategy_coverage(self):
        from strategy_engine import compare
        self.assertEqual(compare({1:{"rows":self.series(),"trades":[]}},T)["eligible_items"],1)
        self.assertEqual(compare({1:{"rows":self.series(),"trades":[],"trades_truncated":True}},T)["eligible_items"],0)
    def test_strategy_holdout_does_not_change_training_choice(self):
        from strategy_engine import compare
        from history_engine import DAY,HOUR
        rows=self.series()
        base=compare({1:{"rows":rows,"trades":[]}},T)
        changed=[dict(r,ask=50) if r["t"]>T-2*DAY else r for r in rows]
        later=compare({1:{"rows":changed,"trades":[[T-HOUR,100,100,100]]}},T)
        self.assertEqual([x["selected_discount_bps"] for x in base["comparisons"]],[x["selected_discount_bps"] for x in later["comparisons"]])
        self.assertEqual([x["train"] for x in base["comparisons"]],[x["train"] for x in later["comparisons"]])
    def test_warmup_no_entries(self):
        from paper_engine import replay_portfolio
        from history_engine import HOUR
        rows=[{"t":T+i*HOUR,"ask":100} for i in range(12)]+[{"t":T+12*HOUR,"ask":50}]
        r=replay_portfolio({1:{"rows":rows,"trades":[]}},start_at=T+13*HOUR)
        self.assertEqual(r["modeled_entries"],0)
class ForwardTests(unittest.TestCase):
    def fixture(self):
        import datetime
        from history_engine import HOUR
        p={"market":KEY,"snapshot_ms":T-3*HOUR,"generated_at":datetime.datetime.fromtimestamp((T-2.5*HOUR)/1000,datetime.timezone.utc).isoformat(),"results":[{"id":1,"scenarios":[{"ranking_proxy":10,"book_complete_to_target":True,"cost_copper":100,"hypothetical_units":2,"target_copper":80}]}]}
        c={"market":KEY,"snapshot_ms":T}
        d={"series":{"t":[T-3*HOUR,T-2*HOUR,T-HOUR,T],"ask":[100]*4,"sold":[0,3,2,1],"added":[0]*4},"method":{"v":2,"since":T-10*HOUR},"trades":[[T-2*HOUR,80,3,3],[T-HOUR,80,2,2]]}
        return p,c,{1:d}
    def test_forward_excludes_overlapping_interval(self):
        from forward_engine import assess
        p,c,d=self.fixture()
        r=assess(p,c,d)
        self.assertEqual(r["evaluated_hypotheses"],1)
        self.assertEqual(r["confirmed_target_volume_supported"],1)
        self.assertEqual(r["hypothetical_unconfirmed_capital"],100)
        d[1]["trades"].pop()
        self.assertEqual(assess(p,c,d)["confirmed_target_volume_supported"],0)
    def test_forward_same_snapshot(self):
        from forward_engine import assess
        p,c,d=self.fixture();p["snapshot_ms"]=c["snapshot_ms"]
        self.assertEqual(assess(p,c,d)["status"],"same_or_out_of_order_snapshot")
    def test_forward_budget(self):
        from forward_engine import assess
        p,c,d=self.fixture()
        self.assertEqual(assess(p,c,d,budget=99)["evaluated_hypotheses"],0)
    def test_forward_capped_sample_not_zero_sales(self):
        from forward_engine import assess
        p,c,d=self.fixture();d[1]["trades"]=[[T,100+i,1,1] for i in range(200)]
        r=assess(p,c,d)
        self.assertEqual(r["incomplete_sample_hypotheses"],1)
        self.assertEqual(r["evaluated_hypotheses"],0)
    def test_forward_queue_requires_competing_volume_and_purchase(self):
        from forward_engine import assess
        p,c,d=self.fixture()
        s=p["results"][0]["scenarios"][0]
        s["remaining_units_at_or_below_target_visible"]=1
        r=assess(p,c,d)
        self.assertEqual(r["confirmed_target_volume_supported"],1)
        self.assertEqual(r["queue_evaluable_hypotheses"],1)
        self.assertEqual(r["confirmed_queue_volume_supported"],0)
        s["remaining_units_at_or_below_target_visible"]=0
        self.assertEqual(assess(p,c,d)["confirmed_queue_volume_supported"],1)
    def test_forward_missing_queue_not_treated_as_zero(self):
        from forward_engine import assess
        p,c,d=self.fixture()
        r=assess(p,c,d)
        self.assertEqual(r["queue_unknown_hypotheses"],1)
        self.assertEqual(r["queue_evaluable_hypotheses"],0)
        self.assertEqual(r["confirmed_queue_volume_supported"],0)
class ForecastAndCacheTests(unittest.TestCase):
    def test_forecast_does_not_read_current_day(self):
        from history_engine import next_day_forecast,DAY
        rows=[{"day":i,"sold":10+i} for i in range(10)]
        before=next_day_forecast(rows,"sold",10*DAY)
        after=next_day_forecast(rows+[{"day":10,"sold":999999}],"sold",10*DAY)
        self.assertEqual(before,after)
        self.assertEqual(before["status"],"exploratory_forecast")
        self.assertEqual(before["model"],"last_day")
        self.assertEqual(before["estimated_units"],19)
        self.assertGreater(before["walkforward_days"],0)
    def test_forecast_gap_not_fabricated(self):
        from history_engine import next_day_forecast,DAY
        rows=[{"day":i,"sold":20} for i in range(9)]
        self.assertEqual(next_day_forecast(rows,"sold",10*DAY)["status"],"insufficient_recent_flow")
    def test_recipe_cache_metadata(self):
        from recipe_engine import load_recipes_with_metadata
        from unittest.mock import patch
        import tempfile,os
        data={"recipes":[{"id":10}],"vendor":{}}
        with tempfile.TemporaryDirectory() as d:
            with patch.dict(os.environ,{"AH_RECIPE_CACHE":d+"/recipes.json"}),patch("recipe_engine.get",return_value=data) as fetch:
                _,a=load_recipes_with_metadata()
                _,b=load_recipes_with_metadata()
                self.assertEqual(a["recipe_data_source"],"api")
                self.assertEqual(b["recipe_data_source"],"cache")
                self.assertEqual(a["recipe_fetched_at_unix_s"],b["recipe_fetched_at_unix_s"])
                self.assertEqual(fetch.call_count,1)
class FullPipelineTests(unittest.TestCase):
    def test_complete_pipeline_and_duplicate_detection(self):
        import json,tempfile,pathlib,os
        from unittest.mock import patch
        from history_engine import HOUR,DAY
        import scan as scanner,depth,research
        recipes={"recipes":[{"id":10,"item":2,"qty":2,"r":[[1,1]]}],"vendor":{}}
        def detail(path):
            iid=int(path.split("/item/")[1].split("?")[0])
            d=book();d["item"]["id"]=iid
            d["series"]={"t":[T-HOUR,T],"ask":[100,100],"sold":[0,1],"added":[0,2],"sure":[0,1]}
            d["method"]={"v":2,"since":T-10*DAY}
            d["daily"]={"f":["d","close","hours"],"rows":[[T//DAY*DAY-DAY,100,24]]}
            return d
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            with patch("scan.ROOT",root),patch("research.ROOT",root),patch.dict(os.environ,{"AH_INPUT":""}),patch("scan.get",return_value=market()) as overview_fetch,patch("recipe_engine.load_recipes_with_metadata",return_value=(recipes,{"recipe_data_source":"cache","recipe_fetched_at_unix_s":1})),patch("depth.get",side_effect=detail) as detail_fetch,patch("depth.time.sleep"):
                scanner.main()
                depth.main()
                research.main(now_ms=T+1000)
                def read(n):return json.loads((root/n).read_text())
                self.assertEqual(overview_fetch.call_count,1)
                self.assertEqual(detail_fetch.call_count,2)
                self.assertEqual(read("health_report.json")["status"],"ok")
                self.assertEqual(read("recipe_status.json")["recipe_data_source"],"cache")
                self.assertEqual(len(read("research_history.json")),1)
                self.assertFalse(read("health_report.json")["snapshot_previously_recorded"])
                self.assertEqual(read("strategy_status.json")["status"],"insufficient_coverage")
                research.main(now_ms=T+2000)
                self.assertTrue(read("health_report.json")["snapshot_previously_recorded"])
                self.assertEqual(len(read("research_history.json")),1)
                self.assertEqual(list(root.glob("*.tmp")),[])
                d=read("history_status.json");d["snapshot_ms"]-=HOUR
                (root/"history_status.json").write_text(json.dumps(d))
                research.main(now_ms=T+3000)
                self.assertEqual(read("health_report.json")["status"],"warning")
                self.assertIn("history_status: missing or mismatched snapshot",read("health_report.json")["issues"])
class RecipeCoverageTests(unittest.TestCase):
    def test_missing_price_categories_overlap(self):
        from recipe_engine import evaluate
        data={"vendor":{},"recipes":[{"id":10,"item":2,"qty":1,"r":[[999,1]]},{"id":11,"item":998,"qty":1,"r":[[1,1]]},{"id":12,"item":998,"qty":1,"r":[[999,1],[997,1]]}]}
        counts,rows,_=evaluate(market(),data)
        self.assertEqual(counts["missing_prices"],3)
        self.assertEqual(counts["missing_output_price_recipes"],2)
        self.assertEqual(counts["missing_material_price_recipes"],2)
        self.assertEqual(counts["missing_both_price_recipes"],1)
        self.assertEqual(counts["distinct_missing_material_ids"],2)
        self.assertEqual(rows,[])
class ScanGuardTests(unittest.TestCase):
    def fixtures(self):
        import datetime
        ts=lambda n:datetime.datetime.fromtimestamp(n,datetime.timezone.utc).isoformat()
        return {"market":KEY,"updated_at":ts(10000)},{"market":KEY,"reserved_at":ts(9990)},ts
    def test_successful_scan_cooldown(self):
        from scan_guard import decision
        status,attempt,_=self.fixtures()
        self.assertEqual(decision(13599,status,attempt),(False,13600))
        self.assertEqual(decision(13600,status,attempt),(True,13600))
    def test_failed_attempt_cooldown(self):
        from scan_guard import decision
        status,attempt,ts=self.fixtures()
        attempt["reserved_at"]=ts(12000)
        self.assertEqual(decision(16199,status,attempt),(False,16200))
        self.assertEqual(decision(16200,status,attempt),(True,16200))
    def test_invalid_or_future_timestamp_fails_closed(self):
        from scan_guard import decision
        status,attempt,ts=self.fixtures()
        status["updated_at"]=ts(20000)
        self.assertFalse(decision(10000,status,attempt)[0])
        status["updated_at"]="bad"
        with self.assertRaises(ValueError):decision(10000,status,attempt)
    def test_wrong_market_rejected(self):
        from scan_guard import decision
        status,attempt,_=self.fixtures()
        attempt["market"]="other"
        with self.assertRaises(ValueError):decision(20000,status,attempt)
class WatchdogTests(unittest.TestCase):
    def fixtures(self):
        import datetime
        from watchdog import REQUIRED,RESEARCH
        ts=lambda n:datetime.datetime.fromtimestamp(n,datetime.timezone.utc).isoformat()
        reports={n:{"market":KEY,"snapshot_ms":10000000,"status":"ok"} for n in REQUIRED+RESEARCH}
        reports["market_status"]["updated_at"]=ts(10000)
        return reports,ts
    def test_current_reports(self):
        from watchdog import diagnose
        reports,_=self.fixtures()
        r=diagnose(10060,reports)
        self.assertEqual(r["state"],"reports_current")
        self.assertFalse(r["eligible_by_cooldown"])
    def test_stale_data_even_with_old_green_health(self):
        from watchdog import diagnose
        reports,_=self.fixtures()
        r=diagnose(16000,reports)
        self.assertEqual(r["state"],"degraded")
        self.assertTrue(r["eligible_by_cooldown"])
        self.assertEqual(r["source_age_seconds"],6000)
    def test_missing_and_mismatched_reports(self):
        from watchdog import diagnose
        reports,_=self.fixtures()
        reports["health_report"]=None
        reports["depth_report"]["snapshot_ms"]-=1
        r=diagnose(10060,reports)
        self.assertIn("health_report",r["missing_reports"])
        self.assertIn("depth_report",r["mismatched_reports"])
        self.assertEqual(r["state"],"degraded")
    def test_pending_reservation_and_bad_timestamp(self):
        from watchdog import diagnose
        reports,ts=self.fixtures()
        r=diagnose(15000,reports,{"market":KEY,"reserved_at":ts(14000)})
        self.assertFalse(r["eligible_by_cooldown"])
        reports["market_status"]["updated_at"]="bad"
        self.assertEqual(diagnose(15000,reports)["state"],"invalid_guard_state")
class ScheduledCooldownTests(unittest.TestCase):
    """Exercise the actual workflow preflight using only synthetic guard state."""
    def preflight(self, now, event, failed=False):
        import datetime
        import io
        import json
        import textwrap
        from contextlib import redirect_stdout
        from pathlib import Path
        from unittest.mock import patch
        ts=lambda n:datetime.datetime.fromtimestamp(n,datetime.timezone.utc).isoformat()
        reports={
            "market_status.json":{"market":KEY,"updated_at":ts(10000)},
            "scan_attempt.json":{"market":KEY,"reserved_at":ts(12000 if failed else 9990)}
        }
        workflow=(Path(__file__).resolve().parent/".github/workflows/market.yml").read_text()
        block=workflow.split("python3 - <<'PY'\n",1)[1].split("\n          PY",1)[0]
        script=textwrap.dedent(block)
        with patch("time.time",return_value=now), patch("time.sleep") as sleep, \
             patch("os.environ",{"SCAN_EVENT":event}), \
             patch("pathlib.Path.exists",return_value=True), \
             patch("pathlib.Path.read_text",autospec=True,side_effect=lambda p:json.dumps(reports[p.name])), \
             redirect_stdout(io.StringIO()):
            exec(compile(script,"<workflow-preflight>","exec"),{})
            return sleep.call_args.args[0] if sleep.called else 0
    def test_schedule_near_boundary_waits(self):
        self.assertEqual(self.preflight(13500,"schedule"),102)
    def test_schedule_far_from_boundary_skips_wait(self):
        self.assertEqual(self.preflight(12900,"schedule"),0)
    def test_manual_keeps_existing_wait_bound(self):
        self.assertEqual(self.preflight(12900,"push"),702)
    def test_eligible_scan_does_not_wait(self):
        self.assertEqual(self.preflight(13600,"schedule"),0)
    def test_failed_reservation_margin_preserved(self):
        self.assertEqual(self.preflight(16100,"schedule",failed=True),102)

class ResetAndSnipingTests(unittest.TestCase):
    def with_history(self, d, price=180):
        hour=3600000
        d["series"]={"t":[T-i*hour for i in range(168,0,-1)],"ask":[price]*168}
        d["method"]={"v":2,"since":T-7*DAY}
        return d
    def test_seven_day_reference_excludes_current_future_and_deduplicates(self):
        from depth import seven_day_reference
        d=self.with_history(book())
        d["series"]["t"] += [T,T+3600000,T-3600000]
        d["series"]["ask"] += [999999,999999,180]
        self.assertEqual(seven_day_reference(d,T),180)
        d["series"]["ask"][-1]=1
        self.assertIsNone(seven_day_reference(d,T))
    def test_sparse_or_missing_history_is_not_a_seven_day_median(self):
        from depth import seven_day_reference
        d=self.with_history(book())
        d["series"]["t"]=d["series"]["t"][-24:]
        d["series"]["ask"]=d["series"]["ask"][-24:]
        self.assertIsNone(seven_day_reference(d,T))
        self.assertIsNone(seven_day_reference(book(),T))
    def test_full_reset_requires_complete_book_and_activity(self):
        d=self.with_history(book())
        d["book"]=[[100,10,2]]
        d["trades"]=[[T-1000,180,30,30]]
        r=analyze(dict(candidate(),added24=10),d,T)
        s=r["scenarios"][0]
        self.assertEqual(s["strategy"],"full_market_reset")
        self.assertEqual(s["target_copper"],180)
        self.assertGreater(s["ranking_proxy"],0)
        d["bookMore"]=1
        self.assertEqual(analyze(dict(candidate(),added24=10),d,T)["scenarios"][0]["ranking_proxy"],0)
        d["bookMore"]=0
        d["trades"]=[]
        self.assertEqual(analyze(dict(candidate(),added24=10),d,T)["scenarios"][0]["ranking_proxy"],0)
    def test_snipe_below_next_ask_and_seven_day_reference(self):
        d=self.with_history(book())
        d["book"]=[[100,1,1],[200,50,5]]
        d["trades"]=[[T-1000,200,30,30]]
        r=analyze(dict(candidate(),supported_target_proxy=250,added24=10),d,T)
        s=r["scenarios"][0]
        self.assertEqual(s["target_copper"],180)
        self.assertEqual(s["hypothetical_units"],1)
        self.assertEqual(s["strategy"],"price_level_reset")
        self.assertTrue(s["within_seven_day_reference"])
        self.assertGreater(s["ranking_proxy"],0)
        self.assertEqual(r["speculative_scenario"]["ranking_proxy"],0)
    def test_refill_reduces_reset_priority(self):
        d=self.with_history(book())
        d["book"]=[[100,10,1]]
        d["trades"]=[[T-1000,180,30,30]]
        def score(added): return analyze(dict(candidate(),added24=added),d,T)["scenarios"][0]["ranking_proxy"]
        self.assertGreater(score(10),score(1000))

class SnipingDiscoveryTests(unittest.TestCase):
    def fixture(self):
        return {"ask":100000,"ask2":200000,"median_hourly_ask":220000,
                "vol24":10,"sure24":8,"added24":10,"estimated_only":False}
    def test_requires_both_recent_reference_and_current_price_gap(self):
        from scan import snipe_priority
        c=self.fixture()
        self.assertGreater(snipe_priority(c),0)
        self.assertEqual(snipe_priority(dict(c,median_hourly_ask=100000)),0)
        self.assertEqual(snipe_priority(dict(c,ask2=100001)),0)
        self.assertEqual(snipe_priority(dict(c,median_hourly_ask=None)),0)
    def test_demand_and_supply_affect_priority(self):
        from scan import snipe_priority
        c=self.fixture()
        self.assertGreater(snipe_priority(c),snipe_priority(dict(c,added24=1000)))
        self.assertEqual(snipe_priority(dict(c,vol24=0)),0)
        self.assertEqual(snipe_priority(dict(c,sure24=None)),0)
        self.assertEqual(snipe_priority(dict(c,added24=None)),0)
    def test_estimated_only_remains_exploratory(self):
        from scan import snipe_priority
        c=self.fixture()
        self.assertGreater(snipe_priority(c),snipe_priority(dict(c,estimated_only=True,sure24=0)))
        self.assertGreater(snipe_priority(dict(c,estimated_only=True,sure24=0)),0)

if __name__=="__main__":
    unittest.main()
