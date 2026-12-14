"""Read-only prerequisite audit across MO2 profiles. No profile switching or installs.

Reads only this workspace's previously verified package manifests. Reports no local
names or paths. Estimates neither compatibility during play nor time saved.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from zipfile import ZipFile
from .manage import (VAULT, VFS, VIRTUAL, access, digest, exists, json_load, local,
                     providers, require, rooted, settings, sha, simple)

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = {'common': 'commonLayer', 'full': 'earlyViews'}


def package(source, *, base=ROOT):
    proof = json_load(base/'verification'/source/'package.json')
    require(simple(proof['archive']), 'archive name')
    archive = local(base, 'dist', proof['archive'])
    require(sha(archive)==proof['sha256'], 'archive changed')
    with ZipFile(archive) as z:
        names = z.namelist()
        require(len(set(names))==len(names), 'duplicates')
        raw = z.read('manifest.json')
        require(digest(raw)==proof['manifest'], 'manifest changed')
        data = json.loads(raw)
        require(data['schema']==1 and set(data['prior'])==set(VFS), 'manifest shape')
        for key, item in data['payload'].items():
            require(simple(key) and digest(z.read('payload/'+key))==item['sha'], 'payload')
        require(all(simple(k) for name in ('blocked','dependencies','required','loader')
                    for k in data[name]),'invalid filename')
    return data


def rules(data):
    deps = data['required'] | data['dependencies']
    files = set(data['payload'])-set(VFS)
    blocked = set(data['blocked']) | (files - set(deps))
    require(not blocked.intersection(deps), 'conflicting conditions')
    return deps, blocked


def assess(data, provided, game, occupied):
    """Values are checksums for the files that win in this profile."""
    required, blocked = rules(data)
    missing = sorted(k for k in required if k not in provided)
    mismatch = sorted(k for k in required if k in provided and provided[k]!=required[k])
    loader = sorted(k for k,h in data['loader'].items() if game.get(k)!=h)
    clash = sorted((blocked & set(provided)) | (set(data['payload']) & set(occupied)))
    return dict(passed=not (missing or mismatch or loader or clash),missing=missing,
                different=mismatch,loader=loader,conflicts=clash,
                matching_dependencies=sum(provided.get(k)==h for k,h in data['dependencies'].items()))


def inspect(base, *, clients=False):
    root = rooted(base)
    selected, original = settings(root)
    specs = {label:package(source) for label,source in PACKAGES.items()}
    if clients:
        specs['clients']=package('portableClients')
    check = specs['common']
    require(all(check[k]==s[k] for s in specs.values() for k in ('prior','runtime','mo2','required','loader')),
            'packages have different base requirements')
    watch = set().union(*(set(dep) | block for dep,block in map(rules,specs.values())))
    loaders = set(check['loader'])
    with access(root,False,selected):
        def fixed():
            require(settings(root)==(selected, original), 'configuration changed')
            require(not exists(local(root,VAULT,'active')), 'active installation')
            require(sha(local(root,'ModOrganizer.exe'))==check['mo2'] and
                    sha(local(root,'Stock Game','SkyrimSE.exe'))==check['runtime'], 'wrong base')
            require(all(sha(local(root,k))==v for k,v in check['prior'].items()), 'wrong VFS')
            require(local(root,*VIRTUAL.parts).is_dir(), 'no overwrite plugin folder')
        fixed()
        occupied = {k for data in specs.values() for k in set(data['payload'])-set(VFS)
                    if exists(local(root,*VIRTUAL.parts,k))}
        profiles = local(root,'profiles')
        candidates = [f.name for f in profiles.iterdir()
                      if simple(f.name) and (f/'modlist.txt').is_file() and (f/'plugins.txt').is_file()]
        require(selected in candidates, 'no active profile')
        rows, errors = [], Counter()
        for name in sorted(candidates):
            row = dict(selected=name==selected)
            try:
                source = local(root,'profiles',name,'modlist.txt')
                before = source.read_bytes()
                row['plus_rows'] = sum(r.startswith('+') for r in before.decode('utf-8-sig').splitlines())
                files = providers(root,name,watch)
                game = providers(root,name,loaders,game_root=True)
                hash_inputs = {k:sha(v) for k,v in files.items()
                               if any(k in rules(data)[0] for data in specs.values())}
                files = dict.fromkeys(files,'') | hash_inputs
                game = {k:sha(v) for k,v in game.items()}
                for label,data in specs.items():
                    row[label] = assess(data, files, game, occupied)
                require(source.read_bytes()==before,'profile changed')
            except (OSError,ValueError) as exc:
                if name==selected: raise
                reason = ('missing_enabled_folder' if str(exc).startswith('활성 모드 폴더 누락 ')
                          else 'changed_list' if str(exc)=='profile changed' else type(exc).__name__)
                errors[reason]+=1
                row = dict(selected=False,unknown=reason,plus_rows=row.get('plus_rows'))
            rows.append(row)
        fixed()
    return dict(launched=False, installed=False, profiles=len(rows), unknown=dict(errors),
                passed={k:sum(bool(r.get(k,{}).get('passed')) for r in rows) for k in specs},
                mod_dependencies={k:len(v['dependencies']) for k,v in specs.items()},
                rows=sorted(rows,key=lambda r:(not r['selected'],r['plus_rows'] or 0)))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mo2',type=Path)
    cli.add_argument('--clients',action='store_true')
    args=cli.parse_args()
    print(json.dumps(inspect(args.mo2,clients=args.clients),indent=2,ensure_ascii=False))
