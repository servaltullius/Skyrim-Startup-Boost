"""MO2-only integration trial. Leave the source profile and MO2 binaries intact."""

from pathlib import Path
import re
from .materialize import render
from .protect import protect


def isolate(d, tag, mode, source):
    def replace(name, a, b):
        p = d / name
        s = p.read_text()
        if s.count(a) != 1:
            raise ValueError((name, a))
        p.write_bytes(s.replace(a, b).encode())

    full = mode == "full-save"
    if full:
        mode = "save"
    direct = mode in ("direct", "direct-installed")
    long = direct or mode in ("soak", "journey", "control-play")
    removed = mode in ("removed", "uninstall", "control-play", "direct")
    if not (long or removed or mode in ("save", "restart")):
        raise ValueError(mode)
    if (mode in ("restart", "uninstall")) != bool(source) or (
        source and not re.fullmatch("B[1-9][0-9]+", source)
    ):
        raise ValueError("Restart requires a verified previous slot")
    common = "common.ps1"
    run = "run.ps1"
    r = "round.ps1"
    replace(
        common,
        '$dest="$root\\overwrite\\SKSE\\Plugins"',
        r"""
$originalProfile=$prof
$prof='SPS Suite QA TAG'
$clone="$root\profiles\$prof"
$modName='ActiveStartupSuite QA TAG'
$modDir="$root\mods\$modName"
$dest="$modDir\SKSE\Plugins"
$slot='SPS_Isolated_TAG'
$removed=$REMOVED
. "$PSScriptRoot/profile.ps1"
""".replace("TAG", tag).replace("REMOVED", str(removed).lower()),
    )
    replace(
        common,
        "    $rx=",
        """    $now=$now.Replace("selected_profile=@ByteArray($prof)","selected_profile=@ByteArray($originalProfile)")
    $rx=""",
    )
    replace(
        "init.ps1", "selected_profile=@ByteArray($prof)", "selected_profile=@ByteArray($originalProfile)"
    )
    replace("init.ps1", "if($saveFiles.Count) {", "if($true) {")
    replace(
        run,
        '        & "$folder/round.ps1"',
        '''        . "$folder/common.ps1"
        $lease=Update-Lease
        Start-ProfileCopy
        & "$folder/round.ps1"''',
    )
    replace(
        "finish.ps1", '& "$t\\support\\protect.ps1"', 'Stop-ProfileCopy\n& "$t\\support\\protect.ps1"'
    )
    (d / "profile.ps1").write_bytes(Path(__file__).with_name("profile.ps1").read_bytes())
    if not removed:
        replace(r, "$custom=$false", "$custom=$true")
        replace(r, "tuple(x for x in LOGS if x!='ActiveStartupSuite')", "LOGS")
        replace(
            r,
            "if($match.Count -eq 0){continue}; if($match.Count -gt 0)",
            r"""if($match.Count -ne 1 -or $match[0].FileName -ne "$dest\$n" -or (Get-Digest $match[0].FileName) -ne $files[$n])""",
        )
    replace(
        r,
        "    $steps=@(",
        r"""    $env:SPS_CLONE_PROFILE=$prof
    $probeSlot=Invoke-RestMethod -Uri "http://127.0.0.1:$($sess.port)/api/tool/game" -Method Post -Body (@{action="list";filter=$slot}|ConvertTo-Json) -ContentType 'application/json' -NoProxy -TimeoutSec 12
    if(($probeSlot|ConvertTo-Json -Depth 8) -notmatch [regex]::Escape($slot)){throw 'Missing isolated save'}
    $steps=@(""",
    )
    replace(
        r,
        '    Write-Record "$d\\integrity-done.json"',
        '''    $env:SPS_CLONE_PROFILE=$null
    Write-Record "$d\\integrity-done.json"''',
    )
    if mode in ("save", "restart", "uninstall"):
        tpl = "B19" if mode == "save" else "B17"
        files = render(tpl)
        for name in ("settings.py", "integrity.py"):
            key = Path(name)
            files[key] = files[key].replace(
                ("SPS_Settings_" + tpl).encode(), ("SPS_Settings_" + tag).encode()
            )
        protect(files, tag, mode == "save", source)
        for name in ("settings.py", "integrity.py"):
            (d / name).write_bytes(files[Path(name)])
    if source:
        replace(r, "$env:SPS_HARNESS_SAVE,'35'", f"'SPS_Settings_{source}','35'")
        replace(
            run,
            "        Start-ProfileCopy",
            f"""        Start-ProfileCopy
        python -B -m startup.suite.harness.clone restart ".local/opt2p1{source}" $clone $t
        if($LASTEXITCODE){{throw 'Restart pair changed'}}""",
        )
    else:
        replace(r, "$env:SPS_HARNESS_SAVE,'35'", "$slot,'35'")
    replace("integrity.py", 'os.environ["SPS_HARNESS_PROFILE"]', 'os.environ["SPS_CLONE_PROFILE"]')
    if long:
        saved = render("B19")[Path("integrity.py")].decode()
        helper = saved[
            saved.index("def wait_save_files_stable(") : saved.index('if __name__ == "__main__":')
        ]
        replace("integrity.py", 'if __name__ == "__main__":', helper + 'if __name__ == "__main__":')
        replace(
            r,
            "    $env:SPS_CLONE_PROFILE=$null",
            r"""    $end=[datetime]::UtcNow.AddHours(1)
    $phase=0
    do {
        $null=Update-Lease
        $null=Get-ValidatedProbe $sess
        python -B -m startup.suite.harness.soak $sess.port $sess.game_pid $d $slot $phase
        if($LASTEXITCODE){throw "Soak phase $phase failed"}
        $phase++
    } while([datetime]::UtcNow -lt $end)
    Write-Record "$d/soak-ok.json" @{phases=$phase;seconds=3600+([datetime]::UtcNow-$end).TotalSeconds}
    $env:SPS_CLONE_PROFILE=$null""",
        )

        if removed or direct:
            replace(r, "while([datetime]::UtcNow -lt $end)", "while($phase -lt 7)")

        if mode == "journey":
            replace(r, "$d $slot $phase", "$d $slot $phase journey")
        if direct:
            replace(r, "    $phase=0", "    $phase=6")
            replace(r, "phases=$phase", "phases=($phase-6)")

    if source:
        replace(
            "settings.py",
            "                missing_keys.append(",
            """                if group == 'globalInt':
                    import time
                    pap('probe',action='call',script='StorageUtil',function='debug_AllObjIntKeys',args=[None])
                    live=out.pop('probe')['returned']
                    prefix='slarousedcreatures.armorslots.'
                    with (out_dir/'slot-counts.jsonl').open('a') as log:
                        print(json.dumps(dict(time=time.time(),label=label,slot=query.lower().startswith(prefix),
                            count=sum(k.lower().startswith(prefix) for k in live),present=query.lower() in {k.lower() for k in live})),file=log)
                missing_keys.append(""",
        )
        replace(
            "integrity.py",
            "    settings.capture(port,api,unwrap,out_dir,'initial')",
            """    settings.capture(port,api,unwrap,out_dir,'initial')
    time.sleep(12)
    settings.capture(port,api,unwrap,out_dir,'settled')""",
        )
        replace(
            r,
            "    $env:SPS_CLONE_PROFILE=$null",
            r"""    $null=Update-Lease
    $null=Get-ValidatedProbe $sess
    python -B -m startup.suite.harness.soak $sess.port $sess.game_pid $d $slot 9 probe
    if($LASTEXITCODE){throw "Restart lookup failed"}
    $env:SPS_CLONE_PROFILE=$null""",
        )

    if mode == 'save':
        # Keep the first observation. A second read distinguishes delayed
        # StorageUtil lookups from values missing in the co-save itself.
        capture = "    settings.capture(port,api,unwrap,out_dir,'reloaded')"
        replace("integrity.py", capture, capture + "\n    time.sleep(12)\n" + capture.replace("'reloaded'", "'settled'"))
    if full:
        replace(r, "$script:useCandidate=$false", "$script:useCandidate=$true")
        replace(
            run,
            '        & "$folder/round.ps1"',
            '''        & "$PSScriptRoot/support/vfs.ps1" $name install
        & "$PSScriptRoot/support/launcher.ps1" $name install
        & "$folder/round.ps1"''',
        )
        replace(
            run,
            "        $failed=!",
            """        if(Test-Path "$folder/launcher/initial.json"){& "$PSScriptRoot/support/launcher.ps1" $name restore}
        $failed=!""",
        )
        replace(
            r,
            "    $launch=powershell.exe",
            r"""    Confirm-Stock
    $moHash=Get-Digest "$root/ModOrganizer.exe"
    if($moHash -ne (Read-Record "$t/support/identity.json").built_sha256){throw 'Wrong launcher'}
    Write-Record "$d/full.json" @{launcher=$moHash;usvfs='2P.1'}
    $launch=powershell.exe""",
        )
        replace(
            "support/vfs.ps1",
            r"""-or (Get-Digest "$bin\$n") -ne $idMap[$n].candidate.sha256){throw 'Changed backup or candidate'}""",
            r"""-or ($Action -eq 'install' -and (Get-Digest "$bin\$n") -ne $idMap[$n].candidate.sha256)){throw 'Changed backup or candidate'}""",
        )
        replace(
            "support/vfs.ps1",
            r"""            [IO.File]::Copy("$from\$n","$root\$n",$true)""",
            r"""            $stage="$t/$Action-$n.tmp"
            $want=if($useCandidate){$idMap[$n].candidate.sha256}else{$idMap[$n].stock.sha256}
            $old=if($useCandidate){$idMap[$n].stock.sha256}else{$idMap[$n].candidate.sha256}
            [IO.File]::Copy("$from\$n",$stage,$false)
            Assert-Idle
            if((Get-Digest $stage) -ne $want -or (Get-Digest "$root\$n") -ne $old){throw 'VFS drift'}
            [IO.File]::Replace($stage,"$root\$n","$t/$Action-$n.prior")
            if((Get-Digest "$t/$Action-$n.prior") -ne $old){throw 'VFS replaced unexpected file'}""",
        )
