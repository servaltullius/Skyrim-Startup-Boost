"""Compare actual alpha.9, 2A and 2P controller calls including the flush, excluding dump I/O."""
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys
from statistics import median

from startup.usvfsOptional.alias import aliases
from startup.usvfsOptional.offline import digest, equal, replay, run
from startup.usvfsOptional2p.identity import STOCK
from startup.suite.compare_trials import require

HISTORICAL = '1b896e6a39e6d26078dcf599b9d3545a511f1eef6d39cd31ed0e9681a68ed1fc'
ARMS = ('installed', 'previous', 'candidate')


def contract(b):
    fixture = b/'fixture'
    (fixture/'a/.git').mkdir(exist_ok=True)
    (fixture/'a/.git/ignored.txt').write_text('ignored')
    cases = dict(
        missing=[('D','first','a'),('X','no-parent/child','b')],
        chain=[('D','first','a'),('D','first/0/second','b')],
        no_source=[('D','first','a'),('D','next','nonexistent')],
        flags=[('D','first','a'),('E','virtual','b'),('K','other','a/0')],
        file=[('D','first','a'),('F','first/0/File.txt','target/JunctionFile.txt'),('D','first','b')],
        clear=[('D','first','a'),('L','virtual','a'),('X','first/0/child','b'),('D','last','empty')],
        rules=[('D','first','a'),('S','virtual','a'),('D','second','a'),('T','virtual','a'),('D','third','a')],
        priority=[('D','first','a'),('D','first','b'),('C','first','b'),('D','first','a')],
    )
    output = {}
    for case,commands in cases.items():
        path = b/(case+'.tsv')
        path.write_text(''.join(f'{k}\t{fixture/d}\t{fixture/s}\n' for k,d,s in commands),
                        encoding='utf8',newline='')
        rows = []
        for arch in ('x64','x86'):
            for arm in ('installed','candidate'):
                dump = b/f'{arch}-{arm}.{case}'
                run(b/arm/f'Controller_{arch}.exe',path,dump)
                rows.append(dict(arch=arch,arm=arm,sha256=digest(dump),bytes=dump.stat().st_size))
        equal(rows)
        output[case] = rows
    return output


def measure(b, arch, arm, historical):
    dump = b/f'{arch}-{arm}.bench'
    proc = subprocess.run([b/arm/f'Controller_{arch}.exe',b/'roots.tsv',dump,
                           'historical' if historical else 'live'],check=True,timeout=90,
                           stdout=subprocess.PIPE)
    text = proc.stdout.decode('utf8','replace')
    elapsed, = re.findall(r'4405 mappings, \d+ bytes, ([\d.]+) ms',text)
    row = dict(arch=arch,arm=arm,ms=float(elapsed),bytes=dump.stat().st_size,sha256=digest(dump))
    if arm == 'candidate':
        sample, = re.findall(r'parallel bulk link: 4405 dirs scan=(\d+) ms insert=(\d+) ms free=(\d+) ms',text)
        row.update(zip(('scan_ms','insert_ms','free_ms'),map(int,sample)))
        require('bulk scan failed' not in text and 'bulk link failed' not in text, 'Batch failure')
    if historical:
        require(row['sha256']==HISTORICAL and row['bytes']==43183576, 'Historical controller drift')
    print(arch,arm,row['ms'],row.get('scan_ms'),row.get('insert_ms'),flush=True)
    return row


def benchmark(b, reference):
    result = {}
    for arch in ('x64','x86'):
        warmup = [measure(b, arch, arm, False) for arm in ARMS]
        warm = [measure(b, arch, arm, False) for arm in ARMS + ARMS[::-1]]
        equal(warmup+warm+reference)
        historical = [measure(b,arch,arm,True) for arm in ARMS]
        result[arch] = dict(warmup=warmup,warm=warm,historical=historical,
                            median_ms={arm:median(r['ms'] for r in warm if r['arm']==arm) for arm in ARMS})
    return result


def save(dest, report):
    dest.write_bytes((json.dumps(report,indent=2)+'\n').encode())


def execute(root, dest):
    b = root/'qa'
    previous = json.loads((dest.parent/'usvfsOptional2a/identity.json').read_text())
    for arm in ARMS:
        (b/arm).mkdir(exist_ok=True)
        for name in STOCK:
            source = root/arm/name
            if arm == 'previous':
                require(digest(source).upper()==previous[name]['candidate']['sha256'],'2A drift')
            shutil.copyfile(source,b/arm/name)
    for arch in ('x64','x86'):
        shutil.copyfile(b/arch/'Controller.exe',b/'previous'/f'Controller_{arch}.exe')
    for name in ('input.json','manifest.tsv'):
        shutil.copyfile(root/name,b/name)
    report = replay(b)
    save(dest/'offline.json', report)
    save(dest/'alias.json', aliases(b))
    save(dest/'contract.json', contract(b))
    # Re-evaluate the old manifest separately. The live tree gained one empty directory.
    old = root.parent/'usvfsOptional2a/manifest.tsv'
    require(digest(old)=='3bec5dfd96d2939d7c0a39f6f560b2d34464f298b7cb26c78bd7fa936acf51c7','2A input drift')
    added = set((b/'manifest.tsv').read_bytes().splitlines()) - set(old.read_bytes().splitlines())
    require(len(added)==1 and next(iter(added)).startswith(b'D\t') and
            next(iter(added)).endswith(b'\\SSEEdit Cache\\'), 'Unexpected input delta')
    history = []
    for arch in ('x64','x86'):
        for version in ('stock','candidate'):
            dump = b/f'{arch}-{version}.historical'
            row = json.loads(run(b/arch/f'tree_{version}.exe',old,'4',dump))
            history.append(dict(arch=arch,version=version,**row,sha256=digest(dump)))
    equal(history)
    require(history[0]['ops']==326778 and history[0]['sha256']==
            json.loads((dest.parent/'usvfsOptional2a/offline.json').read_text())['trees'][0]['sha256'],
            'Historical tree drift')
    save(dest/'benchmark.json',dict(trees=history,controllers=benchmark(b, report['api'])))


if __name__=='__main__':
    execute(Path(sys.argv[1]),Path(sys.argv[2]))
