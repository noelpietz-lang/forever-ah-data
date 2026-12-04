"""Offline evaluation of provider history. Do not persist raw item series publicly."""
import math, statistics
HOUR=3600000
DAY=24*HOUR

def nonnegative(x):
    return type(x) in (int,float) and math.isfinite(x) and x>=0
def positive(x):
    return nonnegative(x) and x>0

def hourly_rows(detail,snapshot):
    series=detail.get("series") or {}
    times=series.get("t",[])
    if not isinstance(times,list): return []
    fields=("ask","listed","sold","added","sure")
    columns={k:series.get(k) for k in fields}
    if any(not isinstance(columns[k],list) or len(columns[k])!=len(times) for k in ("ask","sold","added")):
        return []
    result={}
    for i,t in enumerate(times):
        if type(t)!=int or not 0<t<=snapshot: continue
        row={"t":t}
        for k,v in columns.items():
            n=v[i] if isinstance(v,list) and len(v)==len(times) else None
            row[k]=n if nonnegative(n) else None
        if t in result and row!=result[t]: raise ValueError("conflicting historical timestamp")
        result[t]=row
    return [result[t] for t in sorted(result)]

def daily_blocks(rows,since):
    """Fixed UTC days with full 24-hour flow coverage; missing != zero."""
    buckets={}
    for r in rows:
        t=r["t"]
        if t-HOUR<since: continue
        buckets.setdefault(t//DAY,[]).append(r)
    out=[]
    for day,rs in sorted(buckets.items()):
        hours={r["t"]//HOUR for r in rs}
        if len(rs)!=24 or len(hours)!=24: continue
        if any(r["sold"] is None or r["added"] is None for r in rs): continue
        out.append({"day":day,"sold":sum(r["sold"] for r in rs),"added":sum(r["added"] for r in rs)})
    return out

def forecast_test(blocks,field):
    """Fixed baseline vs trailing three days, strictly forward evaluation."""
    by_day={r["day"]:r[field] for r in blocks}
    naive=[]; smooth=[]
    for day,actual in sorted(by_day.items()):
        if not all(day-k in by_day for k in (1,2,3)): continue
        naive.append(abs(actual-by_day[day-1]))
        smooth.append(abs(actual-statistics.mean(by_day[day-k] for k in (1,2,3))))
    return {"evaluated_days":len(naive),"baseline_absolute_error":sum(naive),"mean3_absolute_error":sum(smooth)}

def next_day_forecast(blocks,field,snapshot):
    """Past-only model selection with a walk-forward comparison.
    Residual envelope is descriptive, not a calibrated prediction interval.
    """
    day=snapshot//DAY
    known={r["day"]:r[field] for r in blocks if r["day"]<day}
    errors={"last_day":[],"mean3":[]}
    adaptive=[]; baseline=[]
    for d,actual in sorted(known.items()):
        if not all(d-k in known for k in (1,2,3)):continue
        forecasts={"last_day":known[d-1],"mean3":statistics.mean(known[d-k] for k in (1,2,3))}
        if len(errors["last_day"])>=3:
            chosen=min(errors,key=lambda k:(statistics.mean(errors[k]),k!="last_day"))
            adaptive.append(abs(actual-forecasts[chosen]))
            baseline.append(abs(actual-forecasts["last_day"]))
        for k,p in forecasts.items():errors[k].append(abs(actual-p))
    out={"status":"insufficient_recent_flow","walkforward_days":len(adaptive),"adaptive_absolute_error":sum(adaptive),"baseline_absolute_error":sum(baseline)}
    if not all(day-k in known for k in (1,2,3)) or len(errors["last_day"])<3:return out
    chosen=min(errors,key=lambda k:(statistics.mean(errors[k]),k!="last_day"))
    estimate=known[day-1] if chosen=="last_day" else statistics.mean(known[day-k] for k in (1,2,3))
    residuals=sorted(errors[chosen])
    envelope=residuals[max(0,math.ceil(.8*len(residuals))-1)]
    return {**out,"status":"exploratory_forecast","forecast_day_ms":day*DAY,"model":chosen,"estimated_units":estimate,"descriptive_residual_low":max(0,estimate-envelope),"descriptive_residual_high":estimate+envelope,"historical_residual_days":len(residuals),"warning":"Inferred volume, not target-price demand. Envelope is descriptive, not a probability."}

def daily_prices(detail,snapshot):
    """Provider daily candles: exclude current partial day and duplicate dates."""
    daily=detail.get("daily") or {}
    fields=daily.get("f",[])
    if not {"d","close","hours"}.issubset(fields): return []
    out={}
    for raw in daily.get("rows",[]):
        if not isinstance(raw,list) or len(raw)!=len(fields): continue
        row=dict(zip(fields,raw)); t=row["d"]
        if type(t)!=int or t<=0 or t%DAY or t+DAY>snapshot or not positive(row["close"]): continue
        if not positive(row["hours"]) or row["hours"]>24: continue
        v={"t":t,"close":row["close"],"hours":row["hours"]}
        if t in out and out[t]!=v: raise ValueError("conflicting daily candle")
        out[t]=v
    return [out[t] for t in sorted(out)]

def evaluate_history(detail,snapshot):
    rows=hourly_rows(detail,snapshot)
    daily=daily_prices(detail,snapshot)
    coverage={"price_days":len(daily),"price_span_days":(daily[-1]["t"]-daily[0]["t"])//DAY+1 if daily else 0}
    method=detail.get("method") or {}
    since=method.get("since")
    if method.get("v")!=2 or type(since)!=int or since<=0:
        return {**coverage,"hours":len(rows),"daily_days":0,"sold":{"evaluated_days":0},"added":{"evaluated_days":0}}
    blocks=[r for r in daily_blocks(rows,since) if r["day"]<snapshot//DAY]
    return {**coverage,"hours":len(rows),"daily_days":len(blocks),"sold":forecast_test(blocks,"sold"),"added":forecast_test(blocks,"added"),"demand_forecast":next_day_forecast(blocks,"sold",snapshot),"supply_forecast":next_day_forecast(blocks,"added",snapshot)}

def quote_replay(rows,fee_bps=500,deposit=0,budget=1000000):
    """One-unit counterfactual, not a fill simulator. Compare later asks only.
    Fixed rules use prior 24 observations. No future-derived entry selection.
    Cash is tied while open; a later ask crossing target is NOT a sale.
    """
    prior=[]; position=None; probes=0; crossings=0; expired=0
    for r in sorted(rows,key=lambda x:x["t"]):
        t=r["t"]; ask=r.get("ask")
        if position:
            if t>position["expires"]:
                expired+=1; position=None
            elif t>position["t"] and positive(ask) and ask>=position["target"]:
                crossings+=1; position=None
        if position is None and positive(ask):
            window=[p for ts,p in prior if t-DAY<=ts<t]
            if len(window)>=12:
                target=math.floor(statistics.median(window))
                net=target*(10000-fee_bps)//10000
                if ask+deposit<=budget and net>ask+deposit:
                    position={"t":t,"expires":t+DAY,"target":target}
                    probes+=1
        if positive(ask): prior.append((t,ask))
        prior=[(ts,p) for ts,p in prior if ts>=t-DAY]
    return {"hypothetical_quote_entries":probes,"later_quote_crossings_not_sales":crossings,"expired_probes":expired,"open_probes":int(position is not None),"realized_profit":None}

def aggregate(reports):
    out={"items_with_hourly_history":0,"items_with_complete_daily_flow":0,"demand_evaluated_item_days":0,"supply_evaluated_item_days":0,"quote_probes":0,"quote_crossings_not_sales":0,"items_with_daily_price_history":0,"longest_price_history_span_days":0,"demand_mean3_better_items":0,"supply_mean3_better_items":0,"demand_comparable_items":0,"supply_comparable_items":0,"demand_forecastable_items":0,"supply_forecastable_items":0,"demand_walkforward_item_days":0,"supply_walkforward_item_days":0,"demand_adaptive_better_items":0,"supply_adaptive_better_items":0}
    for r in reports:
        out["items_with_hourly_history"]+=bool(r.get("hours"))
        out["items_with_daily_price_history"]+=bool(r.get("price_days"))
        out["longest_price_history_span_days"]=max(out["longest_price_history_span_days"],r.get("price_span_days",0))
        for kind,field in (("demand","sold"),("supply","added")):
            prediction=r.get(kind+"_forecast",{})
            out[kind+"_forecastable_items"]+=prediction.get("status")=="exploratory_forecast"
            out[kind+"_walkforward_item_days"]+=prediction.get("walkforward_days",0)
            if prediction.get("walkforward_days",0):
                out[kind+"_adaptive_better_items"]+=prediction["adaptive_absolute_error"]<prediction["baseline_absolute_error"]
            f=r.get(field,{})
            if f.get("evaluated_days",0):
                out[kind+"_comparable_items"]+=1
                out[kind+"_mean3_better_items"]+=f["mean3_absolute_error"]<f["baseline_absolute_error"]
        out["items_with_complete_daily_flow"]+=bool(r.get("daily_days"))
        out["demand_evaluated_item_days"]+=r.get("sold",{}).get("evaluated_days",0)
        out["supply_evaluated_item_days"]+=r.get("added",{}).get("evaluated_days",0)
        out["quote_probes"]+=r.get("replay",{}).get("hypothetical_quote_entries",0)
        out["quote_crossings_not_sales"]+=r.get("replay",{}).get("later_quote_crossings_not_sales",0)
    return out
