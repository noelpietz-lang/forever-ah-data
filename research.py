"""Derived research only. No raw-data redistribution or real trade execution."""
import json, math, datetime, statistics
from scan import ROOT, KEY, save
DAY=86400000

def health(status,overview,depth,now_ms):
    issues=[]
    for label,d in (("overview",overview),("depth",depth),("status",status)):
        if d.get("market")!=KEY: issues.append(label+": wrong market")
        if d.get("snapshot_ms")!=overview.get("snapshot_ms"): issues.append(label+": snapshot mismatch")
    t=overview.get("snapshot_ms")
    if not isinstance(t,int) or t<=0 or t>now_ms: issues.append("invalid or future snapshot")
    elif now_ms-t>90*60000: issues.append("snapshot older than 90 minutes")
    if status.get("status")!="ok": issues.append("scanner status not ok")
    if depth.get("succeeded",0)!=depth.get("attempted"): issues.append("partial detail coverage")
    if not depth.get("attempted"): issues.append("no detail requests")
    return {"market":KEY,"snapshot_ms":t,"snapshot_age_minutes":round((now_ms-t)/60000,1) if type(t)==int else None,"status":"warning" if issues else "ok","issues":issues,"detail_errors":depth.get("errors",[])}

def scenarios(depth):
    rows=[]
    for item in depth.get("results",[]):
        for s in item.get("scenarios",[]):
            q=s["hypothetical_units"]; cost=s["cost_copper"]; target=s["target_copper"]
            if q<=0 or cost<=0 or target<=0: continue
            rows.append({"id":item["id"],"name":item["name"],"target":target,"units":q,"cost":cost,"net_before_deposit":s["net_before_lost_deposits"],"break_even_average":s["break_even_unit_copper"],"max_average_entry_before_deposit":math.floor(target*.95),"observed_target_volume_24h":s["observed_trade_units_at_or_above_target_24h"],"visible_competition":s["remaining_units_at_or_below_target_visible"],"complete_book_to_target":s["book_complete_to_target"],"ranking":s["ranking_proxy"],"stack_size":None,"post_quantity":None,"state":"research_only","source":item.get("source")})
    return sorted(rows,key=lambda x:x["ranking"],reverse=True)

def append_history(history,health_report,overview,depth):
    """Only store own operational aggregate metrics, never provider price history."""
    t=overview["snapshot_ms"]
    if health_report["status"]!="ok": return history
    if any(x["snapshot_ms"]==t for x in history): return history
    row={"snapshot_ms":t,"items_screened":overview["items_seen"],"candidates_found":overview["signals_found"],"details_checked":depth["succeeded"]}
    return sorted(history+[row],key=lambda x:x["snapshot_ms"])[-2160:]

def paper_probe(old,rows,t):
    """Synthetic research hypotheses, NOT simulated or actual fills."""
    if any(x["snapshot_ms"]==t for x in old): return old
    if not rows:return old
    best=rows[0]
    return (old+[{"snapshot_ms":t,"item_id":best["id"],"status":"hypothesis_only","execution":"unverified_stack_and_latency","review_after_ms":t+DAY,"realized_profit":None}])[-2160:]

def main(now_ms=None):
    def read(name,default=None):
        p=ROOT/name
        if not p.exists() and default is not None:return default
        return json.loads(p.read_text())
    overview=read("opportunities.json")
    depth=read("depth_report.json")
    status=read("market_status.json")
    h=health(status,overview,depth,int(datetime.datetime.now(datetime.timezone.utc).timestamp()*1000) if now_ms is None else now_ms)
    reports={name:read(name+".json",{}) for name in ("recipe_status","history_status","paper_status","strategy_status","forward_status")}
    for name,d in reports.items():
        if d.get("market")!=KEY or d.get("snapshot_ms")!=overview.get("snapshot_ms"):
            h["issues"].append(name+": missing or mismatched snapshot")
    if reports["recipe_status"].get("status")!="ok": h["issues"].append("recipe analysis failed")
    if reports["history_status"].get("status")!="ok": h["issues"].append("history analysis incomplete")
    if h["issues"]:h["status"]="warning"
    old_history=read("research_history.json",[])
    h["snapshot_previously_recorded"]=any(x["snapshot_ms"]==overview["snapshot_ms"] for x in old_history)
    save("health_report.json",h)
    history=append_history(old_history,h,overview,depth)
    save("research_history.json",history)
    rows=scenarios(depth) if h["status"]=="ok" else []
    # Scenario calculations are not exported by default while data rights are unresolved.
    # No provider prices, volumes or per-item hypotheses added to the public repository.
    save("research_status.json",{"market":KEY,"snapshot_ms":overview["snapshot_ms"],"scenario_count":len(rows),"history_snapshots":len(history),"publication":"aggregate operational metrics only","tsm":"research calculations implemented; stack sizes and deposit unknown; no importable operations","paper":reports["paper_status"].get("status","missing"),"forecast":reports["history_status"].get("status","missing"),"strategy":reports["strategy_status"].get("status","missing"),"forward":reports["forward_status"].get("status","missing"),"validation":"Historical and synthetic evaluation only; independently selected live cohorts still need evidence"})
if __name__=="__main__":main()
