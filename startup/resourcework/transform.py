"""Reproduce the two source-only adaptations in an isolated build tree."""
from pathlib import Path
import hashlib, json

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
BASE=ROOT/'.local/sourceCheck123'
OUT=ROOT/'.local/staging123'
PROJECTS={
    "po3_PhotoMode": [
        "powerof3/PhotoMode",
        "395a4ccea6431a36cf866ac5f4f50bde7be0ec2c"
    ],
    "po3_FloatingSubtitles": [
        "powerof3/FloatingSubtitles",
        "8e538bbe24ab3d6906a8628e4c7606f68ea07472"
    ]
}
INPUTS={
    "po3_PhotoMode": {
        "CMakeLists.txt": "787e957d337f420ac008f90cce5562b215cd25ecf1a04f220294bc4ef2f44ea2",
        "src/ImGui/Graphics.cpp": "09bc8715f899d7f1808a01e8dbb904a685b9554757ba2c19f452feea80f8ccd8",
        "src/ImGui/Graphics.h": "8c6d3f7b6a79d874ff9d873273886ff7b02f2075e80dd3780f69ddf1fb009194",
        "src/PhotoMode/Tabs/Overlays.cpp": "5ae780a303101d4a9b0f52bcc06c45ba42da202ca9fd24780e70819710b77aa8"
    },
    "po3_FloatingSubtitles": {
        "CMakeLists.txt": "0f289e8bef47efc41ca2d4b7ce53d434747bbae1e7483d8a2373f15a43c5cc4b",
        "src/Localization.h": "0dd194bb2acce6488b4f82d51f2a299081243e34a4b4b286c97508537df5541d",
        "src/Localization.cpp": "33481e7a475a0fc49b32bf51af0ed636fa16bb0dd051bee197406ddfbfa5e3e0"
    }
}
FLAVORS={'po3_PhotoMode':'ph','po3_FloatingSubtitles':'fs'}

def require(ok,msg):
    if not ok:raise ValueError(msg)

def read(path):
    return path.read_text(encoding='utf8')

def sub(s,a,b):
    require(s.count(a)==1,'unexpected upstream text '+a[:60])
    return s.replace(a,b)

def photo(src):
    cp='src/ImGui/Graphics.cpp'
    h='src/ImGui/Graphics.h'
    tab='src/PhotoMode/Tabs/Overlays.cpp'
    line='virtual bool Load(bool a_resizeToScreenRes);'
    src[h]=sub(src[h],line,line+'\n\t\tbool FinishStartupImage(bool a_resizeToScreenRes, HRESULT hr);')
    body=sub(src[cp],'\t\tbool result = false;\n\n','')
    test='\t\tif (SUCCEEDED(hr)) {\n\t\t\tif (auto renderer'
    src[cp]=sub(body,test,
        '\t\treturn FinishStartupImage(a_resizeToScreenRes, hr);\n\t}\n\n'
        '\tbool Texture::FinishStartupImage(bool a_resizeToScreenRes, HRESULT hr)\n'
        '\t{\n\t\tbool result = false;\n'+test)
    text=src[tab]
    start=text.index('\t\t\tfor (auto& files : overlays | std::views::values)')
    end=text.index('\t\t\tstd::uint32_t index = 0;',start)
    require(text[start:end].count('overlay.Load(true);')==1,'overlay loop')
    src[tab]='#include "startup/Mode.h"\n#include "startup/Decode.h"\n'+text[:start]+read(HERE/'LoadOverlays.inc')+'\n'+text[end:]
    return ['Mode.h','Ordered.h','Decode.h']

def subtitles(src):
    cp='src/Localization.cpp'
    h='src/Localization.h'
    src[h]=sub(src[h],'#pragma once','#pragma once\n#include "startup/InlineGroups.h"')
    src[h]=sub(src[h],'\tvoid ReadILStringFiles(',read(HERE/'Groups.inc')+'\n\tvoid ReadILStringFiles(')
    text=src[cp]
    start=text.index('void LocalizedSubtitles::ReadILStringFiles(')
    end=text.index('void LocalizedSubtitles::MergeDuplicateSubtitles(',start)
    compact=text[start:end].replace('ReadILStringFiles(', 'ReadCompact(').replace(
        'MultiSubtitleToIDMap&','CompactIndex&').replace('MultiIDToSubtitleMap&','CompactStrings&')
    compact=sub(compact,'[language].emplace(str);','[language].emplace(std::move(str));')
    hook='void LocalizedSubtitles::BuildLocalizedSubtitles()'
    unit=sub(text,hook,compact+read(HERE/'Resolve.inc')+'\n'+hook)
    start=unit.index('\tMultiSubtitleToIDMap multiSubtitleToID;',unit.index(hook))
    end=unit.index('\ttimer.stop();',start)
    require('MergeDuplicateSubtitles(multiSubtitleToID, multiIDToSubtitle);'in unit[start:end],'merge loop')
    src[cp]='#include "startup/Mode.h"\n'+unit[:start]+read(HERE/'BuildStrings.inc')+'\n'+unit[end:]
    return ['Mode.h','InlineGroups.h']

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def plan(name):
    require(name in FLAVORS,'unknown project')
    repo,commit=PROJECTS[name]
    dest=OUT/('src-'+FLAVORS[name])
    original=BASE/(repo.split('/')[1]+'-'+commit)
    require(dest.resolve()==dest and original.resolve()==original,'redirected source')
    report=json.loads((BASE/f'{name}-{commit}.json').read_bytes())
    require(report['sha']==commit and report['repo']==repo and
            len(report['files'])=={'ph':54,'fs':30}[FLAVORS[name]],'incomplete source coverage')
    for rel,status in report['files'].items():
        require(rel.startswith('src/') and (original/rel).resolve().is_relative_to(original),'source path')
        require(status in ['exact','lf','crlf'],'PDB mismatch')
        raw=(original/rel).read_bytes()
        value=raw if status=='exact' else raw.replace(b'\r\n',b'\n')
        if status=='crlf':value=value.replace(b'\n',b'\r\n')
        require([sha(value).upper()]==report['hashes'][rel],'source checksum '+rel)
    s={}
    for rel,pin in INPUTS[name].items():
        require(sha((original/rel).read_bytes())==pin,'template drift '+rel)
        s[rel]=read(original/rel)
    extra=photo(s) if name=='po3_PhotoMode' else subtitles(s)
    s['CMakeLists.txt']=s['CMakeLists.txt'].rstrip()+'\n\ntarget_compile_definitions(${PROJECT_NAME} PRIVATE UNICODE)\n'
    for header in extra:s['src/startup/'+header]=read(HERE/header)
    for rel,raw in s.items():
        path=dest/rel
        require(path.resolve()==path and path.is_relative_to(dest),'output redirection')
        old=read(path) if path.exists() else None
        if old==raw:continue
        if rel=='CMakeLists.txt':
            require(old and old.strip()==raw.strip(),'configuration changed')
        elif rel not in INPUTS[name]:
            require(old is None,'new header already edited '+rel)
        else:require(old==read(original/rel),'unreviewed source edits '+rel)
    return dest,s

def main():
    jobs=[plan(name)for name in FLAVORS]
    for folder,files in jobs:
        for rel,src in files.items():
            f=folder/rel
            if f.exists() and read(f)==src:continue
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes(src.encode())
        print(folder.name, len(files))

if __name__=='__main__':main()
