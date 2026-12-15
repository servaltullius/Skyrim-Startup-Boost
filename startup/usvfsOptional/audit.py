"""Compare the final inventory with the one captured before the tool smoke tests."""
import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import re

from startup.mo2.inventory import snapshot
from startup.suite.compare_trials import load, require
from startup.usvfsOptional.offline import digest


def recent_writes(before, after, root, cutoff):
    """TSV rows contain paths only. Stat surviving files, excluding new log names."""
    checked = Counter()
    types = Counter()
    overwrite = {}
    mods_prefix = str(root/'mods') + os.sep
    overwrite_prefix = str(root/'overwrite') + os.sep
    for row in after:
        if row not in before or not row.startswith(b'F\t'):
            continue
        source = row.decode().split('\t')[-1]
        if source.startswith(mods_prefix):
            checked['mods'] += 1
            if os.stat(source).st_mtime >= cutoff:
                types[Path(source).suffix] += 1
        elif source.startswith(overwrite_prefix):
            checked['overwrite'] += 1
            mtime = os.stat(source).st_mtime
            if mtime >= cutoff:
                relative = Path(source).relative_to(root/'overwrite').as_posix()
                overwrite[relative] = datetime.fromtimestamp(mtime).astimezone().isoformat()
    return dict(active_mod_files_checked=checked['mods'],
                recent_active_mod_writes=sum(types.values()),
                recent_types=dict(sorted(types.items())),
                existing_overwrite_files_checked=checked['overwrite'],
                recent_overwrite_writes=len(overwrite),
                overwrite_mtimes=dict(sorted(overwrite.items())))


def audit(b, root, smoke, output, *, replay=False):
    initial=load(b/'input.json')
    first=b/'manifest.tsv'
    require(initial['manifest']==digest(first),'Changed initial manifest')
    if replay:
        archived=load(b/'audit-final.json')
        final=archived['after']
        require(archived['before']==initial and final['manifest']==digest(output),
                'Changed archived inventory')
    else:
        final=snapshot(root,initial['profile'],output)
    require(initial['modlist']==final['modlist'],'Changed active mod list')
    before=set(first.read_bytes().splitlines())
    after=set(output.read_bytes().splitlines())
    cutoff=datetime.fromisoformat(load(smoke/'smoke86/launch.json')['mo']).timestamp()
    changes={}
    log_names={}
    for label,items in [('removed',before-after),('added',after-before)]:
        log_names[label]=[]
        for row in items:
            file=Path(row.decode().split('\t')[-1])
            require(file.parent==root/'overwrite/UpscalerBasePlugin/Apex Neural Rendering FG/dlssg'
                    and re.fullmatch(r'nr_fg-\d{8}-\d{6}\.log',file.name), 'Unexpected inventory drift')
            log_names[label].append(file.name)
        log_names[label].sort()
        changes[label]=len(items)
    require(not (root/'mods/TAKEALOOK - SSEDIT Output/SSEEdit Cache').exists(),'Tool-created folder')
    require(not load(smoke/'cache-release.json')['locked'],'Cleanup lease retained')
    return dict(before=initial,after=final,
                mtime_cutoff=datetime.fromtimestamp(cutoff).astimezone().isoformat(),
                **recent_writes(before,after,root,cutoff),
                prior_full_file_hashes_available=False,
                empty_editor_cache_absent=True,
                rotated_upscaler_logs=changes,upscaler_log_names=log_names,locked=False)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base',type=Path)
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--replay',action='store_true',
                        help='Use archived final inventory and read current filesystem mtimes')
    args = parser.parse_args()
    result = audit(args.base,Path('G:/TAKEALOOK'),Path('.local/opt2bSmoke'),args.manifest,
                   replay=args.replay)
    print(json.dumps(result,indent=2))
    if (result['recent_active_mod_writes'] or result['recent_overwrite_writes']
            or any(result['rotated_upscaler_logs'].values())):
        raise SystemExit('Review mods and overwrite changes. Full restoration is not established.')
