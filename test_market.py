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
if __name__=="__main__":
    unittest.main()
