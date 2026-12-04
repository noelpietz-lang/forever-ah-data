"""V3: sequential, bounded detail research. Never executes trades."""
import datetime, math, statistics, time
from scan import get, save, positive, KEY, BASE

BUDGET=1000000
FEE=.05
DAY=86400000

def execution_priority(net,units,competing,sure24,added24,complete):
    """Conservative ranking proxy, not a predicted fill or profit."""
    if not complete or not positive(sure24) or not positive(net):
        return 0
    if not isinstance(added24,(int,float)) or isinstance(added24,bool) or not math.isfinite(added24) or added24<0:
        return 0
    # Charge all visible cheaper/equal stock ahead of the hypothetical purchase.
    # All-market new listings are a pressure proxy, not a target-price forecast.
    capacity=min(1,max(0,sure24-competing)/max(1,units))
    pressure=sure24/max(1,sure24+added24)
    return round(net*capacity*pressure/(1+units/100))

def seven_day_reference(detail,snapshot):
    """Past hourly cheapest asks, not transaction prices; missing hours stay missing."""
    series=detail.get("series") or {}
    if not isinstance(series,dict): return None
    times,asks=series.get("t"),series.get("ask")
    if not isinstance(times,list) or not isinstance(asks,list) or len(times)!=len(asks):
        return None
    hours={}
    for t,p in zip(times,asks):
        if type(t)!=int or not snapshot-7*DAY<=t<snapshot or not positive(p):
            continue
        slot=t//3600000
        # A conflicting duplicate hour cannot improve the historical reference.
        if slot in hours and hours[slot]!=p:
            return None
        hours[slot]=p
    # Require at least half the possible hours and observations spanning six days.
    if len(hours)<84 or max(hours)-min(hours)<144: return None
    return math.floor(statistics.median(hours.values()))

def analyze(c,d,snapshot):
    h=d["house"]
    if (h["key"],h["region"],h["grp"],h["faction"])!=(KEY,"eu",1,"alliance") or d["item"]["id"]!=c["id"]:
        raise ValueError("Wrong market or item")
    t=d["bookT"]
    if t!=snapshot:
        raise ValueError("Order book and overview timestamps differ")
    book=d["book"]
    if not book or any(len(row)!=3 or not all(type(v)==int and v>0 for v in row) or row[2]>row[1] for row in book):
        raise ValueError("Invalid book")
    if any(book[i][0]>=book[i+1][0] for i in range(len(book)-1)):
        raise ValueError("Unsorted price levels")
    if book[0][0]!=c["ask"]:
        raise ValueError("Best ask differs from overview")
    trades=[r for r in d.get("trades",[]) if len(r)==4 and t-7*DAY<r[0]<=t and positive(r[1]) and positive(r[2])]
    method=d.get("method") or {}
    since=method.get("since")
    confirmed=[r for r in trades if method.get("v")==2 and type(since)==int and r[0]>=since and positive(r[3]) and r[3]<=r[2]]
    reference=seven_day_reference(d,t)
    targets=set()
    if reference is not None:
        targets.add(reference)
        if len(book)>1:
            targets.add(min(reference,book[1][0]-1))
    for p in (c.get("supported_target_proxy"),c.get("mean_inferred_sale"),c.get("median_hourly_ask")):
        if positive(p): targets.add(math.floor(p))
    for p,_,_ in book[1:12]:
        targets.add(p-1)
    scenarios=[]; speculative=[]
    for target in sorted(targets):
        if target*(1-FEE)<=book[0][0]: continue
        below=[r for r in book if r[0]<=target]
        if not below: continue
        # Compare affordable cheapest-first prefixes, including partial levels.
        # All quantities are hypothetical commodity units, not verified stack orders.
        units=cost=0
        prefixes=[]
        for p,q,_ in below:
            if p>=target*(1-FEE): break
            take=min(q,(BUDGET-cost)//p)
            for n in sorted({take//4,take//2,3*take//4,take}):
                if n>0: prefixes.append((units+n,cost+n*p))
            units+=take
            cost+=take*p
            if take<q: break
        if not prefixes: continue
        total_visible=sum(r[1] for r in below)
        complete_to_target=(type(d.get("bookMore"))==int and d["bookMore"]==0) or target<book[-1][0]
        sold24=sum(r[2] for r in trades if r[0]>t-DAY and r[1]>=target)
        sold7=sum(r[2] for r in trades if r[1]>=target)
        sure7=sum(r[3] for r in confirmed if r[1]>=target)
        sure24=sum(r[3] for r in confirmed if r[0]>t-DAY and r[1]>=target)
        alternatives=[]
        for units,cost in prefixes:
            competing=total_visible-units
            net=math.floor(units*target*(1-FEE))-cost
            stress=math.floor(units*target*.8*(1-FEE))-cost
            strategy=('full_market_reset' if d.get('bookMore')==0 and units==sum(r[1] for r in book) else 'price_level_reset' if complete_to_target and competing==0 else 'partial_bargain')
            priority=execution_priority(net,units,competing,sure24,c.get("added24"),complete_to_target)
            # Never prioritize a raised quote above a supported seven-day reference.
            if reference is not None and target>reference: priority=0
            alternatives.append({"strategy":strategy,"seven_day_reference_available":reference is not None,"within_seven_day_reference":target<=reference if reference is not None else None,"target_copper":target,"hypothetical_units":units,"cost_copper":cost,"net_before_lost_deposits":net,"stress_20pct_price_drop":stress,"zero_sales_cash_tied":cost,"break_even_unit_copper":math.ceil(cost/units/(1-FEE)),"remaining_units_at_or_below_target_visible":competing,"book_complete_to_target":complete_to_target,"observed_trade_units_at_or_above_target_24h":sold24,"observed_trade_units_at_or_above_target_7d":sold7,"confirmed_subset_7d":sure7,"ranking_proxy":priority})
        # One ranked scenario per target, so different sizes do not crowd out
        # other price hypotheses. Retain the max-profit alternative separately.
        scenarios.append(max(alternatives,key=lambda r:(r["ranking_proxy"],r["net_before_lost_deposits"])))
        speculative.append(max(alternatives,key=lambda r:r["net_before_lost_deposits"]))
    ranked=sorted(scenarios,key=lambda r:(r["ranking_proxy"],r["net_before_lost_deposits"]),reverse=True)
    spec=sorted(speculative,key=lambda r:r["net_before_lost_deposits"],reverse=True)
    return {"id":c["id"],"name":c["name"],"book_snapshot_ms":t,"visible_levels":len(book),"additional_levels":d.get("bookMore"),"best_ask":book[0][0],"trades_rows_returned":len(d.get("trades",[])),"earliest_observed_trade_ms":min((r[0] for r in trades),default=None),"volume_24h_overview":c.get("vol24"),"added_24h_overview":c.get("added24"),"scenarios":ranked[:3],"speculative_scenario":spec[0] if spec else None,"source":c["source"]}

def select_candidates(candidates, snapshot, limit=10, followup_ids=()):
    """Keep four priority markets, up to three followups, and discovery slots."""
    unique=list({c["id"]:c for c in candidates}.values())
    if len(unique)<=limit: return unique
    core=unique[:min(4,limit)]
    by_id={c['id']:c for c in unique[len(core):]}
    follow=[]
    for iid in followup_ids:
        if len(follow)>=min(3,max(0,limit-len(core)-1)): break
        if iid in by_id: follow.append(by_id.pop(iid))
    core=core+follow
    pool=list(by_id.values())
    slots=min(limit-len(core),len(pool))
    if slots==0: return core
    start=(int(snapshot)//3600000*slots)%len(pool)
    return core+[pool[(start+i)%len(pool)] for i in range(slots)]

def main():
    import json
    from scan import ROOT
    overview=json.loads((ROOT/"opportunities.json").read_text())
    candidates=overview["candidates"]
    from forward_engine import assess, prior_report
    previous=prior_report(ROOT,overview["snapshot_ms"])
    eligible=[]
    if previous and previous.get("market")==KEY:
        for item in previous.get("results",[]):
            scenarios=item.get("scenarios",[])
            if scenarios and scenarios[0].get("ranking_proxy",0)>0 and scenarios[0].get("book_complete_to_target"):
                eligible.append((item["id"],scenarios[0]["ranking_proxy"]))
    followup_ids=[iid for iid,_ in sorted(eligible,key=lambda x:x[1],reverse=True)]
    selected=select_candidates(candidates,overview["snapshot_ms"],followup_ids=followup_ids)
    from history_engine import hourly_rows, evaluate_history, quote_replay, aggregate
    from paper_engine import replay_portfolio
    from strategy_engine import compare
    results=[]; errors=[]; histories=[]; history_errors=0; replay_inputs={}; forward_details={}
    for c in selected:
        try:
            d=get("/api/m/"+KEY+"/item/"+str(c["id"])+"?hours=336&v="+str(overview["snapshot_ms"]))
            # Provider includes siblings; never use, compare, or persist them.
            d.pop("siblings",None)
            results.append(analyze(c,d,overview["snapshot_ms"]))
            forward_details[c["id"]]=d
            try:
                h=evaluate_history(d,overview["snapshot_ms"])
                hourly=hourly_rows(d,overview["snapshot_ms"])
                h["replay"]=quote_replay(hourly)
                method=d.get("method") or {}
                since=method.get("since")
                if method.get("v")==2 and type(since)==int and since>0:
                    trades=[r for r in d.get("trades",[]) if len(r)==4 and type(r[0])==int and since<=r[0]<=overview["snapshot_ms"]]
                    replay_inputs[c["id"]]={"rows":[r for r in hourly if r["t"]>=since],"trades":trades,"trades_truncated":len(d.get("trades",[]))>=200}
                histories.append(h)
            except (ValueError,TypeError,KeyError):
                history_errors+=1
        except Exception as e:
            errors.append({"id":c["id"],"error":str(e)[:250]})
        time.sleep(2)
    paper=[replay_portfolio(replay_inputs,queue_units=q,deposit=deposit,discount_bps=discount) for q in (1,10) for deposit in (0,100) for discount in (1000,2000)]
    save("forward_status.json",{"market":KEY,"snapshot_ms":overview["snapshot_ms"],**assess(previous,overview,forward_details)})
    save("strategy_status.json",{"market":KEY,"snapshot_ms":overview["snapshot_ms"],**compare(replay_inputs,overview["snapshot_ms"])})
    save("paper_status.json",{"market":KEY,"snapshot_ms":overview["snapshot_ms"],"status":"experimental_replay","items":len(replay_inputs),"scenarios":paper,"warning":"Ex-post selected items, one-unit modeled entries, incomplete inferred trade sample, queue unknown, assumed deposit; not actual fills, not validated strategy, scenario accounts independent."})
    save("history_status.json",{"market":KEY,"snapshot_ms":overview["snapshot_ms"],"status":"partial" if history_errors or errors else "ok","history_errors":history_errors,**aggregate(histories),"warning":"Historical observations only; quote crossings are not fills. No raw history stored; forecast accuracy not yet validated across independently selected markets."})
    save("depth_report.json",{"schema":1,"market":KEY,"snapshot_ms":overview["snapshot_ms"],"generated_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"selection_policy":"four priority markets, up to three eligible prior hypotheses, remaining rotating discovery slots by source hour","candidate_pool_size":len(candidates),"selected_ids":[c["id"] for c in selected],"attempted":len(selected),"succeeded":len(results),"errors":errors,"warning":"Hypothetical scenarios only. Aggregated price levels cannot prove stack sizes, trades are capped at 200 rows and partly inferred; target-price counts are observed lower-coverage samples, not demand forecasts. 5% fee assumption, deposits excluded. No executable recommendation without live check. Budget per scenario, alternatives not additive.","results":results})
if __name__=="__main__":
    main()
