from pathlib import Path
import re


def protect(files, template, resave, reload):
    def edit(file, old, new):
        key = Path(file)
        data = files[key].decode()
        if data.count(old) != 1:
            raise ValueError("Harness drift: " + file + " " + old)
        files[key] = data.replace(old, new).encode()

    slot = "SPS_Settings_" + template if resave else ""
    if reload:
        if resave or not re.fullmatch(r"B[1-9][0-9]+", reload):
            raise ValueError("Expected one valid previous save run")
        slot = "SPS_Settings_" + reload
        edit("common.ps1", "$saveFiles=@()", f"$saveFiles=@('{slot}.ess','{slot}.skse')")
        edit("round.ps1", "$env:SPS_HARNESS_SAVE,'35'", f"'{slot}','35'")
        edit(
            "round.ps1",
            "    $history=@()",
            r"""
    $source=".local/opt2p1SOURCE/B1"
    python -B -m startup.suite.harness.pair ".local/opt2p1SOURCE" "SPS_Settings_SOURCE"
    if($LASTEXITCODE){throw 'Unverified restart pair'}
    $verified=(Read-Record "$source/shutdown.json").saves_archived
    $proof=Read-Record "$source/restore.json"
    if(!(Read-Record "$source/complete.json").ready -or $proof.saves.Count -ne 2) {throw 'Prior run not complete'}
    foreach($n in $saveFiles) {
        if ((Get-Digest "$source/$n") -ne $verified[$n].sha256 -or (Get-Item "$source/$n").Length -ne $verified[$n].bytes) {throw 'Changed reload input'}
        [IO.File]::Copy("$source/$n","$saves/$n",$false)
        if ($verified[$n].sha256 -ne (Get-Digest "$saves/$n")) {throw 'Reload input copy mismatch'}
    }
    Write-Record "$t/restart-input.json" $verified
    $history=@()""".replace("SOURCE", reload),
        )
    if reload:
        edit(
            "round.ps1",
            "    $rb=$null",
            r"""
    $verified=Read-Record "$t/restart-input.json"
    foreach ($n in $saveFiles) {
        if ((Get-Digest "$saves/$n") -ne $verified[$n].sha256) {throw 'Restart input changed'}
    }
    $rb=$null""",
        )
    if resave:
        edit(
            "integrity.py",
            "k for k in live if live[k]!=end[k]",
            "k for k in live.keys() | end.keys() if live.get(k)!=end.get(k)",
        )
    if resave or reload:
        # Preserve raw enumeration in -settings.json. Pin the typed lookup sample
        # to the original spellings, separately testing every changed spelling.
        reference = reload or template
        edit(
            "settings.py",
            "            ordered=sorted(names or [])",
            """
            from pathlib import Path
            ordered=sorted(names or [])
            ref=Path(".local/opt2p1REFERENCE/B1/initial-settings.json")
            original=sorted(json.loads(ref.read_text())[group]["returned"] or [])
            raw={key.lower():key for key in ordered}
            if len(raw)!=len(ordered) or sorted(raw)!=sorted(key.lower() for key in original):
                raise ValueError("Missing, extra or ambiguous StorageUtil key")
            for key in original:
                other=raw[key.lower()]
                if key==other:
                    continue
                if not key.isascii() or not other.isascii():
                    raise ValueError("Unexpected non-ASCII change")
                values=[]
                for query in (key,other):
                    pap('sample',action='call',script='StorageUtil',function='Get'+kind+'Value',args=[who,query,missing])
                    values.append(out.pop('sample')['returned'])
                if missing in values or values[0]!=values[1]:
                    raise ValueError("StorageUtil case changed a lookup")
            ordered=original""".replace("REFERENCE", reference),
        )
        edit(
            "settings.py",
            "            for name in sample:",
            """
            # Compare all mixed-case global keys across save, reload and restart.
            sample=sorted(set(sample)|{k for k in original if owner=='global' and k!=k.lower()})
            extras={}
            for name in sample:""",
        )
        edit(
            "settings.py",
            "                checks[group]['values'][digest(name)]=digest(value)",
            """
                extras[digest(name)]=digest(value)
            checks[group]['expanded']=extras
            subset=ordered if len(ordered)<12 else [ordered[i*(len(ordered)-1)//11] for i in range(12)]
            checks[group]['values']={digest(name):extras[digest(name)] for name in subset}
            checks[group]['case_aliases']=sum(k!=raw[k.lower()] for k in original)""",
        )
    arg = " " + slot if slot else ""
    edit(
        "init.ps1",
        "$registered=@(",
        r"""
if (!(Select-String -LiteralPath "$pf/settings.ini" -Pattern '^LocalSaves=true$' -Quiet)) {throw 'Profile local saves required'}
if (!(Select-String -LiteralPath $cfg -SimpleMatch "selected_profile=@ByteArray($prof)" -Quiet)) {throw 'Wrong active profile'}
python -B -m startup.suite.harness.save_guard before $t $saves"""
        + arg
        + """
if($LASTEXITCODE){throw 'Save baseline failed'}
if($saveFiles.Count) {
    python -B -m startup.suite.harness.backup $t $saves "$env:SPS_HARNESS_BACKUP"
    if($LASTEXITCODE){throw 'Cannot verify original save copies'}
}
git rev-parse HEAD | Set-Content "$t/head.txt"
$registered=@(""",
    )
    edit(
        "round.ps1",
        "    $rb=$null",
        r"""
    python -B -m startup.suite.harness.save_guard closed $t $saves"""
        + arg
        + """
    if($LASTEXITCODE){throw 'Save close or pair verification failed'}
    $rb=$null""",
    )
    edit(
        "round.ps1",
        "    $steps=@(",
        r"""
    $null=Get-ValidatedProbe $sess
    $modules=(Get-Process -Id $sess.game_pid -ErrorAction Stop).Modules
    $winners=[ordered]@{}
    foreach($n in @($files.Keys | Where-Object { $_.EndsWith('.dll') })){
        $match=@($modules | Where-Object ModuleName -eq $n)
        if($match.Count -ne 1 -or (Get-Digest $match[0].FileName) -ne $files[$n]){throw "Incorrect loaded DLL $n"}
        $winners[$n]=@{path=$match[0].FileName;sha256=$files[$n]}
    }
    Write-Record "$d/winners.json" $winners
    $steps=@(""",
    )
    edit(
        "finish.ps1",
        "$rel=powershell.exe",
        r"""
if ((git rev-parse HEAD) -ne (Get-Content "$t/head.txt")){throw 'HEAD changed'}
if(Test-Path "$t/B1/launch.json"){
    python -B -m startup.suite.harness.save_guard restored $t $saves
    if($LASTEXITCODE){throw 'Save restore mismatch'}
}
$rel=powershell.exe""",
    )
    edit(
        "finish.ps1",
        "$recycled=@()",
        r"""
if ($saveFiles.Count -and !(Test-Path "$t/saves-closed.json")){
    foreach($n in $saveFiles) {
        if (Test-Path "$saves/$n") {throw 'Unexpected save before confirmed close. Preserve and inspect'}
    }
}
if ((Test-Path "$t/B1/launch.json") -and !(Test-Path "$t/saves-closed.json")){
    throw 'Keep recovery copies and lease until idle and save state verified'
}
$recycled=@()""",
    )
