"""Reserve a market scan before network access. No provider data is stored here."""
import datetime, json, pathlib, time
from scan import KEY

INTERVAL=3600
FAILED_ATTEMPT_MARGIN=600

def stamp(value):
    if not isinstance(value,str): raise ValueError("Missing UTC timestamp")
    parsed=datetime.datetime.fromisoformat(value)
    if parsed.tzinfo is None: raise ValueError("Timestamp must carry timezone")
    return parsed.timestamp()

def decision(now,status=None,attempt=None):
    deadlines=[]
    if status is not None:
        if status.get("market")!=KEY: raise ValueError("Wrong status market")
        deadlines.append(stamp(status["updated_at"])+INTERVAL)
    if attempt is not None:
        if attempt.get("market")!=KEY: raise ValueError("Wrong reservation market")
        t=stamp(attempt["reserved_at"])
        # Successful publication records a time after the last overview fetch.
        published=stamp(status["updated_at"]) if status else None
        if published is None or published<t:
            deadlines.append(t+INTERVAL+FAILED_ATTEMPT_MARGIN)
    until=max(deadlines,default=0)
    return now>=until,until

def main():
    root=pathlib.Path(__file__).resolve().parent
    def read(name):
        p=root/name
        return json.loads(p.read_text()) if p.exists() else None
    now=time.time()
    allowed,until=decision(now,read("market_status.json"),read("scan_attempt.json"))
    if not allowed:
        print("skip")
        return
    record={"market":KEY,"reserved_at":datetime.datetime.fromtimestamp(now,datetime.timezone.utc).isoformat()}
    (root/"scan_attempt.json").write_text(json.dumps(record,indent=2)+"\n")
    print("scan")

if __name__=="__main__":main()
