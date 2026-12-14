"""Validate accelerated SVG work, including each mode and current process."""
from pathlib import Path
import sys
import re

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"startup"))
from combo.boost import check_runs,combined_run
from combo.compare import check,read,load
from combo.full import verify_restore,delivery,save_json
from combo.disk_report import report as disk_report
from resolve.verify import counters,extract,compare_spells


def inspect(text, pid, loader, mode, save=False):
    def fields(message):
        rows=re.findall(r"\b"+message+r" ([^\r\n]+)",text)
        check(len(rows)==1,message+" count")
        return rows[0].split()
    check(mode in ("off","audit","fast"),"bad mode")
    if mode=="off":
        check("StartupPixels idle:" in text and "PIX1 " not in text and "PIXEND1 " not in text,"unexpected activation")
        return dict(mode=mode)
    check(fields("PIX1")==[str(pid),str(loader),"true" if mode=="audit" else "false"],"session")
    check(fields("PIXEND1")==["false","0"],"disabled path or other thread")
    result=dict(mode=mode)
    for k,id in (("image","PIXIMAGE1"),("line","PIXLINE1")):
        names="calls pixels compared fast failed mismatch skip ns".split()
        a=dict(zip(names,map(int,fields(id)),strict=True))
        check(a["calls"]>0 and a["pixels"]>=a["calls"] and a["compared"]>0 and a["ns"]>0,"no samples")
        check(not a["mismatch"] and not a["failed"] and a["compared"]+a["fast"]==a["calls"],"pixel delta")
        check(a["fast"]>0 if mode=="fast" else a["fast"]==0,"wrong pixel mode")
        result[k]=a
    if save:
        check(fields("PIXSAVE1")==["false",str(result["image"]["fast"]),str(result["line"]["fast"])],"late processing")
    return result

def check_one(t,tag,mode):
    row=combined_run(t,tag,filling=tag=="B1",modules=("SkyrimSpellAudit.dll","SkyrimStartupForms.dll","SkyrimStartupPixels.dll"))
    d=t/tag
    meta=load(d/"arrival.json")
    args=meta["pid"],meta["tid"]
    row["resolver"]=counters(read(d/"SkyrimStartupForms.log"),*args,"fast","save" in row)
    row["pixels"]=inspect(read(d/"SkyrimStartupPixels.log"),*args,mode,"save" in row)
    row["spells"]=compare_spells(extract(ROOT/".local/resolveTrial/B2"),extract(d))
    dispatch=delivery(d)
    w=[p for p in dispatch["rows"] if p["plugin"].lower()=="wheeler.dll"]
    check(len(w)==1 and w[0]["observed_ms"]>0 and not w[0]["same_read"],"missing renderer interval")
    row["seconds"]["wheeler"]=w[0]["observed_ms"]/1000
    row["seconds"]["wheeler_cpu"]=w[0]["cpu_ms"]/1000
    return row

def report(t):
    modes=("audit","off","fast","fast","off")
    rows=[check_one(t,"B"+str(i+1),mode) for i,mode in enumerate(modes)]
    check_runs(rows,load(ROOT/"verification/resolve/comparison.json")["runs"][2])
    check("navigation" in rows[3] and "save" in rows[3],"no live check")
    for r in rows[2:4]:
        for section in ("image","line"):
            for k in ("calls","pixels","skip"):
                check(r["pixels"][section][k]==rows[0]["pixels"][section][k],"image count drift")
    comparison={}
    for k in ("mo_to_game","game_to_input","input_to_data","data_to_menu","mo_to_menu","mo_to_ready",
              "wheeler","wheeler_cpu"):
        a,b,c,d=(r["seconds"][k] for r in rows[1:])
        comparison[k]=dict(before=round((a+d)/2,6),after=round((b+c)/2,6),
                           saved=round((a+d-b-c)/2,6),pairs=[round(a-b,6),round(d-c,6)])
    files=load(t/"before.json")
    return dict(runs=rows,comparison=comparison,restoration=verify_restore(t),plugins=files["plugins"],
                vfs={k:v["sha"] for k,v in files["B"].items()})

if __name__=="__main__":
    t=ROOT/".local/pixelsTrial"
    out=ROOT/"verification/pixels"
    r=report(t)
    save_json(out/"comparison.json",r)
    save_json(out/"dispatch.json",dict(runs=[delivery(t/row["label"]) for row in r["runs"]]))
    save_json(out/"drives.json",disk_report(t))
    print(r["comparison"]["mo_to_menu"],r["comparison"]["wheeler"])
