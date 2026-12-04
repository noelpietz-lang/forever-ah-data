"""Exploratory historical strategy comparison, not live strategy proof.
Only the currently screened sample is represented; survivor selection is not removed.
"""
from history_engine import DAY,HOUR
from paper_engine import replay_portfolio

def compare(inputs,snapshot,budget=1000000):
    split=snapshot-3*DAY
    start=snapshot-6*DAY
    eligible={}
    for iid,d in inputs.items():
        rows=sorted(d["rows"],key=lambda r:r["t"])
        if not rows or rows[0]["t"]>start or rows[-1]["t"]<snapshot-HOUR: continue
        train_hours={r["t"]//HOUR for r in rows if start<=r["t"]<split}
        test_hours={r["t"]//HOUR for r in rows if split<=r["t"]<=snapshot}
        if len(train_hours)<48 or len(test_hours)<48: continue
        # The API's trade sample has a cap. Do not compare earlier periods
        # if the oldest retained event is newer than training start.
        trades=d["trades"]
        if d.get("trades_truncated") and (not trades or min(r[0] for r in trades)>start): continue
        eligible[iid]={"rows":rows,"trades":trades}
    if not eligible:return {"status":"insufficient_coverage","eligible_items":0,"training_start_ms":start,"holdout_start_ms":split}
    train={i:{"rows":[r for r in d["rows"] if r["t"]<split],"trades":[r for r in d["trades"] if r[0]<split]} for i,d in eligible.items()}
    test={i:{"rows":[r for r in d["rows"] if split-DAY<=r["t"]<=snapshot],"trades":[r for r in d["trades"] if split<=r[0]<=snapshot]} for i,d in eligible.items()}
    comparisons=[]
    for queue in (1,10):
        for deposit in (0,100):
            settings={"budget":budget,"queue_units":queue,"deposit":deposit}
            train_scores={}
            for discount in (1000,2000,3000):
                train_scores[discount]=replay_portfolio(train,**settings,discount_bps=discount,start_at=start)
            # Favor cash retained after training, with modeled net closed
            # profit only as tie-breaker. Holdout never enters selection.
            winner=max(train_scores,key=lambda k:(train_scores[k]["ending_cash"],train_scores[k]["modeled_closed_profit"]-train_scores[k]["modeled_lost_deposits"],-k))
            held=replay_portfolio(test,**settings,discount_bps=winner,start_at=split)
            baseline=replay_portfolio(test,**settings,discount_bps=2000,start_at=split)
            comparisons.append({"selected_discount_bps":winner,"train":train_scores[winner],"holdout":held,"fixed_20pct_holdout":baseline})
    return {"status":"exploratory_holdout","eligible_items":len(eligible),"training_start_ms":start,"holdout_start_ms":split,"comparisons":comparisons,"warning":"Ex-post item selection, modeled fills and assumed fees/queue/deposit, incomplete observations. Independent cash per run. No actual profit or live strategy approval."}
