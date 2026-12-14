"""Manage the exact, local Skyrim startup trial. Default action is read-only."""
from __future__ import annotations
import argparse
import contextlib
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time
import uuid

HERE=Path(__file__).resolve().parent
VFS=('usvfs_x64.dll','usvfs_x86.dll','usvfs_proxy_x64.exe','usvfs_proxy_x86.exe')
VIRTUAL=Path('overwrite/SKSE/Plugins')
VAULT='StartupKit-Backups'
MODES=('tested','core','vfs')
PATTERN=re.compile(rb'(?m)^RootBuilder\\exclusions="([^"\r\n]+)"(?=\r?$)')
FILTER=b'r:(?i)^screenshot[0-9]+[.]png$'
LOCK_HASH='E20672D0617E4A2877CEDCA9C726F7A4A2560FF24026F726C247F10D30D499A4'
# In the standalone kit this is filled by the deterministic packer.
PIN='REPLACE_WITH_MANIFEST_DIGEST'


def require(condition,why):
    if not condition:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest().upper()


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest().upper()


def exists(p):
    return os.path.lexists(p)


def simple(s):
    return isinstance(s,str) and s and s not in ('.','..') and not s.endswith((' ','.')) and not re.search(r'[\/\\:*?"<>|\0-\x1F]',s)


def local(root,*parts):
    p=root
    for name in parts:
        require(simple(name),'지원하지 않는 파일 이름')
        p=p/name
        if exists(p):
            a=p.lstat()
            require(not stat.S_ISLNK(a.st_mode) and not (getattr(a,'st_file_attributes',0)&0x400),
                    f'링크 또는 재분석 지점 발견. 직접 확인 필요 {p}')
            require(not stat.S_ISREG(a.st_mode) or a.st_nlink==1,f'공유 하드 링크 {p}')
    return p


def rooted(p):
    require(p.is_dir() and p.resolve().is_absolute() and p.resolve().parent!=p.resolve(),'올바른 MO2 폴더가 필요합니다.')
    return p.resolve()


def json_load(p):
    return json.loads(p.read_text('utf-8-sig'))


def write_once(path,data):
    with path.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def item(data,key):
    rows=re.findall(rb'(?m)^'+re.escape(key)+rb'=(.*?)\r?$',data)
    require(len(rows)<=1,'MO2 설정에 같은 항목이 여러 개 있습니다.')
    val=rows[0].strip() if rows else b''
    if val.startswith(b'@ByteArray(') and val.endswith(b')'):
        val=val[11:-1]
        val=re.sub(rb'\\x([0-9a-fA-F]{1,2})|\\\\',lambda m:bytes([int(m[1],16)]) if m[1] else b'\\',val)
    return val.decode('utf8')


def photo_line(data):
    rows=list(PATTERN.finditer(data))
    require(len(rows)==1,'지원하지 않는 Root Builder 설정입니다. 자동으로 바꾸지 않습니다.')
    return rows[0].group()


def add_filter(line):
    require(FILTER not in line,'이미 같은 제외 규칙이 있습니다.')
    return line[:-1]+b','+FILTER+b'"'


def ensure_idle():
    require(sys.platform=='win32','이 도구는 Windows에서 실행하세요.')
    system=Path(os.environ['SystemRoot'])/'System32'
    # Report only target applications; never log the user's process list.
    names={r[0].lower() for r in csv.reader(subprocess.check_output(
        [str(system/'tasklist.exe'),'/FO','CSV','/NH'],creationflags=subprocess.CREATE_NO_WINDOW
        ).decode('mbcs',errors='replace').splitlines()) if r}
    require(bool(names & {'tasklist.exe','system','system idle process'}),'프로세스 확인 실패')
    users=names & {'modorganizer.exe','skyrimse.exe','skse64_loader.exe','usvfs_proxy_x64.exe','usvfs_proxy_x86.exe'}
    require(not users,'먼저 종료하세요. '+', '.join(sorted(users)))


@contextlib.contextmanager
def access(root,change,profile):
    ensure_idle()
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    f=local(root,'TOOLS','mo2-lock.ps1')
    def invoke(*args):
        result=subprocess.run([str(ps),'-NoProfile','-File',str(f),*args],
                    capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        require(result.returncode==0,'공용 잠금을 사용할 수 없습니다. 진행 중인 게임 또는 다른 작업을 확인하세요.')
        return json.loads(result.stdout.decode('utf8',errors='replace'))
    lease=None
    if exists(f):
        require(sha(f)==LOCK_HASH,'공용 잠금 도구 버전이 다릅니다.')
        if change:
            r=invoke('acquire','-Owner',f'StartupKit-{os.getpid()}','-Purpose','Local installation or restoration','-Profile',profile)
            require(r.get('acquired'),'공용 잠금 실패')
            lease=r['lock']['id']
        else:
            status=invoke('status')
            require(not status.get('lock') and not status.get('locked'),'다른 작업이 공용 잠금을 사용하고 있습니다.')
    try:
        ensure_idle()
        yield
    finally:
        if lease:
            require(invoke('release','-Id',lease).get('released'),'공용 잠금 해제 실패')


def settings(root):
    p=local(root,'ModOrganizer.ini')
    data=p.read_bytes()
    profile=item(data,b'selected_profile')
    require(simple(profile) and item(data,b'gameName')=='Skyrim Special Edition','MO2 Skyrim SE 프로필을 확인할 수 없습니다.')
    for key in (b'base_directory',b'profiles_directory',b'mods_directory',b'overwrite_directory'):
        value=item(data,key)
        suffix={b'base_directory':'',b'profiles_directory':'profiles',b'mods_directory':'mods',b'overwrite_directory':'overwrite'}[key]
        if value:
            require(Path(value.replace('%BASE_DIR%',str(root))).resolve()==(root/suffix).resolve(),f'기본 폴더가 아닌 설정입니다. {key.decode()}')
    game=Path(item(data,b'gamePath'))
    require(game.is_absolute() and game.resolve()==local(root,'Stock Game').resolve(),'독립된 Stock Game 폴더가 필요합니다.')
    return profile,data


def providers(root,profile,watch,*,game_root=False):
    lookup={x.casefold():x for x in watch}
    found={}
    def scan(folder):
        if not folder.is_dir():return
        for item_ in folder.iterdir():
            key=lookup.get(item_.name.casefold())
            if key and key not in found:
                p=local(folder,item_.name)
                require(p.is_file(),f'예상하지 않은 파일 형식 {p}')
                found[key]=p
    # MO2 writes enabled mod names highest priority first. Overwrite wins.
    scan(local(root,'overwrite','Root') if game_root else local(root,*VIRTUAL.parts))
    listing=local(root,'profiles',profile,'modlist.txt')
    for row in listing.read_text('utf-8-sig').splitlines():
        if not row.startswith('+') or row.casefold().endswith('_separator'):continue
        p=local(root,'mods',row[1:])
        require(p.is_dir(),f'활성 모드 폴더 누락 {p.name}')
        scan(local(p,'Root') if game_root else local(p,'SKSE','Plugins'))
    scan(local(root,'Stock Game') if game_root else local(root,'Stock Game','Data','SKSE','Plugins'))
    return found


class Kit:
    def __init__(self,root,folder,pin):
        self.root=rooted(root)
        self.folder=rooted(folder)
        self.manifest=local(self.folder,'manifest.json')
        require(sha(self.manifest)==pin,'매니페스트 해시 불일치')
        self.pin=pin
        self.meta=json_load(self.manifest)
        self.vault=local(self.root,VAULT)
        self.live=local(self.vault,'active')
        self.config=local(self.root,'ModOrganizer.ini')
        self.plugins=local(self.root,*VIRTUAL.parts)
        self.common=self.meta['prior']
        require(self.meta['schema']==1 and set(self.common)==set(VFS),'배포 형식 오류')

    def choose(self,mode,wait):
        require(mode in MODES and type(wait) is bool and (not wait or mode!='vfs'),'알 수 없는 구성')
        files=self.meta['payload']
        enabled={'vfs'}
        if mode!='vfs':enabled.add('core')
        if mode=='tested':enabled.add('tested')
        if wait:enabled.add('wait')
        result={k:v['sha'] for k,v in files.items() if v['layer'] in enabled}
        require(all(simple(k) for k in result) and set(VFS)<=set(result),'파일 목록 오류')
        return result

    def source(self,k):
        return local(self.folder,'payload',k)

    def dst(self,k):
        return local(self.root if k in VFS else self.plugins,k)

    def prior(self,k):
        return local(self.live,'original',k)

    def check(self,mode,wait):
        require(not exists(self.live),'이미 적용됐거나 복원이 필요합니다. verify 또는 restore를 사용하세요.')
        profile,data=settings(self.root)
        require(sha(local(self.root,'ModOrganizer.exe'))==self.meta['mo2'],'검증한 MO2 버전과 다릅니다.')
        require(sha(local(self.root,'Stock Game','SkyrimSE.exe'))==self.meta['runtime'],'검증한 SkyrimSE.exe와 다릅니다.')
        files=self.choose(mode,wait)
        for key,h in files.items():
            require(sha(self.source(key))==h,f'꾸러미 파일 해시 불일치 {key}')
            if key in VFS:
                require(sha(self.dst(key))==self.common[key],f'기존 USVFS 버전이 다릅니다. {key}')
            else:
                require(not exists(self.dst(key)),f'overwrite에 이미 파일이 있습니다. {key}')
        if mode!='vfs':
            require(self.plugins.is_dir(),'기존 overwrite/SKSE/Plugins 폴더를 확인하세요.')
            deps=dict(self.meta['required'])
            if mode=='tested':deps.update(self.meta['dependencies'])
            blocked=set(self.meta['blocked'])|((set(files)-set(VFS))-set(deps))
            provided=providers(self.root,profile,blocked|deps.keys())
            for key in sorted(blocked):
                require(key not in provided,f'중복 또는 호환되지 않는 파일 {key}')
            for key,h in deps.items():
                require(key in provided and sha(provided[key])==h,f'검증한 원본 모드가 없거나 버전이 다릅니다. {key}')
            loader=self.meta['loader']
            roots=providers(self.root,profile,loader,game_root=True)
            for k,h in loader.items():
                require(k in roots and sha(roots[k])==h,f'SKSE 버전 확인 필요 {k}')
        profile2,after=settings(self.root)
        require(profile==profile2 and data==after,'MO2 설정이 확인 중 바뀌었습니다.')
        return dict(mode=mode,wait=wait,profile=profile,files=files,manifest=self.pin)

    def load(self):
        rec=json_load(local(self.live,'state.json'))
        require(rec['manifest']==self.pin,'처음 사용한 버전의 도구로 복원하세요.')
        require(rec['files']==self.choose(rec['mode'],rec['wait']),'보관 기록에 예상하지 않은 파일이 있습니다.')
        require(type(rec['photos']) is bool,'보관 기록 오류')
        if rec['photos']:
            ref=local(self.live,'original','ModOrganizer.ini')
            require(sha(ref)==rec['config_sha'],'MO2 설정 백업이 변경됐습니다.')
            old=photo_line(ref.read_bytes())
            add_filter(old)
        return rec

    def verify(self):
        rec=self.load()
        for k,h in rec['files'].items():
            require(sha(self.dst(k))==h,f'설치된 파일 변경 {k}')
            if k in VFS:
                require(sha(self.prior(k))==self.common[k],f'원본 변경 {k}')
        if rec['photos']:
            require(photo_line(self.config.read_bytes())==add_filter(photo_line(
                self.prior('ModOrganizer.ini').read_bytes())),'Root Builder 설정 확인 필요')
        return rec

    def replace_line(self,old,new):
        # ReplaceFileW keeps the target's streams and security attributes.
        import ctypes
        from ctypes import wintypes
        replace=ctypes.WinDLL('kernel32',use_last_error=True).ReplaceFileW
        replace.argtypes=(wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.LPCWSTR,
                          wintypes.DWORD,wintypes.LPVOID,wintypes.LPVOID)
        replace.restype=wintypes.BOOL
        original=self.config.read_bytes()
        require(photo_line(original)==old and original.count(old)==1,'다른 프로그램에서 Root Builder 설정을 변경했습니다.')
        stage=local(self.live,'change-'+uuid.uuid4().hex+'.ini')
        temp=local(self.live,'before-'+uuid.uuid4().hex+'.ini')
        changed=original.replace(old,new,1)
        require(photo_line(changed)==new,'변경할 설정 검증 실패')
        write_once(stage,changed)
        require(self.config.read_bytes()==original,'교체 중 설정 변경')
        if not replace(str(self.config),str(stage),str(temp),0,None,None):
            raise ctypes.WinError(ctypes.get_last_error())
        require(temp.read_bytes()==original and self.config.read_bytes()==changed,'설정 교체 결과 확인 필요')

    def restore(self):
        rec=self.load()
        todo=[]
        # Validate the complete rollback before moving any file. The checks
        # also accept a clean prefix of an interrupted installation or restore.
        for k,h in rec['files'].items():
            p=self.dst(k)
            backup=self.prior(k)
            held=local(self.live,'retired',k)
            if k in VFS and not exists(backup):
                require(p.is_file() and sha(p)==self.common[k],f'원본 복구 위치 확인 필요 {k}')
                continue
            if k in VFS:require(sha(backup)==self.common[k],f'원본 백업이 달라졌습니다. {k}')
            if exists(p):
                require(sha(p)==h and not exists(held),f'직접 변경된 파일을 보존했습니다. {k}')
            if exists(held):require(sha(held)==h,f'회수 파일 확인 필요 {k}')
            todo.append((k,p,backup,held,h))
        if rec['photos']:
            old=photo_line(self.prior('ModOrganizer.ini').read_bytes())
            live=photo_line(self.config.read_bytes())
            require(live in (old,add_filter(old)),'다른 프로그램에서 Root Builder 제외 규칙을 바꿨습니다.')
            if live!=old:self.replace_line(live,old)
        for k,p,backup,held,h in todo:
            if exists(p):
                require(sha(p)==h and not exists(held),f'회수 도중 파일이 바뀌었습니다. {k}')
                p.rename(held)
            if k in VFS:
                require(not exists(p) and sha(backup)==self.common[k],f'복원 도중 파일 변경 {k}')
                backup.rename(p)
        for k in rec['files']:
            p=self.dst(k)
            require(sha(p)==self.common[k] if k in VFS else not exists(p),f'복원 검증 실패 {k}')
        dest=local(self.vault,'restored-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8])
        self.live.rename(dest)
        return rec

    def enable(self,mode,wait,photos):
        rec=self.check(mode,wait)
        require(not photos or mode!='vfs','사진 복사 제외는 SKSE 구성에서 별도로 선택하세요.')
        prior=self.config.read_bytes()
        if photos:old=photo_line(prior);add_filter(old)
        rec.update(config_sha=digest(prior),photos=photos)
        self.vault.mkdir(exist_ok=True)
        temp=local(self.vault,'staging-'+uuid.uuid4().hex)
        temp.mkdir()
        for folder in ('original','new','retired'):(temp/folder).mkdir()
        for k,h in rec['files'].items():
            p=temp/'new'/k
            shutil.copyfile(self.source(k),p)
            require(sha(p)==h,'준비 파일 해시 오류')
        if photos:write_once(temp/'original/ModOrganizer.ini',prior)
        write_once(temp/'state.json',(json.dumps(rec,ensure_ascii=False,indent=2)+'\n').encode('utf8'))
        require(self.config.read_bytes()==prior and not exists(self.live),'다른 작업이 진행 중입니다.')
        temp.rename(self.live)
        try:
            for k,h in rec['files'].items():
                p=self.dst(k)
                next_file=local(self.live,'new',k)
                require(sha(next_file)==h,f'준비 파일 변경 {k}')
                if k in VFS:
                    require(sha(p)==self.common[k] and not exists(self.prior(k)),f'원본 변경 {k}')
                    p.rename(self.prior(k))
                require(not exists(p),f'예상하지 못한 파일 {p}')
                next_file.rename(p)
            if photos:self.replace_line(old,add_filter(old))
            return self.verify()
        except BaseException:
            self.restore()
            raise


def main():
    p=argparse.ArgumentParser(description='Skyrim SE 1.6.1170 개인 시험용. 인스턴스 전체에서 공용 파일을 사용합니다.')
    p.add_argument('action',nargs='?',default='check',choices=['check','enable','verify','restore'])
    p.add_argument('--root',type=Path,help='MO2가 설치된 폴더')
    p.add_argument('--mode',choices=MODES,default='tested')
    p.add_argument('--wait',action='store_true',help='40차 메인 스레드 대기 변경 추가')
    p.add_argument('--photos',action='store_true',help='Root Builder에서 번호가 붙은 스크린샷 PNG 복사를 제외')
    a=p.parse_args()
    require(sys.version_info>=(3,11),'Python 3.11 이상이 필요합니다.')
    if not a.root:
        from tkinter import Tk,filedialog
        window=Tk()
        window.withdraw()
        selected=filedialog.askdirectory(parent=window,title='ModOrganizer.exe가 들어 있는 MO2 폴더 선택',mustexist=True)
        window.destroy()
        if not selected:
            print('취소했습니다.')
            return
        a.root=Path(selected)
    kit=Kit(a.root,HERE,PIN)
    change=a.action in ('enable','restore')
    profile=settings(kit.root)[0] if a.action!='restore' else kit.load()['profile']
    require(simple(profile),'프로필을 확인할 수 없습니다.')
    with access(kit.root,change,profile):
        if a.action=='check':
            rec=kit.check(a.mode,a.wait)
            if a.photos:
                require(a.mode!='vfs','사진 복사 제외는 SKSE 구성에서 선택하세요.')
                add_filter(photo_line(kit.config.read_bytes()))
        elif a.action=='enable':
            require(settings(kit.root)[0]==profile,'프로필이 바뀌었습니다.')
            rec=kit.enable(a.mode,a.wait,a.photos)
        else:
            rec=kit.restore() if a.action=='restore' else kit.verify()
        print({'check':'읽기 전용 확인 완료','enable':'적용 및 파일 확인 완료','verify':'설치 파일 확인 완료','restore':'원래 파일 복원 완료'}[a.action])
        print(rec['profile'],rec['mode'],len(rec['files']),'개 파일')
        if a.action in ('enable','check'):
            print('MO2 공용 파일과 overwrite는 다른 프로필에도 영향을 줍니다. 다른 프로필로 전환하기 전에 restore를 사용하세요.')
        if a.action=='restore':
            print('시험 중 자동 생성된 로그와 셰이더 캐시는 보존합니다.')


if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:
        print('중단됨.',e,file=sys.stderr)
        sys.exit(2)
