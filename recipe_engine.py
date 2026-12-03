"""Recipe discovery using documented TK /api/recipes schema.
No raw recipe or price data published by this module.
"""
import json, os, pathlib, time, datetime
from collections import Counter
from scan import get, positive

def evaluate(market, data):
    if not isinstance(data.get("recipes"),list) or not data["recipes"]:
        raise ValueError("Missing recipes")
    if not isinstance(data.get("vendor"),dict):
        raise ValueError("Missing vendor mapping")
    prices={i["id"]:dict(zip(market["f"],i["o"])).get("ask") for i in market["items"]}
    vendor=data["vendor"]
    dependencies=Counter()
    rows=[]
    missing=0
    invalid=0
    non_item=0
    for recipe in data["recipes"]:
        try:
            product=recipe["item"]
            qty=recipe["qty"]
            reagents=recipe["r"]
            if not isinstance(reagents,list) or not reagents or any(len(r)!=2 or not positive(r[0]) or not positive(r[1]) for r in reagents):
                raise ValueError("invalid reagents")
            combined=Counter()
            for rid,n in reagents: combined[rid]+=n
            dependencies.update(combined.keys())
            if not positive(product) or not positive(qty):
                non_item+=1
                continue
            cost=0
            for rid,n in combined.items():
                options=[p for p in (prices.get(rid),vendor.get(str(rid))) if positive(p)]
                if not options: break
                cost+=min(options)*n
            else:
                ask=prices.get(product)
                if positive(ask):
                    rows.append({"recipe_id":recipe["id"],"product_id":product,"profession":recipe.get("prof"),"cost_at_minimum_quotes":cost,"output_qty":qty,"theoretical_margin_before_deposits":ask*qty*.95-cost})
                    continue
            missing+=1
        except (KeyError,TypeError,ValueError):
            invalid+=1
    return {"recipes_seen":len(data["recipes"]),"recipes_priced":len(rows),"missing_prices":missing,"invalid_recipes":invalid,"non_item_recipes":non_item,"material_ids":len(dependencies),"positive_theoretical_margins":sum(r["theoretical_margin_before_deposits"]>0 for r in rows)},rows,dependencies

def load_recipes():
    # Keep fetch timestamp in the envelope: restored cache mtimes are unreliable.
    path=pathlib.Path(os.environ.get("AH_RECIPE_CACHE","/tmp/forever-recipes.json"))
    now=time.time()
    if path.exists():
        try:
            envelope=json.loads(path.read_text())
            data=envelope["data"]
            if 0<=now-envelope["fetched_at"]<7*86400 and isinstance(data.get("recipes"),list) and data["recipes"] and isinstance(data.get("vendor"),dict):
                return data
        except (OSError,ValueError,TypeError,KeyError): pass
    data=get("/api/recipes")
    if not isinstance(data.get("recipes"),list) or not data["recipes"] or not isinstance(data.get("vendor"),dict): raise ValueError("Invalid recipe API response")
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"fetched_at":now,"data":data}))
    tmp.replace(path)
    return data
