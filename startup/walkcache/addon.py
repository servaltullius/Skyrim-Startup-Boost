"""Private opt-in MO2 add-on. Independent of the user's existing resource lists."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import re
import sys
import subprocess
import uuid

from startup.kit.manage import local, rooted, sha, require, write_once, digest, settings, providers, exists, json_load, access, simple
from startup.walkcache.config import material

ADDON_PIN='CATALOG_MANIFEST_DIGEST'
ADDON_DIR=Path(__file__).resolve().parent
SLOT='StartupCatalog-Local'
FILE='StartupCatalog.py'
HELPER='Inventory.exe'
TEMPLATE='catalog.py.txt'


def document_log():
    docs=ctypes.create_unicode_buffer(32768)
    result=ctypes.windll.shell32.SHGetFolderPathW(None,5,None,0,docs)
    require(result==0 and docs.value,'문서 폴더를 확인할 수 없습니다.')
    return local(rooted(Path(docs.value)),'My Games','Skyrim Special Edition','SKSE','CRDW.log')


def canonical(record):
    return json.dumps(record,sort_keys=True,ensure_ascii=True,indent=2).encode('ascii')+b'\n'


class CatalogInstall:
    def __init__(self,root,package,expected):
        self.root=rooted(root)
        self.package=rooted(package)
        self.vault=local(self.root,SLOT)
        self.receipt=local(self.vault,'active.json')
        self.plugins=local(self.root,'plugins')
        self.module=local(self.plugins,FILE)
        self.compiled=local(self.plugins,'__pycache__')
        manifest=local(self.package,'catalog.json')
        require(sha(manifest)==expected,'구성 파일이 달라졌습니다.')
        self.meta=json_load(manifest)
        self.pin=expected
        require(self.meta['version']==1,'지원하지 않는 형식입니다.')
        require(self.plugins.is_dir(),'MO2 플러그인 폴더가 없습니다.')

    def auxiliary(self):
        sources={}
        for leaf in (TEMPLATE,HELPER):
            b=local(self.package,leaf).read_bytes()
            require(digest(b)==self.meta['files'][leaf],f'패키지 해시 불일치 {leaf}')
            sources[leaf]=b
        return sources

    def empty_slot(self):
        require(not exists(self.receipt),'이미 설치된 상태이거나 복원이 필요합니다.')
        name=Path(FILE).stem.casefold()
        for base in (self.plugins,self.compiled):
            if exists(base):
                require(base.is_dir() and not any(f.name.casefold().startswith(name) for f in base.iterdir()),
                        '같은 이름의 플러그인이나 바이트 코드가 있습니다.')

    def validate(self,profile):
        require(settings(self.root)[0]==profile,'선택한 프로필이 바뀌었습니다.')
        installed=self.meta['tested']
        instance=self.root
        game=local(instance,'Stock Game')
        for leaf in ('ModOrganizer.exe','usvfs_x64.dll','SkyrimSE.exe'):
            source=local(game if leaf=='SkyrimSE.exe' else instance,leaf)
            require(sha(source)==installed[leaf],f'시험한 빌드와 다릅니다. {leaf}')
        watch=('CRDW.dll','CRDW.ini')
        incoming=providers(instance,profile,watch)
        for name in watch:
            require(name in incoming and sha(incoming[name])==installed[name],f'확인된 원본이 필요합니다. {name}')
        return incoming['CRDW.ini']

    def payload(self,record):
        key=record['id']
        require(re.fullmatch('[a-f0-9]{32}',key) and simple(record['profile'])
                and self.pin==record['manifest'] and str(self.root)==record['instance'],'복원 기록이 다릅니다.')
        directory=local(self.vault,key)
        storage=local(directory,'state')
        binary=local(directory,HELPER)
        profile=local(self.root,'profiles',record['profile'])
        game=local(self.root,'Stock Game')
        opts=dict(instance=str(self.root),profile=str(profile),game=str(game),binary=str(binary),storage=str(storage),
                  ini=self.meta['tested']['CRDW.ini'].lower(),sha256=self.meta['files'][HELPER].lower(),
                  log=record['log'],max_versions=2,audit=True)
        sources=self.auxiliary()
        marker=b'SETTINGS = None'
        require(sources[TEMPLATE].count(marker)==1,'스크립트 형식 오류')
        raw=sources[TEMPLATE].replace(marker,b'SETTINGS = '+ascii(opts).encode('ascii'))
        compile(raw,FILE,'exec')
        return directory,storage,binary,sources[HELPER],raw

    def prepare(self,profile,log):
        self.empty_slot()
        cfg=self.validate(profile)
        require(log.name.lower()=='crdw.log' and log.is_absolute() and
                log.parent.is_dir() and log.parent.resolve()==log.parent,'원본 CRDW 로그 위치가 필요합니다.')
        record=dict(id=uuid.uuid4().hex,instance=str(self.root),profile=profile,log=str(log),manifest=self.pin)
        folder,state,binary,exe,src=self.payload(record)
        require(not exists(folder),'기존 시험 경로가 있습니다.')
        material(cfg.read_bytes(),state/'trees'/('f'*64)/'two'/'list',b'LOAD')
        record['plugin']=digest(src)
        return record

    def enable(self,profile,log):
        record=self.prepare(profile,log)
        folder,state,binary,exe,src=self.payload(record)
        self.vault.mkdir(exist_ok=True)
        folder.mkdir()
        state.mkdir()
        write_once(binary,exe)
        require(sha(binary)==self.meta['files'][HELPER],'저장한 실행 파일 해시 오류')
        # A unique record precedes the single visible change. Never replace an existing plugin.
        self.empty_slot()
        require(settings(self.root)[0]==profile,'적용 중 프로필이 바뀌었습니다.')
        write_once(self.receipt,canonical(record))
        stage=local(folder,FILE)
        write_once(stage,src)
        require(sha(stage)==record['plugin'],'저장한 플러그인 해시 오류')
        move_new(stage,self.module)
        return self.verify()

    def read_active(self):
        record=json_load(self.receipt)
        folder,state,binary,exe,src=self.payload(record)
        require(record['plugin']==digest(src) and folder.is_dir() and state.is_dir(),'설치 경로 또는 기록 불일치')
        return record,folder,state,binary

    def verify(self):
        record,folder,state,binary=self.read_active()
        require(sha(self.module)==record['plugin'] and sha(binary)==self.meta['files'][HELPER],
                '설치 파일이 변경됐습니다.')
        self.validate(record['profile'])
        return record

    def restore(self):
        # A profile or mod may have changed since installation. Only our own files are moved.
        record,folder,state,binary=self.read_active()
        pending=[]
        if exists(self.module):
            require(sha(self.module)==record['plugin'],'플러그인이 수정돼 복원을 중단합니다.')
            info=self.module.stat()
            if exists(self.compiled):
                for f in self.compiled.iterdir():
                    if not f.name.casefold().startswith('startupcatalog.'):continue
                    p=local(self.compiled,f.name)
                    require(re.fullmatch(r'StartupCatalog\.cpython-312(?:\.opt-[12])?\.pyc',p.name)
                            and p.is_file() and 16<=p.stat().st_size<262144,'다른 플러그인 캐시를 발견했습니다.')
                    head=p.read_bytes()[:16]
                    require(int.from_bytes(head[4:8],'little')==0 and
                            int.from_bytes(head[8:12],'little')==info.st_mtime_ns//1_000_000_000 and
                            int.from_bytes(head[12:16],'little')==info.st_size,'바이트 코드 출처 확인 실패')
                    pending.append((p,local(folder,p.name)))
            pending.append((self.module,local(folder,'recovered.py')))
        pending.append((self.receipt,local(folder,'restored.json')))
        require(all(not exists(dest) for _,dest in pending),'기존 복원 기록이 있습니다.')
        for src,dst in pending:
            if src==self.module:require(sha(src)==record['plugin'],'플러그인 재확인 실패')
            move_new(src,dst)
        require(not exists(self.receipt) and not exists(self.module),'복원 상태를 확인하세요.')
        return record


def move_new(source,destination):
    require(not exists(destination) and source.is_file(),'기존 파일을 대체할 수 없습니다.')
    # MoveFile on Windows is no-replace, including the race after the check above.
    if os.name!='nt':
        raise OSError('Windows에서만 적용할 수 있습니다.')
    source.rename(destination)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=('check','enable','verify','restore'))
    p.add_argument('--root',type=Path)
    a=p.parse_args()
    require(sys.platform=='win32' and sys.version_info>=(3,11),'Windows와 Python 3.11 이상이 필요합니다.')
    if not a.root:
        from tkinter import Tk,filedialog
        window=Tk()
        window.withdraw()
        folder=filedialog.askdirectory(parent=window,title='ModOrganizer.exe가 있는 폴더 선택',mustexist=True)
        window.destroy()
        if not folder:
            print('취소했습니다.')
            return
        a.root=Path(folder)
    installer=CatalogInstall(a.root,ADDON_DIR,ADDON_PIN)
    if a.action in ('restore','verify'):
        profile=installer.read_active()[0]['profile']
    else:
        profile=settings(installer.root)[0]
    with access(installer.root,a.action in ('enable','restore'),profile):
        if a.action=='check':
            record=installer.prepare(profile,document_log())
            msg='이 프로필에서 추가 모듈을 설치할 수 있습니다.'
        elif a.action=='enable':
            record=installer.enable(profile,document_log())
            msg='설치했습니다. 같은 프로필에서 두 번 정상 종료한 뒤 다음 시작부터 조건이 맞으면 목록을 재사용합니다.'
        elif a.action=='verify':
            record=installer.verify()
            msg='설치 파일과 의존성을 확인했습니다. 목록 사용 여부는 실행 기록에서 확인하세요.'
        else:
            record=installer.restore()
            msg='MO2에서 플러그인을 회수했습니다. 전용 기록과 생성된 목록은 보존했습니다.'
    print(profile)
    print(msg)
    if a.action!='check':print(installer.vault/record['id']/'state')


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,UnicodeError,RuntimeError,KeyError,TypeError,subprocess.SubprocessError) as e:
        print(f'중단했습니다. {e}',file=sys.stderr)
        sys.exit(1)
