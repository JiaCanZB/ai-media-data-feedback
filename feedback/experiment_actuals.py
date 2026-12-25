"""Import a synthetic post-publication observation, bound to its receipt."""
from __future__ import annotations
import argparse,json,hashlib,re
from datetime import datetime,timedelta
from pathlib import Path
from .pipeline import artifact,small_read,fields,digest,canonical
METRICS=("views","likes","saves","comments","shares","follows")
def check(ok):
    if not ok:raise ValueError("invalid observation")
def date(x):
    check(type(x) is str and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ",x))
    return datetime.fromisoformat(x.replace("Z","+00:00"))
def unique(items):
    obj=dict(items);check(len(obj)==len(items));return obj
def run(receipt,source,out):
    raw=small_read(receipt)
    check(receipt.name=="06-publication-receipt.md")
    txt=raw.decode();mark="\n```json\n";end="\n```\n"
    check(txt.count(mark)==1 and txt.endswith(end))
    doc=json.loads(txt.split(mark,1)[1][:-len(end)],object_pairs_hook=unique)
    fields(doc,"schema project revision kind data")
    check(doc["schema"]==1 and doc["kind"]=="06-publication-receipt"
          and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",doc["project"])
          and re.fullmatch(r"[a-f0-9]{64}",doc["revision"]))
    rd=doc["data"];fields(rd,"prediction scope content family draft_sha256 published simulated real_publish")
    check(rd["simulated"] is True and rd["real_publish"] is False)
    fields(rd["scope"],"platform account format cohort")
    check(re.fullmatch(r"acct-[a-f0-9]{40}",rd["scope"]["account"]) and rd["scope"]["platform"] in
          ("douyin","kuaishou","xiaohongshu","x","facebook","tiktok"))
    for k in ("content","family","draft_sha256"):check(re.fullmatch(r"[a-f0-9]{64}",rd[k]))
    fields(rd["prediction"],"file sha256");check(rd["prediction"]["file"]=="04-prediction.md" and re.fullmatch(r"[a-f0-9]{64}",rd["prediction"]["sha256"]))
    data=json.loads(small_read(source),object_pairs_hook=unique)
    fields(data,"source receipt scope content window observed metrics")
    receipt_ref={"file":receipt.name,"sha256":digest(raw)}
    check(data["source"]=="synthetic" and data["receipt"]==receipt_ref and data["scope"]==rd["scope"] and data["content"]==rd["content"])
    w=data["window"]
    check(type(w) is int and w in (24,72,168) and date(data["observed"])==date(rd["published"])+timedelta(hours=w))
    fields(data["metrics"]," ".join(METRICS))
    for item in data["metrics"].values():
        fields(item,"value missing_reason")
        v=item["value"];reason=item["missing_reason"]
        check((type(v) is int and 0<=v<=10**12 and reason is None) or (v is None and reason in ("unavailable","pending","not_supported")))
    body={"receipt":receipt_ref,"prediction":rd["prediction"],"scope":rd["scope"],"content":rd["content"],
          "window":w,"observed":data["observed"],"metrics":data["metrics"],"simulated":True}
    revision=digest(canonical(body).encode())
    root=out/doc["project"]/doc["revision"]/rd["content"]/str(w)/revision
    root.mkdir(parents=True,exist_ok=True)
    result=artifact(root,"07-actuals",doc["project"],doc["revision"],body,"合成观察。缺值不等于零，不含账号原始信息。")
    return {"directory":str(root),"actuals":result,"status":"synthetic_observation"}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("receipt","source","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    try: print(json.dumps(run(a.receipt,a.source,a.out),ensure_ascii=False))
    except (ValueError,TypeError,KeyError,OSError,OverflowError):p.exit(2,"observation rejected\n")
if __name__=="__main__":main()
