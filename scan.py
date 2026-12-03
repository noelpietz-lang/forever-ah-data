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
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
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
        capacity=max(0,min(math.floor(1000000/a),vol if positive(vol) else 1,o.get("listed") or 1))
        candidates.append({"id":item["id"],"name":item.get("name"),"class":item.get("cls"),"ask":a,"ask2":next_price,"listed":o.get("listed"),"depth5":o.get("depth5"),"vol24":vol,"sure24":o.get("sure24"),"added24":o.get("added24"),"flowHours":o.get("flowHours"),"mean_inferred_sale":realized,"median_hourly_ask":hist,"estimated_only":bool(item.get("nc")),"signals":signals,"ranking_proxy":round(unit*capacity),"unit_margin_proxy":round(unit),"source":BASE+"/m/"+KEY+"/"+str(item["id"])})
    return priced,candidates
def main():
    import os
    m=json.loads(pathlib.Path(os.environ["AH_INPUT"]).read_text()) if os.environ.get("AH_INPUT") else get("/api/m/"+KEY)
    priced,candidates=scan(m)
    now=datetime.datetime.now(datetime.timezone.utc).isoformat()
    # Compact derived research, not a public mirror of provider raw data.
    by_scale=sorted(candidates,key=lambda x:x["ranking_proxy"],reverse=True)
    by_unit=sorted(candidates,key=lambda x:x["unit_margin_proxy"] if x["ask"]<=1000000 else -1,reverse=True)
    selected={x["id"]:x for x in by_scale[:30]+by_unit[:20] if x["ask"]<=1000000}
    report={"schema":1,"market":KEY,"source":BASE+"/data/","snapshot_ms":m["t"],"generated_at":now,"items_seen":len(m["items"]),"items_priced":priced,"signals_found":len(candidates),"published_candidates":len(selected),"candidate_limit_reason":"compact output; full overview screened; ranked by two proxies","fee_assumption":0.05,"budget_proxy_copper":1000000,"warning":"Discovery only. No stack size, order book, target-price demand, or deposits verified. No executable buy recommendations. Sales inferred.","candidates":list(selected.values())}
    save("opportunities.json",report)
    save("market_status.json",{"status":"ok","updated_at":now,"snapshot_ms":m["t"],"market":KEY,"items_seen":len(m["items"]),"items_priced":priced,"signals_found":len(candidates),"source":BASE+"/data/"})
if __name__=="__main__":
    main()
