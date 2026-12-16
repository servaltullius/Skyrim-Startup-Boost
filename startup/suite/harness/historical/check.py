from pathlib import Path
import ctypes as c, hashlib, json, os, re, sys
OUT = Path(__file__).resolve().parent
ROOT = Path(os.environ["SPS_HARNESS_MO2"])
PROFILE = os.environ["SPS_HARNESS_PROFILE"]
PF = ROOT / "profiles" / PROFILE
BUILD = Path(os.environ["SPS_HARNESS_SUITE"])
LOGDIR = Path(os.environ["USERPROFILE"]) / "Documents/My Games/Skyrim Special Edition/SKSE"
FILES = {
    "ActiveStartupSuite.dll": ("6BD1A0BC1E09EEFF7BE454B5F0362845A4AF5C426E0DE7F5A4FE861B4D0BB005", 1488384),
    "ActiveStartupSuite.ini": ("33D143D7422203973E3948CAD8BD0569EF831AB8B543BC8F5DD0CDBD38D5A493", 1126),
}
LEGACY = """ActiveStartup.dll ActiveStartupCore.dll ActiveStartupTraining.dll ActiveToolhelpFast.dll SkyrimChildWalk.dll
SkyrimStartupForms.dll SkyrimStartupFormsLocal.dll SkyrimStartupFormsPrepared.dll SkyrimStartupPlacement.dll
SkyrimStartupSchedule.dll SkyrimStartupHandoff.dll SkyrimStartupComplement.dll SkyrimStartupWait.dll StartupD3DCache.dll
StartupFontCache.dll StartupVMSync.dll SkyrimLoadTrace.dll SkyrimLoadTraceIniPlus.dll SkyrimLoadTraceSuite.dll
SkyrimLoadTraceIniFast.dll SkyrimLoadTraceIniAudit.dll""".split()
THIRD_PARTY = """Modex.dll CRDW.dll FastDecompressSkyrim.dll AsyncShaderStartup.dll AsyncShaderStartup.ini CompassNavigationOverhaul.dll EngineFixes.dll FasterCellLookup.dll FasterCellLookup.ini
FasterSaveAndStartupLoading.dll FasterSaveAndStartupLoading.ini LoadAccel.ini OpenAnimationReplacer.dll SkyrimStartupBulk.dll
po3_KeywordItemDistributor.dll devbench.dll SPSControls.dll skee64.dll InventoryInjector.dll CraftingCategories.dll wheeler.dll DynamicArmorVariants.dll""".split()
USVFS = {
    "usvfs_proxy_x64.exe": "996622D4DEA22E8CD9EA0437B63942BB70D2567FACCC9ED47462ABDD2D929E94",
    "usvfs_proxy_x86.exe": "7393C8F90C9F492A4E249CB5A5BFBD8EA5AC83AB24435C8C0EB3CC8D2C0EDBA3",
    "usvfs_x64.dll": "46A8E02B9CBD61467B7838EA742AD8D8BA048CBAF50F03CAF867665A20790CC1",
    "usvfs_x86.dll": "39A60B09340E10A68E9AE57F68C0715AAF356B72B2F13D0618D9F311CE633060",
}
RUNTIME = "C434208894F07F604B852F29B8EDC3A58C4DE63DE783373733E72B2B73F33BE9"
MO2 = "442B354A8F34754DA0048654C44D27F51628FEBA54CE46C3187CF58D6C43E622"
ROOTBUILDER = "08AADCE0B0CCE62CAE991D666EA59E79732F5D05EBF3C286754CD1D096897646"
IME = ROOT / "mods/SimpleIME-v2.2.1-140136-2-2-1-1776645991/interface/SimpleIME/SimpleIME.toml"
LEGACY_LOGS = """ActiveStartup.log ActiveToolhelpFast.log SkyrimChildWalk.log SkyrimStartupPlacement.log SkyrimStartupWait.log
StartupD3DCache.log StartupFontCache.log StartupVMSync.log SkyrimLoadTrace.log SkyrimStartupForms.log""".split()


def sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest().upper()


def save(name, data):
    with (OUT / name).open("x", encoding="utf8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def desktop(tids):
    u = c.windll.user32
    u.GetProcessWindowStation.restype = u.GetThreadDesktop.restype = c.c_void_p
    def name(h):
        b = c.create_unicode_buffer(260)
        if h and u.GetUserObjectInformationW(c.c_void_p(h), 2, b, c.sizeof(b), c.byref(c.c_ulong())):
            return b.value
        return None
    station = name(u.GetProcessWindowStation())
    mydesk = name(u.GetThreadDesktop(c.windll.kernel32.GetCurrentThreadId()))
    others = {name(u.GetThreadDesktop(int(t))) for t in tids} - {None}
    if station.lower() != "winsta0" or mydesk != "Default" or (tids and others != {"Default"}):
        raise RuntimeError((station, mydesk, others))
    print(station + "\\" + mydesk)


def stage():
    desktop([])
    staging = OUT / "staging"
    staging.mkdir()
    out = {}
    for n, (digest, size) in FILES.items():
        src = BUILD / n
        blob = src.read_bytes()
        assert len(blob) == size, (n, len(blob))
        assert hashlib.sha256(blob).hexdigest().upper() == digest, n
        with (staging / n).open("xb") as f:
            f.write(blob)
        assert sha(staging / n) == digest == sha(src)
        out[n] = dict(sha256=digest, bytes=size, source_mtime_ns=src.stat().st_mtime_ns)
    save("payload.json", dict(files=out, usvfs_stock=USVFS, runtime=RUNTIME, mo2=MO2))
    print("STAGE OK", {n: v["bytes"] for n, v in out.items()})


def enabled_dirs():
    modlist = (PF / "modlist.txt").read_text(encoding="utf-8-sig").splitlines()
    return [ROOT / "overwrite"] + [ROOT / "mods" / s[1:] for s in modlist if s.startswith("+")] + [ROOT / "Stock Game/Data"]


def providers():
    targets = {n.lower() for n in LEGACY + THIRD_PARTY + list(FILES)}
    prefixes = ("skyrimstartup", "activestartup", "oarstartup.", "asyncshaderstartup.", "fastersaveandstartuploading.",
                "usvfs_", "startupd3d", "startupfont", "startupvmsync", "skyrimchildwalk", "skyrimloadtrace", "activetoolhelp")
    seen = {}
    for base in enabled_dirs():
        d = base / "SKSE/Plugins"
        if not d.is_dir():
            continue
        for f in d.iterdir():
            n = f.name.lower()
            if n not in targets and not n.startswith(prefixes):
                continue
            if f.is_file():
                seen.setdefault(n, []).append(dict(provider=hashlib.sha256(base.name.encode()).hexdigest().upper(), sha256=sha(f), bytes=f.stat().st_size))
    return seen


def screenshots():
    out = {}
    for label, folder, pattern in (("overwrite_root", ROOT / "overwrite/Root", r"screenshot\d+\.png"),
                                   ("stock_game", ROOT / "Stock Game", r"screenshot\d+\.png")):
        h = hashlib.sha256()
        count = size = 0
        if folder.is_dir():
            for f in sorted(folder.iterdir(), key=lambda p: p.name.casefold()):
                if not re.fullmatch(pattern, f.name, re.I) or not f.is_file():
                    continue
                s = f.stat()
                h.update(f.name.encode() + b"\0" + str(s.st_size).encode() + b"\0" + str(s.st_mtime_ns).encode())
                h.update(sha(f).encode())
                count += 1
                size += s.st_size
        out[label] = dict(files=count, bytes=size, listing_sha256=h.hexdigest())
    return out


def saves_listing():
    d = PF / "saves"
    items = {hashlib.sha256(f.name.encode()).hexdigest(): [f.stat().st_size, f.stat().st_mtime_ns, sha(f)] for f in sorted(d.iterdir(), key=lambda p: p.name) if f.is_file()}
    h = hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()
    return dict(count=len(items), bytes=sum(v[0] for v in items.values()), listing_sha256=h, items=items)


def file_state(p):
    p = Path(p)
    if not p.exists():
        return dict(exists=False)
    s = p.stat()
    return dict(exists=True, bytes=s.st_size, sha256=sha(p), mtime_ns=s.st_mtime_ns)


def snapshot(phase):
    files = {n: sha(ROOT / n) for n in USVFS}
    assert files == USVFS, "usvfs drift"
    files["rootbuilder_paths.py"] = sha(ROOT / "plugins/rootbuilder/plugin/rootbuilder/modules/rootbuilder_paths.py")
    assert files["rootbuilder_paths.py"] == ROOTBUILDER
    files["SkyrimSE.exe"] = sha(ROOT / "Stock Game/SkyrimSE.exe")
    files["ModOrganizer.exe"] = sha(ROOT / "ModOrganizer.exe")
    assert files["SkyrimSE.exe"] == RUNTIME and files["ModOrganizer.exe"] == MO2
    for n in ["modlist.txt", "plugins.txt", "loadorder.txt", "skyrim.ini", "skyrimcustom.ini", "skyrimprefs.ini",
              "saves/TN_autotest_base.ess", "saves/TN_autotest_base.skse"]:
        files[n] = sha(PF / n)
    files["SimpleIME.toml"] = sha(IME)
    prov = providers()
    forbidden = {n.lower() for n in LEGACY + list(FILES)}
    present = sorted(forbidden.intersection(prov))
    stock_dir = ROOT / "Stock Game/Data/SKSE/Plugins"
    stock_present = sorted(f.name for f in stock_dir.iterdir() if f.name.lower() in forbidden) if stock_dir.is_dir() else []
    markers = sorted(n for n in prov if n.endswith((".fast", ".audit")))
    info = dict(hashes=files, screenshots=screenshots(), saves=saves_listing(), providers_in_priority_order=prov,
                legacy21_and_suite_present=present, stock_game_plugins_present=stock_present, marker_files=markers,
                legacy_logs={n: file_state(LOGDIR / n) for n in LEGACY_LOGS})
    save("invariants-" + phase + ".json", info)
    print("Providers:", ", ".join(sorted(prov)))
    print("Screenshots:", info["screenshots"])
    print("Saves:", info["saves"]["count"], info["saves"]["bytes"])
    print("Markers:", markers, "legacy21/suite present:", present, "stock:", stock_present)
    assert not present and not stock_present, "legacy or suite file already provided"
    assert all(len(prov.get(x, []))==1 for x in ["devbench.dll","crdw.dll","modex.dll","fastdecompressskyrim.dll"])
    if phase == "after":
        before = json.loads((OUT / "invariants-before.json").read_text(encoding="utf8"))
        diff = sorted(k for k in set(before) | set(info) if before.get(k) != info.get(k))
        if diff:
            print("DRIFT", diff)
            for k in diff:
                if k == "saves":
                    b, a = before[k]["items"], info[k]["items"]
                    print(" saves added", sorted(set(a) - set(b)), "removed", sorted(set(b) - set(a)),
                          "changed", sorted(n for n in set(a) & set(b) if a[n] != b[n]))
            raise SystemExit(3)
        print("Full snapshot unchanged")


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "desktop":
        desktop(sys.argv[2:])
    if action == "stage":
        stage()
    if action in ("before", "after"):
        snapshot(action)
