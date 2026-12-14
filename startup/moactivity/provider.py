"""Per-call query for MO2 Root paths. Kept independent of the trial recorder."""

def startup_root_dirs(owner,active,stats):
    import os
    from pathlib import Path
    org=owner._organiser
    base=Path(owner._strings.moModsPath)
    if not base.is_absolute() or base!=Path(org.modsPath()):return None
    runtime=org.modList()
    names=runtime.allModsByProfilePriority()
    if not names:return None
    prefix=str(base)+os.sep
    result=[]
    seen=0
    for name in names:
        # Only skip an ordinary absent child. Unknown spelling, Windows device
        # syntax, path length and filesystem errors go through the original.
        if (not name or name[-1] in '. ' or any(x in name for x in ('/', '\\', ':', '\0'))
                or name.encode('utf-16','surrogatepass').decode('utf-16')!=name):
            return None
        path=prefix+name+os.sep+'Root'
        try:
            os.stat(path)
        except FileNotFoundError:
            continue
        except (OSError,ValueError):
            return None
        # Keep ordinary files named Root and symlink semantics. For a hit,
        # use a fresh state from the live profile and the real Path predicate.
        target=base/name/'Root'
        if str(target)!=path:return None
        seen+=1
        if runtime.state(name)&active:
            if not target.exists():return None
            result.append(str(target))
    stats.update(names=len(names),queried=seen)
    return result
