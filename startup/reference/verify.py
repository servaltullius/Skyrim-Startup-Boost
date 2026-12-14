"""Compare closed MO2 → ready in original / suite / original order."""
from datetime import datetime
from pathlib import Path
from statistics import mean, median
import sys

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "startup"))
from combo.compare import check, load, measure
from combo.full import delivery, module_check, names, verify_restore
from records.verify import compare_record, detail, record, store
from ties.verify import ties
from traffic.verify import scoped
from parallel.compare import kid_summary
from combo.disk_report import report as disk_report

METRICS = ("mo_to_ready", "mo_to_menu", "mo_to_game", "game_to_input", "input_to_data",
           "data_to_menu", "game_to_menu", "mo_before_root", "root_build",
           "mappings_to_game", "skse_fcl_to_postpost", "postpost_to_d3d", "d3d_to_input")


def stats(rows):
    result = {}
    for k in METRICS:
        values = [row['seconds'][k] for row in rows]
        result[k] = dict(mean=mean(values), median=median(values), min=min(values), max=max(values))
    return result


def validate_times(rows):
    for row in rows:
        timing = row["seconds"]
        check(0 < timing["mo_to_menu"] <= timing["mo_to_ready"] + .001, "early ready marker")
        summed = sum(timing[k] for k in ("mo_to_game","game_to_input","input_to_data","data_to_menu"))
        check(abs(timing["mo_to_menu"] - summed) < .003, "bad phase sum")
        check(row["menu"]["controls"] and row["menu"]["main"] and not row["menu"]["message_box"],
              "not interactive")
    for a, b in zip(rows, rows[1:]):
        end = a["timestamps"].get("save_post", a["timestamps"]["loading_closed"])
        check(datetime.fromisoformat(end) < datetime.fromisoformat(b["timestamps"]["mo"]),
              "sessions out of order")


def stock(t, tag):
    row = measure(t, load(t / "before.json"), tag)
    row.pop("entries")
    row["copy"] = load(t / tag / "copy-proof.json")
    module_check(t / tag, t / 'A1', set())
    return row


def series(t, tags):
    runs = detail(t, tags)
    ref = load(root / 'verification/prescan/comparison.json')['runs'][1]
    dispatch = []
    for tag, row in zip(tags, runs):
        d = t / tag
        row['records'] = record(d)
        compare_record(ref['records'], row['records'])
        row['ties'] = ties(d)
        scoped(d, row)
        check(row['ties']['cumulative']['fast'] == 1, "inactive ties")
        module_check(d, t / 'A1', set(row['order']['added']))
        tables = delivery(d)
        row['listeners_ms'] = {r['plugin']: r['observed_ms'] for r in tables['rows']}
        dispatch.append(tables)
    return runs, dispatch


def report(t=root/'.local/referenceTrial', out=root/'verification/reference'):
    first, last = [stock(t, tag) for tag in ("A1","A2")]
    check(first["common"] == last["common"] and names(t/'A1') == names(t/'A2'), "different baseline")
    check(first["copy"] == last["copy"], "different stock staging")
    fast, dispatch = series(t, ("B1","B2","B3","B4"))
    check("save" in fast[-1] and "navigation" in fast[-1], "unverified save")
    all_runs = [first, *fast, last]
    validate_times(all_runs)
    restored = verify_restore(t)
    check(restored["run_counter_delta"] == len(fast)+1, "unexpected launches during staging and restoration")
    for row in fast:
        for key in ["fcl", "kid_rows", "kid_ini", "load_accel_calls"]:
            check(row["common"][key] == first["common"][key], "control changed: "+key)
        a, b = first["copy"], row["copy"]
        check(a["bytes"]-b["bytes"] == restored["screenshot_bytes"] and
              a["staged"]-b["staged"] == a["screenshots"] == a["in_stock_game"] == restored["images"],
              "unexpected files staged")
    # Compare the complete multiset. The log stores counts per keyword, not form identities.
    original = None
    for row in all_runs:
        folder = t / row['label']
        _, counts = kid_summary(folder, load(folder/'result.json'))
        if original is None:
            original = counts
        row["kid"]["removed_vs_first"] = sorted((original-counts).elements())
        row["kid"]["added_vs_first"] = sorted((counts-original).elements())
    totals = [r['kid']['order']['totals'] for r in all_runs]
    check(all(set(totals[0]) == set(x) for x in totals), "changed distribution keys")
    varying = {k:[x[k] for x in totals] for k in totals[0] if len(set(x[k] for x in totals)) > 1}
    groups = dict(stock=stats([first,last]),fill=stats(fast[:1]),warm=stats(fast[1:]))
    reduction = {}
    for name in METRICS:
        before = groups['stock'][name]['mean']
        after = groups['warm'][name]['mean']
        reduction[name] = dict(seconds=before-after, percent=100*(before-after)/before if before else None)
    base = load(t / 'before.json')
    result = dict(runs=all_runs, groups=groups, reduction=reduction, varying_counts=varying,
                  restoration=restored, plugins=base["plugins"],
                  vfs={k:v["sha"] for k,v in base["B"].items()})
    disk = disk_report(t)
    check(set(disk) == {row['label'] for row in all_runs}, 'missing drive observations')
    store(out/'drives.json',disk)
    store(out/'comparison.json',result)
    store(out/'dispatch.json',[delivery(t/'A1'), *dispatch, delivery(t/'A2')])
    for k in ('mo_to_menu','mo_to_ready'):
        print(k, *(groups[n][k]['mean'] for n in groups), reduction[k])
    print('varying',list(varying)[:5])
    return result


if __name__ == '__main__':
    report()
