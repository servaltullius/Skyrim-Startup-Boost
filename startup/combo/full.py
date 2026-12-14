"""Recheck full-suite launches against prior recordings. Reads archived data only."""
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean
import re
import sys
import json
from hashlib import sha256

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace')]
from combo.compare import measure, load, read, required, check, digest, ENGINE
from combo.disk_report import report as disk_report
from ini_compare import parse,fingerprint
from batch.report import animation
from perf.compare import discovery
from shaders.compare import client
from dispatch.analyze import intervals, cpu_windows

def delivery(d):
    m=load(d/'session.json')
    events=load(d/'arrival.json')
    rows=intervals((d/'skse64.log').read_bytes(),events,m['game_pid'])
    check(f"thread {events['tid']}, worldspace" in read(d/'LoadAccel.log'),"loader mismatch")
    return dict(label=d.name,count=len(rows),elapsed=sum(r['observed_ms'] for r in rows)/1000,
           cpu_s=sum(r['cpu_ms'] for r in rows)/1000,rows=rows)
def check_nav(p):
    nav=load(p/"navigation.json")
    m=load(p/"session.json")
    check(len(nav)==2 and all(t["status"] and t["ready"] and t["completed"]>0 and not t["held"] and t["pid"]==m["game_pid"] for t in nav),"bad navigation")
    check([(t['key'],t['before'],t['after']) for t in nav]==[('down',0,1),('up',1,0)],'unexpected menu selection')
    return dict(session=p.name,selection=[0,1,0],held=[],pid_match=True)

def fingerprint_file(p):
    return sha256(p.read_bytes()).hexdigest().upper()

def names(folder):
    return [s.split(" loaded correctly (handle ")[0] for s in read(folder/"skse64.log").splitlines()
            if " loaded correctly (handle " in s]

def module_check(folder,base,added):
    original=names(base)
    current=names(folder)
    # Plugin names can contain spaces.
    def name(s):
        return required(r"(?i)^plugin (.+?\.dll) ",s)[1]
    extra=[name(s) for s in current if name(s) in added]
    regular=[s for s in current if name(s) not in added]
    check(set(extra)==added and len(extra)==len(added),"missing extra DLLs")
    check(list(map(name,original))==list(map(name,regular)),"changed existing SKSE load order")
    changed=[name(t) for s,t in zip(original,regular) if s!=t]
    check(set(changed)<={"po3_KeywordItemDistributor.dll","CompassNavigationOverhaul.dll",
                          "OpenAnimationReplacer.dll"},"unexpected different version")
    return dict(existing=len(original),added=extra,changed_version_labels=changed)

def suite(trial,label,ref,previous,profile=False,fill=False,*,extra_modules=(),audit_shaders=False,
          expected_vfs=None):
    d=trial/label
    rec=load(d/"result.json")
    m=rec["session"]
    base=load(trial/"before.json")
    if expected_vfs is not None:
        # Paired local compiler comparisons supply the pinned hash for each tag.
        check(label.startswith('B') and len(expected_vfs)==64 and
              all(x in '0123456789ABCDEF' for x in expected_vfs),'invalid VFS expectation')
        base['B']['usvfs_x64.dll']['sha']=expected_vfs
    row=measure(trial,base,label)
    row.pop("entries")
    extra={"AsyncShaderStartup.dll","FasterSaveAndStartupLoading.dll","SkyrimLoadTrace.dll","SkyrimStartupShaders.dll"}
    if profile:
        extra.add("SkyrimStartupProfile.dll")
    extra.update(extra_modules)
    row["order"]=module_check(d,previous,extra)
    ini=parse(read(d/"SkyrimLoadTrace.log"),m["game_pid"])
    row["ini"]=dict(skipped=sum(i["skipped"] for i in ini),calls=sum(i["calls"] for i in ini),
                    signature=fingerprint(ini),scan_missing="Startup scan inactive:" in read(d/"SkyrimLoadTrace.log"))
    check(fingerprint(ini)==ref["ini_signature"],"changed INI signature")
    check(not (fill and audit_shaders),'shader audit requires a populated cache')
    mode='check' if audit_shaders else 'fill' if fill else 'fast'
    row["shader_cache"]=client(read(d/"SkyrimStartupShaders.log"),m["game_pid"],mode)
    log=read(d/"OpenAnimationReplacer.log")
    row["animations"]=animation(log,True)
    row["paths"]=discovery(log)
    for key in ("roots","fingerprint","directories","files"):
        check(row["paths"][key]==ref["discovery"][key],"discovery drift")
    for project,v in row["animations"].items():
        for k in ("original","registered","replacements","queue","submods","duplicates"):
            check(v[k]==ref["animations"][project][k],"OAR count drift")
    check(rec["kid_mode"]=="index" and rec["groups"],"missing KID acceleration")
    row["groups"]=len(rec["groups"])
    prior={load(p)["kid_totals_sha256"] for p in (ROOT/"verification/startup").glob("stock*.json")}
    check(rec["kid_totals_sha256"] in prior,"new KID totals")
    row["kid"]["counts_previously_observed"]=True
    row["copy"]=load(d/"copy-proof.json")
    check(row["copy"]["screenshots"]==row["copy"]["in_stock_game"]==0,"unexpected image copies")
    if (d/"navigation.json").is_file():
        row["navigation"]=check_nav(d)
    if "save" in rec["devbench"]:
        after=load(d/"save.json")
        check(after["playerLoaded"] and after["frame"]>after["earlierFrame"] and "HUD Menu" in after["menus"]
             and not ({"Main Menu","Loading Menu","Fader Menu"} & set(after["menus"])),"save not ready")
        row["save"]=dict(hud=True,player=True,frames=after["frame"]-after["earlierFrame"])
    return row

def samples(d):
    obs=load(d/"arrival.json")
    out=delivery(d)
    text=read(d/"SkyrimStartupProfile.log")
    lines=re.findall(r"^(\d+)\t(\d+)\t(\d+)\t([^\t]+)\t(\d+)\t(\d+)$",text,re.M)
    bins={(int(st),int(epoch),int(tid),mod,int(rva)):int(n) for st,epoch,tid,mod,rva,n in lines}
    check(len(bins)==int(required(r'ENDPERF\t(\d+)',text)[1]),"incomplete samples")
    check(int(required(r'PERF1\t(\d+)',text)[1])==obs['pid'],"process mismatch")
    w=cpu_windows(bins,obs['tid'],out['rows'])
    i=next(i for i,t in enumerate(out['rows']) if t['plugin']=='SkyrimStartupProfile.dll')
    limit=(out["rows"][0]["utc_ns"]-out["rows"][i+1]["utc_ns"])/1e9+w["last_stage1"]*.5-.03
    main=int(required(r'\[([0-9]+) *\] \[I\] SkyrimStartupProfile',text)[1])
    selected={}
    for key in ("before_input","loading"):
        counts=Counter()
        for (stage,epoch,tid,mod,addr),n in bins.items():
            if key=="before_input" and (stage!=0 or tid!=main):continue
            if key=="loading" and (stage!=1 or tid!=obs["tid"] or (epoch+1)*.5>limit):continue
            counts[(mod,addr)]+=n
        selected[key]=dict(total=sum(counts.values()),functions=[
            dict(module=lib,rva=hex(off),count=n) for (lib,off),n in counts.most_common(32)])
    return dict(windows=w,stages=selected)

def verify_restore(trial):
    base=load(trial/"before.json")
    restored=load(trial/"verified.json")
    check(restored["lease_released"] and restored["rootbuilder"] and not restored["running"],"cleanup")
    check(base["control"]==restored["control"],"profile or binary changed")
    for f,h in base["plugins"].items():
        check(fingerprint_file(trial/"held"/f)==h,"test payload "+f)
    for state,folder in (("A","backup"),("B","candidate")):
        for f,info in base[state].items():
            check(fingerprint_file(trial/folder/f)==info["sha"],"vfs package "+f)
    check(load(trial/"images-before.json")==load(trial/"images-after.json"), "image set changed")
    check(load(trial/"setting-restored.json")["setting_restored"] and
          load(trial/"ini-check.json")["only_counter"],"modified MO2 settings")
    return dict(held=len(base["plugins"]),restored=restored,
                images=load(trial/"images-before.json")["files"],
                screenshot_bytes=load(trial/"images-before.json")["bytes"],
                run_counter_delta=load(trial/"ini-check.json")["delta"])

def report(trial):
    previous=ROOT/".local/comboTrial/A1"
    ref=load(ROOT/"verification/dispatch/comparison.json")["diagnostic"]
    runs=[suite(trial,tag,ref,previous,profile=tag=="B4",fill=tag=="B1") for tag in ("B1","B2","B3","B4")]
    for a,b in zip(runs,runs[1:]):
        check(a["timestamps"].get("save_post",a["timestamps"]["loading_closed"])<b["timestamps"]["mo"],
              "overlapping runs")
    check(len({r["shader_cache"]["signature"] for r in runs})==1, "shader results differ")
    keys=("mo_to_game","game_to_input","input_to_data","data_to_menu","mo_to_menu","mo_to_ready",
          "postpost_to_input","pbr_to_init3d","game_to_skse_fcl","root_build")
    warm={k:round(mean(r["seconds"][k] for r in runs[1:3]),5) for k in keys}
    check("save" in runs[1] and "navigation" in runs[1],"missing live checks")
    return dict(runs=runs,warm_mean=warm,registration_hash_equal=all(
        len({r["animations"][project]["fingerprint"] for r in runs})==1 for project in runs[0]["animations"]),
        restoration=verify_restore(trial))

def save_json(out,data):
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

if __name__=="__main__":
    t=ROOT/".local/allTrial"
    out=ROOT/"verification/all"
    values=report(t)
    save_json(out/"comparison.json",values)
    save_json(out/"samples.json",samples(t/"B4"))
    print("All",values["warm_mean"])
    for src,folder,labels in (("comboTrial","combo",("B1","B2","A2")),("allTrial","all",("B1","B2","B3","B4"))):
        t=ROOT/".local"/src
        out=ROOT/"verification"/folder
        nav=[check_nav(t/label) for label in labels if (t/label/"navigation.json").is_file()]
        check(nav,"menu input was not checked")
        report_data=[delivery(t/label) for label in labels]
        save_json(out/"drives.json",disk_report(t))
        save_json(out/"dispatch.json",dict(navigation=nav,runs=report_data))
        print(src, [(r["label"],round(r["elapsed"],2)) for r in report_data])
