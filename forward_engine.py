"""Evaluate earlier published hypotheses, without asserting hypothetical fills.
No per-item report added to public storage, no new API requests.
"""
import datetime
from history_engine import HOUR, positive, hourly_rows

def assess(previous,current,details,budget=1000000):
    out={"status":"no_prior_snapshot","evaluated_hypotheses":0,"target_volume_supported":0,"confirmed_target_volume_supported":0,"hypothetical_cost":0,"hypothetical_unconfirmed_capital":0}
    if not previous or previous.get("market")!=current.get("market"): return out
    old=previous.get("snapshot_ms");now=current.get("snapshot_ms")
    if type(old)!=int or type(now)!=int or old>=now:
        out["status"]="same_or_out_of_order_snapshot";return out
    try:
        g=datetime.datetime.fromisoformat(previous["generated_at"])
        if g.tzinfo is None: return out
        published=int(g.timestamp()*1000)
    except (ValueError,TypeError,KeyError):return out
    if not old<=published<now:
        out["status"]="no_post_publication_market_observations";return out
    out.update({"status":"exploratory_forward_observation","prior_snapshot_ms":old,"current_snapshot_ms":now,"prior_report_generated_ms":published,"warning":"Earlier hypotheses only; entry, queue and individual sale unverified. Independent virtual budget for this cohort, no actual realized profit."})
    candidates=[]
    for item in previous.get("results",[]):
        scenarios=item.get("scenarios",[])
        if scenarios:
            s=scenarios[0]
            if s.get("ranking_proxy",0)>0 and s.get("book_complete_to_target"): candidates.append((item["id"],s))
    out["prior_candidates"]=len(candidates)
    out["overlap_items"]=sum(i in details for i,_ in candidates)
    for iid,s in sorted(candidates,key=lambda x:x[1]["ranking_proxy"],reverse=True):
        cost=s.get("cost_copper");units=s.get("hypothetical_units");target=s.get("target_copper")
        if not all(positive(x) for x in (cost,units,target)) or out["hypothetical_cost"]+cost>budget: continue
        d=details.get(iid)
        if not d: continue
        try:
            rows=hourly_rows(d,now)
        except (ValueError,TypeError,KeyError):continue
        # A trade attributed to a snapshot may have happened during the
        # preceding interval. Only include intervals wholly after report creation.
        allowed={b["t"] for a,b in zip(rows,rows[1:]) if a["t"]>=published and 0<b["t"]-a["t"]<=2.5*HOUR}
        if not allowed: continue
        method=d.get("method") or {}
        since=method.get("since")
        trades=[]
        seen=set()
        for r in d.get("trades",[]):
            if len(r)!=4 or r[0] not in allowed or not positive(r[1]) or not positive(r[2]) or r[1]<target:continue
            k=tuple(r)
            if k not in seen:seen.add(k);trades.append(r)
        inferred=sum(r[2] for r in trades)
        confirmed=sum(r[3] for r in trades if method.get("v")==2 and type(since)==int and r[0]>=since and positive(r[3]) and r[3]<=r[2])
        out["evaluated_hypotheses"]+=1
        out["hypothetical_cost"]+=cost
        out["hypothetical_unconfirmed_capital"]+=cost
        out["target_volume_supported"]+=inferred>=units
        out["confirmed_target_volume_supported"]+=confirmed>=units
    return out
