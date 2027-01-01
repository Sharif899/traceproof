"""Score format generator cases by family. Synthetic tuning data only."""
from __future__ import annotations
import argparse, json
from collections import Counter, defaultdict
from pathlib import Path
from traceproof.loader import run_from_data
from traceproof.verdict import judge

def score(cases_path: str, labels_path: str) -> dict:
    cases=[json.loads(line) for line in Path(cases_path).read_text().splitlines() if line.strip()]
    raw=json.loads(Path(labels_path).read_text())
    labels=list(raw.values()) if isinstance(raw,dict) else raw
    total=Counter(); by=defaultdict(Counter)
    for case,label in zip(cases,labels):
        verdict=judge(run_from_data(case)); expected=label["expected_status"]; step=label["expected_first_broken_step"]
        exact=verdict.status==expected and (expected!="failure" or verdict.first_broken_step==step)
        total["n"]+=1; total["exact"]+=exact
        if expected=="clean":
            total["healthy"]+=1; total["healthy_clean"]+=verdict.status=="clean"
            total["healthy_uncertain"]+=verdict.status=="uncertain"; total["healthy_false_alarms"]+=verdict.status=="failure"
        else:
            total["failure"]+=1; total["failure_exact"]+=exact
            total["failure_uncertain"]+=verdict.status=="uncertain"; total["failure_clean"]+=verdict.status=="clean"
            total["failure_wrong_step"]+=verdict.status=="failure" and not exact
        for name,key in label.get("family",{}).items():
            row=by[(name,key)]; row["n"]+=1; row["exact"]+=exact
            if expected=="clean":
                row["healthy_n"]+=1; row["healthy_false_alarms"]+=verdict.status=="failure"
                row["healthy_clean"]+=verdict.status=="clean"; row["healthy_uncertain"]+=verdict.status=="uncertain"
    families={}
    for (name,key),row in sorted(by.items()):
        families.setdefault(name,{})[key]=dict(row)
    return {"dataset":"format generator synthetic tuning, healthy twins","total":dict(total),"by_family":families}

def main() -> int:
    parser=argparse.ArgumentParser(); parser.add_argument("cases"); parser.add_argument("labels"); args=parser.parse_args()
    print(json.dumps(score(args.cases,args.labels),indent=2,sort_keys=True)); return 0
if __name__=="__main__": raise SystemExit(main())
