"""Read-only operational diagnosis. Never fetches market data or triggers workflows."""
import datetime
import json
from pathlib import Path
from scan_guard import decision, stamp

REQUIRED=("market_status","opportunities","depth_report")
RESEARCH=("recipe_status","history_status","paper_status","strategy_status","forward_status","health_report")
MARKET="eu-2-110"

def diagnose(now, reports, attempt=None):
    status=reports.get("market_status")
    missing=[name for name in REQUIRED+RESEARCH if not isinstance(reports.get(name),dict)]
    output={"market":MARKET,"missing_reports":missing,"mismatched_reports":[],"issues":[]}
    if not isinstance(status,dict):
        output.update(state="no_market_status",eligible_by_cooldown=False)
        return output
    try:
        allowed,until=decision(now,status,attempt)
        age=now-stamp(status["updated_at"])
        source=status["snapshot_ms"]
        if type(source)!=int or source<=0: raise ValueError("Invalid snapshot")
    except (ValueError,TypeError,KeyError,OverflowError) as exc:
        output.update(state="invalid_guard_state",eligible_by_cooldown=False)
        output["issues"].append(str(exc))
        return output
    output.update(last_fetch_age_seconds=round(age),source_age_seconds=round(now-source/1000),
                  eligible_by_cooldown=allowed,next_eligible_utc=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat())
    for name in REQUIRED+RESEARCH:
        r=reports.get(name)
        if isinstance(r,dict) and (r.get("market")!=MARKET or r.get("snapshot_ms")!=source):
            output["mismatched_reports"].append(name)
    if status.get("status")!="ok": output["issues"].append("market scan not successful")
    if age<0 or source/1000>now: output["issues"].append("future timestamp")
    if now-source/1000>5400: output["issues"].append("source snapshot older than 90 minutes")
    if age>=3600: output["issues"].append("last successful fetch at least one hour old")
    if not isinstance(reports.get("health_report"),dict) or reports["health_report"].get("status")!="ok": output["issues"].append("health report not ok")
    output["state"]="degraded" if output["issues"] or missing or output["mismatched_reports"] else "reports_current"
    output["warning"]="Cooldown eligibility is not proof that no workflow is running. Check GitHub run state before triggering."
    return output

def main():
    root=Path(__file__).resolve().parent
    def load(name):
        p=root/(name+".json")
        return json.loads(p.read_text()) if p.exists() else None
    now=datetime.datetime.now(datetime.timezone.utc).timestamp()
    try:
        result=diagnose(now,{n:load(n) for n in REQUIRED+RESEARCH},load("scan_attempt"))
    except (OSError,ValueError,TypeError) as exc:
        result={"state":"invalid_local_reports","eligible_by_cooldown":False,"issues":[str(exc)]}
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    main()
