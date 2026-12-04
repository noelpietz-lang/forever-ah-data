"""Market-wide discovery, not trade execution. Prices in copper."""
import json, pathlib, urllib.request, datetime, statistics, math, time
ROOT=pathlib.Path(__file__).resolve().parent
BASE="https://auctionhouse.tk.gg"
KEY="eu-2-110"
def get(path):
    req=urllib.request.Request(BASE+path,headers={"User-Agent":"Forever-AH-research/1.0","Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=60) as r:
        return json.load(r)
def positive(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>0
def save(name,data):
    p=ROOT/name
    tmp=p.with_suffix(p.suffix+".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(p)
def scan(m):
    h=m["house"]
    if (h["key"],h["region"],h["grp"],h["faction"])!=(KEY,"eu",1,"alliance"):
        raise ValueError("Wrong market")
    if not positive(m["t"]) or not m["items"]:
        raise ValueError("Empty or undated snapshot")
    fields=m["f"]
    if not {"ask","ask2","vol24","listed","value24","depth5","added24"}.issubset(fields):
        raise ValueError("Missing overview fields")
    candidates=[]
    priced=0
    for item in m["items"]:
        o=dict(zip(fields,item["o"]))
        a=o.get("ask")
        if not positive(a): continue
        priced+=1
        vol=o.get("vol24")
        value=o.get("value24")
        realized=value/vol if positive(vol) and positive(value) else None
        prices=[x for x in item.get("s",[]) if positive(x)]
        hist=statistics.median(prices) if prices else None
        next_price=o.get("ask2")
        signals={}
        for label,target in (("next_ask",next_price),("mean_inferred_sale",realized),("median_hourly_ask",hist)):
            if positive(target) and target*.95>a:
                signals[label]=round(target*.95-a,2)
        if not signals: continue
        # Ranking only: observed volume is NOT guaranteed demand at target.
        unit=max(signals.values())
        supported=min(realized,hist) if positive(realized) and positive(hist) else None
        supported_margin=max(0,supported*.95-a) if supported else 0
        flow_weight=min(1,vol/max(1,o.get("added24") or 1)) if positive(vol) else 0
        rank_unit=supported_margin*flow_weight
        capacity=max(0,min(math.floor(1000000/a),vol if positive(vol) else 1,o.get("listed") or 1))
        candidates.append({"id":item["id"],"name":item.get("name"),"class":item.get("cls"),"ask":a,"ask2":next_price,"listed":o.get("listed"),"depth5":o.get("depth5"),"vol24":vol,"sure24":o.get("sure24"),"added24":o.get("added24"),"flowHours":o.get("flowHours"),"mean_inferred_sale":realized,"median_hourly_ask":hist,"estimated_only":bool(item.get("nc")),"signals":signals,"supported_target_proxy":supported,"supported_margin_proxy":round(supported_margin),"flow_weight":flow_weight,"ranking_proxy":round(rank_unit*capacity),"unit_margin_proxy":round(unit),"source":BASE+"/m/"+KEY+"/"+str(item["id"])})
    return priced,candidates
def bargain_priority(c):
    """Research priority, not an expected profit or an executable order.

    depth5 bounds cheap units; use its worst price, not the minimum quote.
    Confirmed daily activity limits capacity; new supply discounts the score.
    Missing observations and non-commodities belong to exploration only.
    """
    a,target,depth,sure,added,listed=(c.get(k) for k in
        ("ask","supported_target_proxy","depth5","sure24","added24","listed"))
    if c.get("estimated_only") or not all(positive(v) for v in (a,target,depth,sure,listed)):
        return 0
    if not isinstance(added,(int,float)) or isinstance(added,bool) or not math.isfinite(added) or added<0:
        return 0
    cap=math.floor(a*1.05)
    margin=math.floor(target*.95)-cap
    if margin<=0: return 0
    units=min(math.floor(1000000/cap),depth,sure,listed)
    # Continuous workload penalty: 100 units is a reference, not a limit.
    return round(units*margin*sure/max(1,sure+added)/(1+units/100))

def snipe_priority(c):
    """Single-unit bargain research: next quote AND recent quote median.

    Overview has only 24h quotes. Seven-day confirmation happens in depth.py.
    Estimated non-commodity flow remains exploratory, never confirmed demand.
    """
    a,nxt,hist,vol,added,sure=(c.get(k) for k in
        ("ask","ask2","median_hourly_ask","vol24","added24","sure24"))
    if not all(positive(v) for v in (a,nxt,hist,vol)): return 0
    if not isinstance(added,(int,float)) or isinstance(added,bool) or not math.isfinite(added) or added<0: return 0
    margin=math.floor(min(nxt-1,hist)*.95)-a
    if margin<=0: return 0
    if c.get("estimated_only"):
        activity=vol
        confidence=.25 # Exploration preference, not a probability.
    elif positive(sure):
        activity=min(sure,vol)
        confidence=1
    else: return 0
    return round(margin*min(1,activity)*activity/max(1,activity+added)*confidence)

def main():
    import os
    m=json.loads(pathlib.Path(os.environ["AH_INPUT"]).read_text()) if os.environ.get("AH_INPUT") else get("/api/m/"+KEY)
    priced,candidates=scan(m)
    now=datetime.datetime.now(datetime.timezone.utc).isoformat()
    # Compact derived research, not a public mirror of provider raw data.
    affordable=[x for x in candidates if x["ask"]<=1000000]
    by_scale=sorted(affordable,key=lambda x:(bargain_priority(x),x["ranking_proxy"]),reverse=True)
    by_snipe=sorted((x for x in affordable if snipe_priority(x)>0),key=snipe_priority,reverse=True)
    # Two scalable markets and up to two isolated bargain markets in the four
    # priority slots; keep existing followup and rotation budgets unchanged.
    priority=list({x['id']:x for x in by_scale[:2]+by_snipe[:4]+by_scale[:4]}.values())[:4]
    by_unit=sorted(affordable,key=lambda x:x["supported_margin_proxy"]*x["flow_weight"],reverse=True)
    exploratory=sorted(affordable,key=lambda x:x["unit_margin_proxy"],reverse=True)
    selected={x["id"]:x for x in priority+by_scale[:40]+by_unit[:20]+exploratory[:10] if x["ask"]<=1000000}
    report={"schema":2,"market":KEY,"source":BASE+"/data/","snapshot_ms":m["t"],"generated_at":now,"items_seen":len(m["items"]),"items_priced":priced,"signals_found":len(candidates),"published_candidates":len(selected),"candidate_limit_reason":"compact output; full overview screened; priority slots split between scalable bargains and isolated underpricing; confirmed activity, supply pressure and workload proxy; separate exploratory signals","fee_assumption":0.05,"budget_proxy_copper":1000000,"warning":"Discovery only. No stack size, order book, target-price demand, or deposits verified. No executable buy recommendations. Sales inferred.","candidates":list(selected.values())}
    save("opportunities.json",report)
    try:
        from recipe_engine import evaluate, load_recipes_with_metadata, material_signals
        recipes, metadata=load_recipes_with_metadata()
        counts, rows, _ = evaluate(m, recipes)
        signals=material_signals(m, recipes, rows)
        counts['materials_with_active_output_exposure']=len(signals)
        counts['materials_with_observed_turnover_and_additions']=sum(x['turnover_to_additions'] is not None for x in signals.values())
        save("recipe_status.json", {"market":KEY,"snapshot_ms":m["t"],"status":"ok",**counts,**metadata,"warning":"Theoretical margins at minimum quotes, not executable trades or measured demand."})
    except Exception as exc:
        save("recipe_status.json", {"market":KEY,"snapshot_ms":m["t"],"status":"error","error":str(exc)[:250]})
    save("market_status.json",{"status":"ok","updated_at":now,"snapshot_ms":m["t"],"market":KEY,"items_seen":len(m["items"]),"items_priced":priced,"signals_found":len(candidates),"source":BASE+"/data/"})
if __name__=="__main__":
    main()
