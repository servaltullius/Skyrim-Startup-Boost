"""Run both real controller architectures against stock, 2P and 2P.1."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import mkdtemp


def fixtures(root):
    # Use an NTFS volume with short names enabled. Never change volume policy.
    dest = root/'dest'
    long_dir = dest/'LongDirectoryName'
    long_dir.mkdir(parents=True)
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(long_dir), buf, len(buf))
    alias = Path(buf.value).name
    if not 0 < n < len(buf) or '~' not in alias:
        raise RuntimeError('Need a test volume with a real short alias')
    other = root/'other'
    other.mkdir()
    file = other/'ok.txt'
    file.write_bytes(b'ok')
    for label, name in [('alias',alias), ('dot','foo.'), ('space','bar '), ('plain','baz')]:
        source = root/label
        child = Path('\\\\?\\'+str(source))/name
        child.mkdir(parents=True)
        (child/'data.txt').write_bytes(b'x')
        link = f'D\t{dest}\t{source}\n'
        probe = f'F\t{dest / "linked.txt"}\t{file}\n'
        yield label, link + probe
        if label == 'alias':
            yield 'clear', link + f'L\t{dest}\t{other}\nD\t{dest}\t{other}\n' + probe


def check(old, new, root):
    cases = dict(fixtures(root))
    for tsv in ('missing','chain','no_source','flags','file','clear','rules','priority','alias','roots'):
        cases['qa_'+tsv] = (old/'qa'/f'{tsv}.tsv').read_bytes()
    result = {}
    for arch in ('x64','x86'):
        for arm, folder in [('stock',old/'installed'),('2p',old/'candidate'),('2p.1',new/'candidate')]:
            exe = root/arm/f'Controller_{arch}.exe'
            exe.parent.mkdir(exist_ok=True)
            shutil.copy2(old/'qa/installed'/exe.name, exe)
            dll = f'usvfs_{arch}.dll'
            shutil.copy2(folder/dll, exe.parent/dll)
            for label, commands in cases.items():
                if arm == '2p' and label.startswith('qa_'):
                    continue
                src = root/'case.tsv'
                src.write_bytes(commands if isinstance(commands,bytes) else commands.encode())
                out = root/f'{label}-{arch}-{arm}.dump'
                run = subprocess.run([exe,src,out],capture_output=True,timeout=120)
                if run.returncode and not (arm == '2p' and label in ('alias','clear')
                                           and b'error=13' in run.stderr):
                    raise RuntimeError((label,arch,arm,run.stderr[-300:]))
                digest = hashlib.sha256(out.read_bytes()).hexdigest() if out.exists() else 'error=13'
                row = result.setdefault(label,{}).setdefault(arch,{})
                row[arm] = digest
                if arm == '2p.1' and digest != row['stock']:
                    raise ValueError((label,arch,arm,row))
                if arm == '2p' and (digest == row['stock']) != (label == 'plain'):
                    raise ValueError(('baseline not reproduced',label,arch,row))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('old','new','output'):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    tmp = Path(mkdtemp(prefix='usvfs-contract-')).resolve()
    try:
        report = check(args.old,args.new,tmp)
    finally:
        # Preserve trailing spaces and periods during cleanup as well.
        shutil.rmtree('\\\\?\\'+str(tmp))
    args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print('PASS',len(report),'cases on x64 and x86')
