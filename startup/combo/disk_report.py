"""Review cumulative drive and process counters from a launch series."""
from datetime import datetime
from pathlib import Path
import argparse
import csv
import json
import sys

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def compare_samples(rows, result):
    meta=result["session"]
    times={k:datetime.fromisoformat(v).timestamp() for k,v in result["timestamps"].items()}
    def sec(row):
        return datetime.fromisoformat(row["when"]).timestamp()
    disk=[r for r in rows if not r["pid"]]
    def sample_at(t):
        r=min(disk,key=lambda x:abs(sec(x)-t))
        if abs(sec(r)-t)>1.55:
            raise ValueError("sampling gap")
        return r
    def delta(a,b,field):
        before,after=int(a[field]),int(b[field])
        if after<before:
            raise ValueError("cumulative counter reversed")
        return after-before
    def physical(x,y):
        a,b=sample_at(times[x]),sample_at(times[y])
        if a["disk"]!=b["disk"]:
            raise ValueError("unrelated drives")
        return dict(read_mib=round(delta(a,b,"read_bytes")/2**20,2),
                    write_mib=round(delta(a,b,"write_bytes")/2**20,2),
                    reads=delta(a,b,"reads"),writes=delta(a,b,"writes"),
                    begin_error_sec=round(sec(a)-times[x],3),end_error_sec=round(sec(b)-times[y],3))
    groups={}
    for start in ("mo","game"):
        proc=[r for r in rows if r["pid"]==str(meta[start+"_pid"])
              and abs(float(r["started"])-times[start])<.01
              and times[start]<=sec(r)<=times["loading_closed"]+1]
        if not proc or abs(sec(proc[-1])-times["loading_closed"])>1.55:
            raise ValueError("missing process sample")
        row=proc[-1]
        groups[start]=dict(requests=int(row["requests"]),read_mib=round(int(row["bytes"])/2**20,2),
                           peak_sampled_rss_mib=round(max(int(r["rss"]) for r in proc)/2**20,2),
                           cpu_sec=float(row["cpu"]),end_error_sec=round(sec(row)-times["loading_closed"],3))
    segments=[("mo","game"),("game","input"),("input","data"),("data","loading_closed"),
              ("game","loading_closed"),("mo","loading_closed")]
    return dict(drive={a+"_to_"+b:physical(a,b) for a,b in segments},process=groups)

def report(folder):
    with (folder/"drives.csv").open(encoding="utf-8",newline="") as f:
        samples=list(csv.DictReader(f))
    return {r.parent.name:compare_samples(samples,read(r)) for r in sorted(folder.glob("*/result.json"))}

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("-o","--output",type=Path)
    arg=parser.parse_args()
    data=report(arg.folder)
    if arg.output:
        arg.output.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    for name,row in data.items():
        print(name,[(k,i["read_mib"],i["write_mib"]) for k,i in row["drive"].items()],
              [(k,i["read_mib"]) for k,i in row["process"].items()])
