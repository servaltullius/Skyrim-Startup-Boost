"""Optional Root Builder participant, supplied to an already loaded MO2 organizer."""

def startup_root_dirs(owner,original):
    # No persistent answers. This property exists in this MO2 process only.
    import hashlib,json,os,time
    from PyQt6.QtCore import QCoreApplication
    app=QCoreApplication.instance()
    if app is None:return None
    wire='SkyrimCatalogCurrentProfile1'
    token=app.property(wire)
    if not token or not isinstance(token,str) or token[:1]!='{':return None
    request=json.loads(token)
    if request.get('mode') not in ('try','check'):return None
    org=owner._organiser
    if (Path(org.profilePath())!=Path(request['profile']) or
            Path(org.modsPath())!=Path(request['mods'])):return None
    start=time.perf_counter()
    runtime=org.modList()
    names=list(runtime.allModsByProfilePriority())
    base=Path(owner._strings.moModsPath)
    if not base.is_absolute() or base!=Path(org.modsPath()) or not names:return None
    folders=[]
    flags=[]
    active=mobase.ModState.ACTIVE
    prefix=str(base)+os.sep
    for name in names:
        if (not name or name in ('.','..') or ':' in name or '/' in name or '\\' in name or
                name.encode('utf-16','surrogatepass').decode('utf-16')!=name):
            return None
        enabled=bool(runtime.state(name)&active)
        flags.append('1' if enabled else '0')
        if enabled:
            # Avoid Path allocation and the Qt settings getter for every miss.
            path=prefix+name+os.sep+'Root'
            try:
                os.stat(path)
            except FileNotFoundError:
                continue
            # Preserve pathlib behavior for links, junctions, inaccessible
            # entries and names with a noncanonical spelling.
            target=base/name/'Root'
            if str(target)!=path or not target.exists():return None
            folders.append(path)
    spent=time.perf_counter()-start
    if request['mode']=='check':
        verified=original()
        if verified!=folders:return verified
        folders=verified
    if app.property(wire)!=token or Path(org.profilePath())!=Path(request['profile']) or Path(org.modsPath())!=Path(request['mods']):
        return None
    result=dict(context=token,at=time.perf_counter(),seconds=spent,
        names=hashlib.sha256(json.dumps(names,ensure_ascii=True).encode('ascii')).hexdigest(),
        mask=hashlib.sha256((token+''.join(flags)).encode('ascii')).hexdigest(),
        bits=''.join(flags),count=len(folders),
        roots=hashlib.sha256(json.dumps(folders,ensure_ascii=True).encode('ascii')).hexdigest())
    app.setProperty(wire+'Result',json.dumps(result,ensure_ascii=True))
    return folders
