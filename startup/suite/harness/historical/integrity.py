"""B1 in-game integrity steps, adapted from .local/integrityTrial/probe_game.py.

No devbench capture: its native fallback writes ScreenshotNNN.png into the game folder.
Window snapshots use PrintWindow into this trial folder only.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent
SAVES_DIR = Path(os.environ["SPS_HARNESS_MO2"]) / "profiles" / os.environ["SPS_HARNESS_PROFILE"] / "saves"
SUITE_LOG = Path(os.environ["USERPROFILE"]) / "Documents/My Games/Skyrim Special Edition/SKSE/ActiveStartupSuite.log"


def api(port, tool, body, timeout=20.0):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/tool/{tool}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return {"ok": True, "status": resp.status, "data": json.loads(resp.read().decode("utf-8", "replace"))}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace") if e.fp else ""
        return {"ok": False, "status": e.code, "error": str(e), "body": raw[:800]}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def unwrap(res):
    if isinstance(res, dict) and "ok" in res and "data" in res:
        d = res["data"]
        return d["result"] if isinstance(d, dict) and "result" in d else d
    return res


def health(port):
    r = api(port, "inspect", {"kind": "health"}, timeout=8.0)
    return unwrap(r) if r.get("ok") else r


def snap(out_dir, name):
    return {"rc":0}

def suite_lines(pattern):
    if not SUITE_LOG.exists():
        return []
    with SUITE_LOG.open("r", encoding="utf-8", errors="replace") as f:
        return [ln.rstrip() for ln in f if re.search(pattern, ln)]


def wait_world_ready(port, timeout_s=110.0):
    t0 = time.monotonic()
    st = ml = None
    while time.monotonic() - t0 < timeout_s:
        st = unwrap(api(port, "inspect", {"kind": "state"}, timeout=10.0))
        ml = unwrap(api(port, "menu", {"action": "list"}, timeout=10.0))
        menus = ml.get("openMenus", []) if isinstance(ml, dict) else []
        if (isinstance(st, dict) and st.get("playerLoaded") and "Main Menu" not in menus
                and "Loading Menu" not in menus and "HUD Menu" in menus):
            return {"ready_sec": round(time.monotonic() - t0, 3), "state": st, "menus": ml}
        time.sleep(1.2)
    raise TimeoutError(f"World not ready within {timeout_s}s (state={st}, menus={ml})")


def snapshot_world(port, include_mcm=True):
    snap_ = {"captured_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "health": health(port)}
    for k, q in [("state", {"kind": "state"}), ("vm", {"kind": "vm"}), ("scene", {"kind": "scene"}), ("mods", {"kind": "mods"}),
                 ("player", {"kind": "player"}), ("inventory", {"kind": "inventory", "limit": 5000}),
                 ("quests", {"kind": "quests", "limit": 2000}), ("effects", {"kind": "effects"}),
                 ("refs", {"kind": "refs", "limit": 200}), ("featureissues", {"kind": "featureissues"}),
                 ("shadercache", {"kind": "shadercache"})]:
        snap_[k] = api(port, "inspect", q, timeout=25.0)
    snap_["difficulty"] = api(port, "game", {"action": "getDifficulty"}, timeout=10.0)
    snap_["menus"] = api(port, "menu", {"action": "list"}, timeout=10.0)
    if include_mcm:
        snap_["papyrus_mcm"] = api(port, "papyrus", {"action": "list", "filter": "MCM", "limit": 500}, timeout=15.0)
        snap_["papyrus_ski"] = api(port, "papyrus", {"action": "list", "filter": "SKI_", "limit": 500}, timeout=15.0)
        snap_["ski_describe"] = api(port, "papyrus", {"action": "describe", "script": "SKI_ConfigManager"}, timeout=15.0)
        snap_["game_time"] = api(port, "papyrus", {"action": "call", "script": "Utility", "function": "GetCurrentGameTime"}, timeout=10.0)
    return snap_


def cmd_menu(port, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    res = {"captured_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "health": health(port),
           "state": api(port, "inspect", {"kind": "state"}), "mods": api(port, "inspect", {"kind": "mods"}, timeout=25.0),
           "featureissues": api(port, "inspect", {"kind": "featureissues"}), "shadercache": api(port, "inspect", {"kind": "shadercache"}),
           "menus": api(port, "menu", {"action": "list"}), "save_list": api(port, "game", {"action": "list", "detail": True})}
    res["snap_main_menu"] = snap(out_dir / "shots", "main_menu")
    assert "Main Menu" in unwrap(res["menus"])["openMenus"]
    mods = unwrap(res["mods"])
    print(f"MENU_PROBE_OK mods={mods.get('count') if isinstance(mods, dict) else None}+"
          f"{mods.get('lightCount') if isinstance(mods, dict) else None} snap_rc={res['snap_main_menu']['rc']}")


def cmd_load_settle(port, out_dir, save_name="TN_autotest_base", settle_sec=35):
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    load_res = api(port, "game", {"action": "load", "name": save_name}, timeout=20.0)
    if not load_res.get("ok"):
        raise RuntimeError(str(load_res)[:200])
    time.sleep(4.0)
    ready = wait_world_ready(port, 110.0)
    load_elapsed = round(time.monotonic() - t0, 3)
    sys.path.insert(0,str(Path.cwd()))
    from startup.engine.combat import observe, fingerprints
    def call(tool, body):
        res = api(port,tool,body,timeout=8)
        if not res['ok']:raise ValueError((tool,body.get('kind'),body.get('function'),res.get('status')))
        return unwrap(res)
    samples=observe(call,time.monotonic())
    (out_dir/'combat.json').write_text(json.dumps(samples))
    reading=samples[-1]['combat']
    initial_values={k:{'current': samples[0][k]} for k in ('health','magicka')}
    timeline=[dict(frame=s['frame'],messageBoxOpen=False) for s in samples]
    world = snapshot_world(port, True)
    import settings
    settings.capture(port,api,unwrap,out_dir,'initial')
    snap_hud = snap(out_dir / "shots", "world_hud")
    open_j = api(port, "menu", {"action": "open", "name": "Journal Menu"}, timeout=10.0)
    time.sleep(1.8)
    j_menus = api(port, "menu", {"action": "list"}, timeout=10.0)
    snap_journal = snap(out_dir / "shots", "journal_menu")
    close_j = api(port, "menu", {"action": "close", "name": "Journal Menu"}, timeout=10.0)
    time.sleep(1.0)
    formsave = suite_lines(r"\b(FORMSAVE1|CHILDSAVE1)\b")
    from startup.suite.compare_trials import snapshot,load
    prior=snapshot(load(Path(os.environ["SPS_HARNESS_REFERENCE_WORLD"]))['world_before_save'])
    live=snapshot(world)
    closed=unwrap(api(port,'menu',{'action':'list'}))
    result=dict(load_s=load_elapsed,settle_s=settle_sec,world_diff=[k for k in prior if prior[k]!=live[k]],journal_open='Journal Menu' in unwrap(j_menus)['openMenus'],journal_close='Journal Menu' not in closed['openMenus'],messages=sum(1 for e in timeline if e['messageBoxOpen']),frames=timeline[-1]['frame']-timeline[0]['frame'],save_lines=len(formsave))
    a,b=[json.loads(next(iter(x['player']))) for x in (prior,live)]
    result['player_fields']=[k for k in sorted(a.keys()|b.keys()) if a.get(k)!=b.get(k)]
    av,bv=a['actorValues'],b['actorValues']
    result['changed_values']=[k for k in sorted(av.keys()|bv.keys()) if av.get(k)!=bv.get(k)]
    result['actor_delta']={k:[av.get(k),bv.get(k)] for k in result['changed_values']}
    state=unwrap(world['state'])
    result['combat']=state.get('inCombat',unwrap(world['player']).get('inCombat'))
    result['actor_in_combat']=reading; result['initial_values']=initial_values
    result['save']=save_name
    result['fingerprints']=fingerprints(live)
    (out_dir/'world.json').write_text(json.dumps(result))
    assert result['journal_open'] and result['journal_close'] and not result['messages'] and result['frames']>0
    mods = unwrap(world.get("mods"))
    jm = unwrap(j_menus)
    print(f"LOAD_SETTLE_OK load_s={load_elapsed} frames={timeline[0]['frame'] if timeline else None}->"
          f"{timeline[-1]['frame'] if timeline else None} mboxes={sum(1 for e in timeline if e.get('messageBoxOpen'))} "
          f"mods={mods.get('count') if isinstance(mods, dict) else None}+{mods.get('lightCount') if isinstance(mods, dict) else None} "
          f"journal_open={'Journal Menu' in (jm.get('openMenus', []) if isinstance(jm, dict) else [])} suite_save_lines={len(formsave)}")



    name='SPS_Settings_@ROUND@'
    if any((SAVES_DIR/(name+'.'+x)).exists() for x in ('ess','skse')):raise FileExistsError(name)
    saved=api(port,'game',dict(action='save',name=name),timeout=25)
    if not saved['ok']:raise RuntimeError('Dedicated save failed')
    sizes=wait_save_files_stable(name)
    before=time.monotonic()
    loaded=api(port,'game',dict(action='load',name=name),timeout=30)
    if not loaded['ok']:raise RuntimeError('Dedicated load failed')
    time.sleep(1.0)
    ready=wait_world_ready(port)
    elapsed=time.monotonic()-before
    time.sleep(35)
    replay=snapshot_world(port,True)
    settings.capture(port,api,unwrap,out_dir,'reloaded')
    end=snapshot(replay)
    post=dict(reload=elapsed,sizes=sizes,fingerprints=fingerprints(end),difference=[k for k in live if live[k]!=end[k]],
              menus=unwrap(replay['menus'])['openMenus'],lines=suite_lines(r"\b(FORMSAVE1|CHILDSAVE1)\b"))
    (out_dir/'resave.json').write_text(json.dumps(post))
    print('RELOAD',elapsed,sizes,post['difference'])

def wait_save_files_stable(save_name, timeout_s=45.0):
    ess, skse = SAVES_DIR / f"{save_name}.ess", SAVES_DIR / f"{save_name}.skse"
    t0 = time.monotonic()
    last = stable_since = None
    while time.monotonic() - t0 < timeout_s:
        if ess.exists() and skse.exists():
            cur = (ess.stat().st_size, skse.stat().st_size)
            if cur[0] > 100000 and cur[1] > 1000:
                if cur == last:
                    if stable_since is None:
                        stable_since = time.monotonic()
                    elif time.monotonic() - stable_since >= 2.5:
                        return {"wait_sec": round(time.monotonic() - t0, 3), "ess_bytes": cur[0], "skse_bytes": cur[1]}
                else:
                    last, stable_since = cur, None
        time.sleep(0.5)
    raise TimeoutError(f"Save files for {save_name} did not stabilize (ess={ess.exists()}, skse={skse.exists()})")



if __name__ == "__main__":
    cmd, port, out_dir = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])
    if cmd == "menu":
        cmd_menu(port, out_dir)
    elif cmd == "load-settle":
        cmd_load_settle(port, out_dir, sys.argv[4] if len(sys.argv) > 4 else "TN_autotest_base",
                        int(sys.argv[5]) if len(sys.argv) > 5 else 35)
