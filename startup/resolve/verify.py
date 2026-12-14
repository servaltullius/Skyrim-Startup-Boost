"""Validate one load's resolver counters, with the real loader thread and process."""
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"startup"))
from combo.compare import check, read, load

def counters(text, pid, tid, mode, save=False):
    check(mode in ("off","audit","fast"), "unknown mode")
    start=re.findall(r"\bFORM1 (\d+) (true|false) (\d+)",text)
    end=re.findall(r"\bFORMEND1 ([^\r\n]+)",text)
    after=re.findall(r"\bFORMSAVE1 ([^\r\n]+)",text)
    check(len(after)==int(save),"unexpected post-game marker")
    if mode=="off":
        check(not start and not end and "StartupForms idle:" in text,"expected idle plugin")
        return dict(mode="off")
    check(len(start)==len(end)==1 and int(start[0][0])==pid and
          start[0][1]==("true" if mode=="audit" else "false") and int(start[0][2])==26,"session or call sites")
    values=end[0].split()
    check(len(values)==13 and values[10]=="false","invalid format or disabled")
    keys="calls learned reuse checked fast fallback stale mismatch failed foreign disabled tid ns".split()
    values[10]="0"
    result=dict(zip(keys,map(int,values),strict=True))
    a=result
    check(not any(a[k] for k in ("mismatch","failed","stale","foreign","disabled")),"unreliable result")
    check(a["tid"]==tid and a["ns"]>0 and a["fallback"]>=a["learned"]>0 and
          a["checked"]>0 and a["checked"]+a["fast"]==a["reuse"] and
          a["reuse"]+a["fallback"]==a["calls"], "resolver accounting")
    check((mode=="audit" and a["fast"]==0) or (mode=="fast" and a["fast"]>0),"wrong mode")
    if after:
        check(after[0].split()==["false",str(a["fast"])],"active after load")
    return dict(mode=mode,**result)

from combo.boost import combined_run, check_runs
from combo.full import verify_restore, save_json, delivery
from combo.disk_report import report as disk_report
from spell_check import parse_snapshot, normalize, variant_comparison, difference
from statistics import mean, median


def extract(d):
    return normalize(parse_snapshot(read(d/"SkyrimSpellAudit.log")),read(d/"po3_KeywordItemDistributor.log"))


def compare_spells(reference,candidate):
    delta=difference(reference,candidate)
    catalog=load(ROOT/"verification/io/spell_inventory.json")
    variants=variant_comparison(reference,candidate,catalog)
    check(not any(delta[k] for k in ("flags","keywords")),"changed flags or normalized keywords")
    check(not variants["absorption_effect_changes"] and not variants["other_changed_spells"],
          "unexplained changes in spell effects")
    return dict(total=len(reference),**delta,**variants)


def run(t,tag,mode):
    row=combined_run(t,tag,filling=tag=="B1",modules=("SkyrimSpellAudit.dll","SkyrimStartupForms.dll"))
    d=t/tag
    proc=load(d/"arrival.json")
    row["resolver"]=counters(read(d/"SkyrimStartupForms.log"),proc["pid"],proc["tid"],mode,"save" in row)
    return row


def report(trial):
    rows=[run(trial,tag,mode) for tag,mode in (
        ("B1","audit"),("B2","off"),("B3","fast"),("B4","fast"),("B5","off"),("B6","off"),("B7","fast"))]
    check_runs(rows,load(ROOT/"verification/boost/comparison.json")["runs"][1])
    control=extract(trial/"B2")
    for r in rows:
        r["spells"]=compare_spells(control,extract(trial/r["label"]))
        if r["resolver"]["mode"]=="fast":
            for k in ("calls","learned","reuse","fallback"):
                check(r["resolver"][k]==rows[0]["resolver"][k],"request totals changed")
    check("navigation" in rows[3] and "save" in rows[3],"missing interaction")
    files=load(trial/"before.json")
    check("SpellAbsorptionRework.ini" not in files["plugins"],"rule override in test")
    compare={}
    for k in ("mo_to_game","game_to_input","input_to_data","data_to_menu","mo_to_menu","mo_to_ready",
              "sky_total","sky_spell_in_total"):
        a,b,c,d,e,f=(r["seconds"][k] for r in rows[1:])
        saved=mean((a-b,d-c))
        compare[k]=dict(before=mean((a,d)),after=mean((b,c)),saved=round(saved,6),
                        pairs=[round(a-b,6),round(d-c,6)],
                        extra=dict(before=e,after=f,saved=round(e-f,6)),
                        all_before_mean=round(mean([a,d,e]),6),all_after_mean=round(mean([b,c,f]),6),
                        all_before_median=median([a,d,e]),all_after_median=median([b,c,f]))
    return dict(runs=rows,comparison=compare,restoration=verify_restore(trial),plugins=files["plugins"],
                vfs={k:v["sha"] for k,v in files["B"].items()})


if __name__=="__main__":
    trial=ROOT/".local/resolveTrial"
    out=ROOT/"verification/resolve"
    result=report(trial)
    arrivals=[delivery(trial/r["label"]) for r in result["runs"]]
    save_json(out/"comparison.json",result)
    save_json(out/"dispatch.json",dict(runs=arrivals))
    save_json(out/"drives.json",disk_report(trial))
    print(result["comparison"]["mo_to_ready"])
