"""Evaluate earlier published hypotheses, without asserting hypothetical fills.
No per-item report added to public storage, no new API requests.
"""
import datetime
from history_engine import HOUR, positive, hourly_rows

def assess(previous,current,details,budget=1000000):
    out={"status":"no_prior_snapshot","evaluated_hypotheses":0,"target_volume_supported":0,"confirmed_target_volume_supported":0,"hypothetical_cost":0,"hypothetical_unconfirmed_capital":0,"incomplete_sample_hypotheses":0,"no_eligible_intervals":0,"queue_evaluable_hypotheses":0,"queue_unknown_hypotheses":0,"inferred_queue_volume_supported":0,"confirmed_queue_volume_supported":0}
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
    out.update({"status":"exploratory_forward_observation","prior_snapshot_ms":old,"current_snapshot_ms":now,"prior_report_generated_ms":published,"warning":"Earlier hypotheses only; entry, queue and individual sale unverified. Queue support is a necessary volume comparison against prior visible stock, not FIFO, new supply or a fill prediction. Independent virtual budget for this cohort, no actual realized profit."})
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
        allowed={b["t"] for a,b in zip(rows,rows[1:]) if a["t"]>=published and b.get("sold") is not None and 0<b["t"]-a["t"]<=2.5*HOUR}
        if not allowed:
            out["no_eligible_intervals"]+=1
            continue
        sample=d.get("trades",[])
        timestamps=[r[0] for r in sample if len(r)==4 and type(r[0])==int]
        if len(sample)>=200 and (not timestamps or min(timestamps)>min(allowed)):
            out["incomplete_sample_hypotheses"]+=1
            continue
        method=d.get("method") or {}
        since=method.get("since")
        trades=[]
        seen=set()
        for r in sample:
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
        queue=s.get("remaining_units_at_or_below_target_visible")
        if type(queue)!=int or queue<0:
            out["queue_unknown_hypotheses"]+=1
        else:
            out["queue_evaluable_hypotheses"]+=1
            out["inferred_queue_volume_supported"]+=inferred>=units+queue
            out["confirmed_queue_volume_supported"]+=confirmed>=units+queue
    return out

def prior_report(root,snapshot):
    """Reuse already committed reports; never publish an extra price database."""
    import subprocess,json
    try:
        log=subprocess.check_output(["git","log","-n","48","--format=%H %ct","--","depth_report.json"],cwd=root,text=True,stderr=subprocess.DEVNULL,timeout=10)
        for line in log.splitlines():
            sha,ct=line.split()
            if int(ct)*1000>snapshot-2*HOUR: continue
            raw=subprocess.check_output(["git","show",sha+":depth_report.json"],cwd=root,text=True,stderr=subprocess.DEVNULL,timeout=5)
            d=json.loads(raw)
            g=datetime.datetime.fromisoformat(d["generated_at"])
            if g.tzinfo is None:continue
            effective=max(int(g.timestamp()*1000),int(ct)*1000)
            if effective<=snapshot-2*HOUR and d.get("snapshot_ms",snapshot)<snapshot:
                d["generated_at"]=datetime.datetime.fromtimestamp(effective/1000,datetime.timezone.utc).isoformat()
                return d
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):pass
    return None
