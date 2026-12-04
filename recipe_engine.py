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
    missing_output=0
    missing_material=0
    missing_both=0
    missing_material_ids=set()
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
            unavailable=set()
            for rid,n in combined.items():
                options=[p for p in (prices.get(rid),vendor.get(str(rid))) if positive(p)]
                if not options:
                    unavailable.add(rid)
                    continue
                cost+=min(options)*n
            ask=prices.get(product)
            if unavailable or not positive(ask):
                missing+=1
                missing_material+=bool(unavailable)
                missing_output+=not positive(ask)
                missing_both+=bool(unavailable) and not positive(ask)
                missing_material_ids.update(unavailable)
                continue
            rows.append({"recipe_id":recipe["id"],"product_id":product,"profession":recipe.get("prof"),"cost_at_minimum_quotes":cost,"output_qty":qty,"theoretical_margin_before_deposits":ask*qty*.95-cost})
        except (KeyError,TypeError,ValueError):
            invalid+=1
    return {"recipes_seen":len(data["recipes"]),"recipes_priced":len(rows),"missing_prices":missing,"missing_output_price_recipes":missing_output,"missing_material_price_recipes":missing_material,"missing_both_price_recipes":missing_both,"distinct_missing_material_ids":len(missing_material_ids),"invalid_recipes":invalid,"non_item_recipes":non_item,"material_ids":len(dependencies),"positive_theoretical_margins":sum(r["theoretical_margin_before_deposits"]>0 for r in rows)},rows,dependencies

def load_recipes_with_metadata():
    # Keep fetch timestamp in the envelope: restored cache mtimes are unreliable.
    path=pathlib.Path(os.environ.get("AH_RECIPE_CACHE","/tmp/forever-recipes.json"))
    now=time.time()
    if path.exists():
        try:
            envelope=json.loads(path.read_text())
            data=envelope["data"]
            if 0<=now-envelope["fetched_at"]<7*86400 and isinstance(data.get("recipes"),list) and data["recipes"] and isinstance(data.get("vendor"),dict):
                return data,{"recipe_data_source":"cache","recipe_fetched_at_unix_s":envelope["fetched_at"]}
        except (OSError,ValueError,TypeError,KeyError): pass
    data=get("/api/recipes")
    if not isinstance(data.get("recipes"),list) or not data["recipes"] or not isinstance(data.get("vendor"),dict): raise ValueError("Invalid recipe API response")
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"fetched_at":now,"data":data}))
    tmp.replace(path)
    return data,{"recipe_data_source":"api","recipe_fetched_at_unix_s":now}

def load_recipes():
    return load_recipes_with_metadata()[0]

def material_signals(market,data,priced_rows):
    """Structural exposure, not a forecast of crafting or sales.
    Alternative recipes for the same product are counted once per material.
    Observed output turnover may include resale and non-crafted supply.
    """
    quotes={i["id"]:dict(zip(market["f"],i["o"])) for i in market["items"]}
    profitable={r["recipe_id"] for r in priced_rows if r["theoretical_margin_before_deposits"]>0}
    exposure={}
    for recipe in data["recipes"]:
        if recipe.get("id") not in profitable: continue
        product=recipe.get("item")
        qty=recipe.get("qty")
        vol=quotes.get(product,{}).get("vol24")
        if not positive(qty) or not positive(vol): continue
        combined=Counter()
        for rid,n in recipe["r"]: combined[rid]+=n
        for rid,n in combined.items():
            if rid==product: continue
            key=(rid,product)
            exposure[key]=max(exposure.get(key,0),vol*n/qty)
    result={}
    for (rid,product),amount in exposure.items():
        row=result.setdefault(rid,{"output_turnover_exposure":0,"active_products":0})
        row["output_turnover_exposure"]+=amount
        row["active_products"]+=1
    for rid,row in result.items():
        q=quotes.get(rid,{})
        row["observed_material_turnover"]=q.get("vol24")
        row["observed_material_additions"]=q.get("added24")
        row["vendor_alternative"]=positive(data["vendor"].get(str(rid)))
        # Missing additions are unknown, not zero. Never infer a shortage from this ratio.
        a=q.get("added24")
        row["turnover_to_additions"]=q["vol24"]/a if positive(a) and isinstance(q.get("vol24"),(int,float)) and q["vol24"]>=0 else None
    return result
