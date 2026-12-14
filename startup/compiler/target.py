"""Create a process-local training configuration and verify the SDK runtime."""
import argparse
from pathlib import Path
import hashlib
import json
import os
import re

ROOT=Path(__file__).resolve().parents[2]
PRIVATE=ROOT/'.local'


def fingerprint(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest().upper()


def need(ok,message):
    if not ok:raise ValueError(message)


def regular(path,folder=False):
    need(path.is_absolute() and path.resolve(strict=True)==path and
         not (getattr(path.lstat(),'st_file_attributes',0)&0x400) and
         (path.is_dir() if folder else path.is_file()),'input path')
    return path


def source(info):
    def literal(key):
        value=info[key]
        need(value.isascii() and not any(x in value for x in ('"','\0','\n','\r')),'build path')
        return 'L'+json.dumps(value)
    raw=bytes.fromhex(info['sha256'])
    need(len(raw)==32,'fingerprint')
    return '\n'.join(('#pragma once','#include <array>','namespace startup::compiler {',
        'inline constexpr wchar_t output[] = '+literal('output')+';',
        'inline constexpr wchar_t runtimeLibrary[] = '+literal('library')+';',
        'inline constexpr wchar_t gameRoot[] = '+literal('game')+';',
        'inline constexpr std::array<unsigned char,32> expected{'+','.join('0x%02x'%x for x in raw)+'};',
        '}',''))


def build(home,game,sha):
    need(home.parent==PRIVATE and re.fullmatch('[A-Za-z][A-Za-z0-9_]+',home.name),'workspace')
    home.mkdir(exist_ok=True)
    regular(home,True)
    base=Path(os.environ['VCToolsInstallDir']).resolve(strict=True)
    need(Path(os.environ['ProgramFiles']) in base.parents and 'MSVC' in base.parts,'toolchain')
    lib=regular(base/'bin/Hostx64/x64/pgort140.dll')
    need(fingerprint(lib)==sha.upper(),'unsupported runtime')
    regular(game/'SkyrimSE.exe')
    need(not os.environ.get('VCPROFILE_PATH'),'preexisting profile output')
    out=home/'counters'
    info=dict(game=str(regular(game,True)),library=str(lib),sha256=fingerprint(lib),output=str(out))
    contents=source(info)
    out.mkdir()
    with (home/'TrainingTarget.h').open('x',encoding='ascii',newline='\n') as f:f.write(contents)
    with (home/'runtime.json').open('x',encoding='utf8') as f:json.dump(info,f,indent=2)
    return info


def check(home):
    regular(home,True)
    info=json.loads(regular(home/'runtime.json').read_text('utf8'))
    need(home.parent==PRIVATE and info['output']==str(home/'counters'),'profile folder')
    regular(home/'counters',True)
    need(fingerprint(regular(Path(info['library'])))==info['sha256'] and
         regular(home/'TrainingTarget.h').read_text('ascii')==source(info),'runtime proof')
    return info


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('home',type=Path)
    p.add_argument('--game',type=Path)
    p.add_argument('--sha')
    a=p.parse_args()
    if a.game or a.sha:build(a.home.absolute(),a.game,a.sha)
    print('runtime verified',check(a.home.absolute())['sha256'])
