"""No real trades. Simulations conditional on quote access and modeled queue fills."""
from collections import defaultdict
import math, statistics
from history_engine import HOUR, DAY, positive

def replay_portfolio(inputs,budget=1000000,fee_bps=500,deposit=0,queue_units=1,discount_bps=2000,start_at=None):
    """inputs: item id -> hourly rows and provider-confirmed trade rows.
    One unit per position; no purchases based on future observations.
    A confirmed market trade may support a hypothetical fill, never prove ours.
    Expired holdings stay locked at acquisition cost, deposit is lost.
    Selection of items from the current screener causes survivorship bias.
    """
    if any(type(x)!=int for x in (budget,fee_bps,deposit,queue_units,discount_bps)) or not (budget>=0 and 0<=fee_bps<10000 and deposit>=0 and queue_units>=1 and 0<=discount_bps<10000):
        raise ValueError("Invalid simulation assumptions")
    events=defaultdict(list)
    for iid,d in inputs.items():
        seen=set()
        for r in d["rows"]:
            t=r["t"]
            if t in seen: raise ValueError("Duplicate quote timestamp")
            seen.add(t)
            events[t].append((1,iid,r))
        trade_seen=set()
        for r in d["trades"]:
            if len(r)!=4: continue
            t,p,q,sure=r
            if type(t)!=int or not positive(p) or not positive(q) or not positive(sure) or sure>q: continue
            key=tuple(r)
            if key in trade_seen: continue
            trade_seen.add(key)
            events[t].append((0,iid,r))
    cash=budget; positions={}; hist=defaultdict(list)
    entries=sales=expired=net_profit=lost_deposits=0
    for t,group in sorted(events.items()):
        for pos in positions.values():
            if not pos["expired"] and t>pos["expires"]:
                pos["expired"]=True
                expired+=1;lost_deposits+=deposit
        for kind,iid,r in sorted(group,key=lambda e:(e[0],e[1])):
            pos=positions.get(iid)
            if kind==0:
                if not pos or pos["expired"] or t<=pos["entry_t"]: continue
                _,p,_,sure=r
                if p>=pos["target"] and sure>=queue_units:
                    proceeds=pos["target"]*(10000-fee_bps)//10000
                    cash+=proceeds+deposit
                    net_profit+=proceeds-pos["cost"]
                    sales+=1
                    del positions[iid]
                continue
            ask=r.get("ask")
            window=[(ts,p) for ts,p in hist[iid] if t-DAY<=ts<t]
            hist[iid]=window
            if (start_at is None or t>=start_at) and iid not in positions and positive(ask) and type(ask)==int and len(window)>=12:
                target=math.floor(statistics.median(p for _,p in window))
                if (ask*10000<=target*(10000-discount_bps) and target*(10000-fee_bps)//10000>ask+deposit and cash>=ask+deposit):
                    cash-=ask+deposit
                    positions[iid]={"entry_t":t,"expires":t+DAY,"cost":ask,"target":target,"expired":False}
                    entries+=1
            if positive(ask): hist[iid].append((t,ask))
    locked=sum(p["cost"] for p in positions.values())
    held_deposits=sum(deposit for p in positions.values() if not p["expired"])
    assert cash+locked+held_deposits==budget+net_profit-lost_deposits
    return {"start_cash":budget,"ending_cash":cash,"unsold_inventory_cost":locked,"held_deposits":held_deposits,"modeled_entries":entries,"modeled_sales":sales,"expired_positions":expired,"open_positions":len(positions),"modeled_closed_profit":net_profit,"modeled_lost_deposits":lost_deposits,"actual_profit":None,"assumptions":{"fee_bps":fee_bps,"deposit_per_unit":deposit,"queue_units":queue_units,"entry_discount_bps":discount_bps,"unit_per_entry":1}}

def copper_string(n):
    if type(n)!=int or n<=0: raise ValueError("Positive integer copper required")
    g,rest=divmod(n,10000);s,c=divmod(rest,100)
    return "".join(str(v)+u for v,u in ((g,"g"),(s,"s"),(c,"c")) if v)

def manual_tsm(unit_cost,target,budget,quantity,deposit_loss,profit_goal=0,fee_bps=500):
    """User-supplied costs and budgets only. No imports or automatic execution."""
    if any(type(x)!=int for x in (unit_cost,target,budget,quantity,deposit_loss,profit_goal,fee_bps)) or min(unit_cost,target,quantity)<=0 or min(budget,deposit_loss,profit_goal)<0 or not 0<=fee_bps<10000: raise ValueError("Invalid inputs")
    fee_factor=10000-fee_bps
    maxbuy=min(target*fee_factor//10000-deposit_loss-profit_goal, budget//quantity-deposit_loss)
    minpost=((unit_cost+deposit_loss+profit_goal)*10000+fee_factor-1)//fee_factor
    if maxbuy<unit_cost or minpost>target or quantity*(unit_cost+deposit_loss)>budget:
        return {"status":"not_affordable_or_unprofitable"}
    return {"status":"manual_parameters_only","shopping_max":copper_string(maxbuy),"auctioning_min":copper_string(minpost),"auctioning_normal":copper_string(target),"auctioning_max":copper_string(target),"max_quantity_for_scenario":quantity,"below_min":"do_not_post","above_max":"do_not_post","stack_size":None,"warning":"Check actual fees, deposit cash, competition and installed TSM version manually."}
