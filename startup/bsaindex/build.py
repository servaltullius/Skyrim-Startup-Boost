"""Build a complete private PGLite client against the same #115 inputs, including its PCH."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from startup.bsaindex.prepare import files, LIB, IMPL
from startup.compiler.rebuild import (PRIVATE, load, write, need, digest, buildtool,
                                      check_graph, invoke, verify_binary)

BASE = PRIVATE / 'trained84/pg'
OLD = PRIVATE / 'pathBatch115b'
PIN = 'DBB803483EF593AD18C8B1267B38B3D4F3D248A0BF4A1A70CAFB6D41EBB1253E'


def build(name, jobs, resume=False):
    need(re.fullmatch(r'[a-zA-Z0-9_-]+', name) and 1 <= jobs <= 5, 'build parameters')
    folder = PRIVATE / name
    need(folder.resolve() == folder and folder.exists() == resume, 'new or explicitly resumed build only')
    need(digest(BASE/'build.json') == 'A90E3C532C6FE34E86C2C16385D471E83235B995E323B2D67BE7D9E7063F89B8'
         and digest(OLD/'optimized/plan.json') == '9B2ED50EF2F30057C700C3FAE30879F0D6F462B0B6BE23D7DA7EA46D93545AC3',
         'changed graph')
    graph = load(BASE/'build.json')
    previous = load(OLD/'optimized/plan.json')
    check_graph(graph)
    oldDll = OLD/'optimized/PGLite.dll'
    need(digest(oldDll) == PIN, 'previous client')
    for leaf, sha in previous['source'].items():
        need(digest(OLD/'source'/leaf) == sha, 'previous overlay')
    pgd = BASE/'profile-sample/PGLite.pgd'
    need(digest(pgd) == previous['database'], 'training digest')
    source, out = folder/'source', folder/'optimized'
    folder.mkdir(exist_ok=resume)
    out.mkdir(exist_ok=resume)
    fixture = files()
    for leaf, content in fixture.items():
        path = source/leaf
        need(path.resolve() == path and source in path.parents, 'source path')
        path.parent.mkdir(exist_ok=True, parents=True)
        if not resume:
            with path.open('xb') as stream:
                stream.write(content)
        need(path.read_bytes() == content, 'modified output ' + leaf)
    need({p for p in source.rglob('*') if p.is_file()} == {source/k for k in fixture}, 'foreign source')
    hashes = {k: digest(source/k) for k in fixture}
    database = out/pgd.name
    if not resume:
        with database.open('xb') as f:
            f.write(pgd.read_bytes())
    exe = out/oldDll.name
    target = lambda arg: arg.replace(str(BASE)+'\\', str(out)+'\\')
    overlays = {Path(row[-1]).name: row[-1] for row in previous['units']}
    overlays[IMPL.name] = str(source/IMPL.name)
    seen = []
    units = []
    for unit in graph['units']:
        cmd = [target(s) for s in unit['command']]
        buildtool(cmd[0], 'cl.exe')
        index = cmd.index('-I' + str(LIB/'include'))
        cmd[index] = '-I' + str(source/'include')
        need(not any(str(LIB/'include') in s for s in cmd), 'stale header search path')
        base = Path(cmd[-1]).name
        if base in overlays:
            seen.append(base)
            cmd[-1] = overlays[base]
        units.append(dict(command=cmd, output=target(unit['output']), pch=unit['pch'], name=base))
    need(sorted(seen) == sorted(overlays), 'overlay source set')
    archives = []
    for arc in graph['archives']:
        cmd = [target(s) for s in arc['command']]
        buildtool(cmd[0], 'lib.exe')
        archives.append(dict(command=cmd, output=target(arc['output'])))
    link = [target(s) for s in graph['link']] + [
        '/OUT:'+str(exe), '/IMPLIB:'+str(exe.with_suffix('.lib')),
        '/PDB:'+str(exe.with_suffix('.pdb')), '/USEPROFILE:PGD='+str(database)]
    buildtool(link[0], 'link.exe')
    plan = dict(source=hashes, units=units, archives=archives, link=link, prior=PIN, database=previous['database'])
    if resume:
        need(load(out/'plan.json') == plan, 'resume requires identical graph')
    else:
        write(out/'plan.json', plan)

    def run(info):
        obj = Path(info['output'])
        need(obj.parent == out and obj.resolve() == obj, 'object location')
        invoke(info['command'], obj, Path(graph['project']), obj.with_suffix('.log'), resume)
        print(obj.name, end=' ', flush=True)

    # Build the changed implementation first. All clients see the same header.
    for unit in units:
        if unit['name'] == IMPL.name or unit['pch']:
            run(unit)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(run, [u for u in units if u['name'] != IMPL.name and not u['pch']]))
    for lib in archives:
        run(lib)
    need(digest(database) == previous['database'], 'expected unchanged private profile')
    invoke(link, exe, out, out/'link.log', resume)
    log = (out/'link.log').read_bytes()
    hit = re.search(rb'(\d+) of (\d+) functions \(([\d.]+)%\) were optimized using profile data', log)
    need(hit and int(hit[1]) > 0 and float(hit[3]) >= 95, 'coverage')
    check_graph(graph)
    need(digest(pgd) == previous['database'] and digest(oldDll) == PIN
         and hashes == {k: digest(source/k) for k in fixture}, 'build input drift')
    proof = verify_binary(oldDll, exe, False)
    proof.update(functions=[int(hit[1]), int(hit[2])], sources=hashes, profile_input=previous['database'])
    write(out/'image.json', proof)
    print('\n', proof['sha256'], proof['functions'])


if __name__ == '__main__':
    if len(sys.argv) not in (3, 4) or (len(sys.argv) == 4 and sys.argv[3] != '--resume'):
        raise ValueError('folder jobs [--resume]')
    build(sys.argv[1], int(sys.argv[2]), len(sys.argv) == 4)
