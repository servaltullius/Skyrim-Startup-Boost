"""Audit saved runs of stock vs graphics only or combined startup. Does not launch MO2."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "startup"))
from profile_start import analyze, event, read, required
from parallel.compare import check, digest, kid_summary, load
from engine.compare import features, load_accel

GRAPHICS="AsyncShaderStartup"
ENGINE="FasterSaveAndStartupLoading"

def graphics(folder, stamps):
    t={key:datetime.fromisoformat(val) for key,val in stamps.items()}
    def find(log,pattern):
        lines=[s for s in read(folder/(log+'.log')).splitlines() if pattern in s]
        check(len(lines)==1, "missing or repeated "+pattern)
        return event(t["game"],lines[0])
    t.update(postpost=find("FasterCellLookup","Phase: kPostPostLoad"),
             d3d=find("SkyrimUpscaler","Calling original D3D11CreateDeviceAndSwapChain"),
             pbr=find("CommunityShaders","loading PBR texture set configs"),
             init3d=find("CommunityShaders","Calling original Init3D"))
    order=("game","skse_fcl","postpost","d3d","pbr","init3d","input","data","menu","loading_closed")
    check(all(t[a]<=t[b] for a,b in zip(order,order[1:])),"phase order")
    mask=list(zip(order[:6],order[1:7]))+[
        ("d3d","input"),("postpost","input"),("postpost","data"),("mo","loading_closed")]
    return {a+"_to_"+b:round((t[b]-t[a]).total_seconds(),5) for a,b in mask}


def shader_counters(log):
    check("AsyncShaderStartup 1.0.3 " in log and
          "configured (AsyncPixelShader=1, NvapiDrsPool=1, D3dCompileCache=0)" in log,
          "unexpected graphics configuration")
    ps = re.findall(r"\[AsyncPixelShader\] SUMMARY at kDataLoaded: (.+)",log)
    drs = re.findall(r"\[NvapiDrsPool\] SUMMARY at kDataLoaded: (.+)",log)
    check(len(ps)==len(drs)==1, "missing graphics summary")
    def parse(msg,keys):
        return {k:int(required(r"\b"+k+r" (\d+)\b",msg)[1]) for k in keys.split()}
    shader=parse(ps[0],"queued compiled failed syncFallback backpressure setShaderWaits syncQi")
    driver=parse(drs[0],"creates reused fallback loads hits real destroys deferred mutations openRefs")
    check(shader["queued"]>0 and shader["compiled"]==shader["queued"] and not shader["failed"],
          "async shader failure")
    check(driver["loads"]==driver["hits"]+driver["real"] and driver["real"]>0
          and not driver["mutations"],"driver counters")
    driver["real_s"]=float(required(r"real \d+ in ([\d.]+) s",drs[0])[1])
    shader["drain_s"]=float(required(r"drain ([\d.]+) s",ps[0])[1])
    return dict(pixel=shader,driver=driver)

def measure(trial,base,label):
    folder=trial/label
    result=analyze(folder)
    m=result["session"]
    check(m["label"]==label and m["variant"]==label[0] and m["profile"]==base["profile"],"session")
    check(load(folder/"control.json")==base["control"], "common controls changed")
    for file in ("plugins","modlist","loadorder"):
        check(m[file]==base["control"][file+".txt"],file+" changed")
    vfs=(base[label[0]]["usvfs_x64.dll"]["sha"] if "A" in base
         else base["control"]["usvfs_x64.dll"])
    check(m["usvfs_hash"]==vfs and "[RootBuilder] Clear complete!" in read(folder/"mo_interface.log"),
          "VFS mismatch or Root Builder cleanup missing")
    menu=result["devbench"]["menu"]
    check(menu["controlsReady"] and menu["inputReady"] and menu["main"] and menu["frame"]>0, "not ready")
    skse=[s.split(" loaded correctly (handle ")[0] for s in read(folder/"skse64.log").splitlines()
          if " loaded correctly (handle " in s]
    check(len(skse)==len(set(skse)) and skse, "bad SKSE list")
    plugins=base.get("plugins",base["B"])
    parsed={}
    for plugin,parse in ((GRAPHICS,shader_counters),(ENGINE,features)):
        expected=label.startswith("B") and (plugin+".dll" in plugins)
        path=folder/(plugin+".log")
        current=[s for s in skse if s.startswith("plugin "+plugin+".dll ")]
        check(len(current)==int(expected) and path.is_file()==expected,plugin+" deployment")
        parsed[plugin]=parse(read(path)) if expected else None
    regular=[s for s in skse if not any(s.startswith("plugin "+k+".dll ") for k in parsed)]
    la=load_accel(read(folder/"LoadAccel.log"))
    fcl=required(r"Generator: done in \d+ ms .*?files=(.*)",read(folder/"FasterCellLookup.log"))[1]
    common=dict(skse_count=len(regular),skse_order_sha=digest(regular),fcl=fcl,kid_rows=result["kid_rows"],
                kid_ini=result["kid_ini"],load_accel_calls={k:v["calls"] for k,v in la.items()})
    kid,rows=kid_summary(folder,result)
    sec=result["seconds"]
    sec.update(graphics(folder,result["timestamps"]))
    for k,v in la.items():
        sec[k+"_engine"]=v["engine_s"]
    poll=event(datetime.fromisoformat(m["game"]),required(
        r"^.*first input poll, ready.*$",read(folder/"SPSControls.log"))[0])
    close=datetime.fromisoformat(result["timestamps"]["loading_closed"])
    sec["mo_to_ready"]=round((max(poll,close)-datetime.fromisoformat(m["mo"])).total_seconds(),5)
    check(abs(sec["mo_to_menu"]-sec["mo_to_game"]-sec["game_to_input"]-
              sec["input_to_data"]-sec["data_to_menu"])<.003, "time sum")
    return dict(label=label,variant=label[0],seconds=sec,timestamps=result["timestamps"],common=common,
                loaded=len(skse),usvfs=m["usvfs"],modules=parsed,load_accel=la,kid=kid,entries=rows,
                system_cpu=result["system_cpu"],menu=dict(controls=menu["controlsReady"],main=menu["main"],
                message_box=menu["messageBoxOpen"],frame=menu["frame"],poll=poll.isoformat()))

def report(trial):
    base=load(trial/"before.json")
    runs=[measure(trial,base,label) for label in ("A1","B1","B2","A2")]
    check(all(r["common"]==runs[0]["common"] for r in runs),"SKSE order, call counts or inputs changed")
    for a,b in zip(runs,runs[1:]):
        check(a["timestamps"]["loading_closed"]<b["timestamps"]["mo"],"overlap")
    historical={p.stem:load(p)["kid_totals_sha256"] for p in (ROOT/"verification/startup").glob("stock*.json")}
    ref=runs[0]["entries"]
    for r in runs:
        rows=r.pop("entries")
        r["kid"].update(removed_vs_first=[list(v) for v in sorted((ref-rows).elements())],
                        added_vs_first=[list(v) for v in sorted((rows-ref).elements())],
                        previous_matches=sorted(k for k,v in historical.items() if v==r["kid"]["sha256"]))
    keys=sorted(set.intersection(*(set(r["seconds"]) for r in runs)))
    comparison={}
    for k in keys:
        a,b,c,d=(r["seconds"][k] for r in runs)
        before,after=mean((a,d)),mean((b,c))
        comparison[k]=dict(original_s=round(before,5),trial_s=round(after,5),saved_s=round(before-after,5),
                           saved_pct=round(100*(before-after)/before,2) if before else None,
                           paired_savings_s=[round(a-b,4),round(d-c,4)])
    final=load(trial/"verified.json")
    plugins=base.get("plugins",base["B"])
    check(final["lease_released"] and final["rootbuilder"] and not final["running"],"missing cleanup")
    check(final["control"]==base["control"] and final["test_files_absent"]==
          len(plugins)+sum(name.endswith(".dll") for name in plugins),"restore failed")
    for filename,h in plugins.items():
        check(sha256((trial/"held"/filename).read_bytes()).hexdigest().upper()==h,"changed "+filename)
    vfs={}
    if "A" in base:
        for f in base["A"]:
            for key,folder in (("A","backup"),("B","candidate")):
                h=sha256((trial/folder/f).read_bytes()).hexdigest().upper()
                check(h==base[key][f]["sha"],"changed VFS package")
                vfs.setdefault(key,{})[f]=h
    return dict(profile=base["profile"],plugins=plugins,vfs=vfs,runs=runs,
                comparison=comparison,restoration=final)

if __name__=="__main__":
    for trial,output in (("asyncTrial","async"),("comboTrial","combo")):
        path=ROOT/".local"/trial
        if not (path/"verified.json").is_file():
            continue
        data=report(path)
        out=ROOT/"verification"/output
        out.mkdir(exist_ok=True)
        (out/"comparison.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        print(trial)
        for k in ("mo_to_game","game_to_input","postpost_to_input","d3d_to_input","input_to_data",
                  "postpost_to_data","data_to_menu","mo_to_menu","mo_to_ready"):
            print(k,data["comparison"][k])
