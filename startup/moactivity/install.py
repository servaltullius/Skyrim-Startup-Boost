"""Reversible local Root Builder optimization. Only a matching installed source is accepted."""
from startup.kit.manage import (Path,contextlib,sys,os,argparse,json,shutil,subprocess,stat,uuid,
                               sha,local,rooted,exists,write_once,require,access,item,simple,digest)

ORIGINAL='08AADCE0B0CCE62CAE991D666EA59E79732F5D05EBF3C286754CD1D096897646'
EXE='442B354A8F34754DA0048654C44D27F51628FEBA54CE46C3187CF58D6C43E622'
TREE=('plugins','rootbuilder','plugin','rootbuilder','modules','rootbuilder_paths.py')
BACKUP='StartupRootFolders-Backup'
HELPER=None


def transform(raw):
    require(digest(raw)==ORIGINAL,'지원하는 Root Builder 원본과 일치하지 않습니다.')
    fn='    def enabledRootModFolders(self) -> List[str]:'
    text=raw.decode('utf8')
    require(text.count(fn)==1,'원래 함수를 확인할 수 없습니다.')
    helper=HELPER if HELPER is not None else Path(__file__).with_name('provider.py').read_text('utf8')
    replacement=fn+'''
        try:
            selected=startup_root_dirs(self,mobase.ModState.ACTIVE,{})
            if selected is not None:
                return selected
        except Exception:
            pass
        return self._startup_direct_roots()

    def _startup_direct_roots(self) -> List[str]:'''
    ending='\r\n' if '\r\n' in text else '\n'
    amended=text.replace(fn,replacement.replace('\n',ending))+ending*2+helper.replace('\n',ending)
    compile(amended,TREE[-1],'exec')
    result=amended.encode('utf8')
    require(len(result)!=len(raw),'Python 캐시를 무효화할 수 없습니다.')
    return result


def identity(root):
    # The optimization follows the current MO2 instance across profiles.
    # An optional instance lock requires a selected profile for its audit log.
    if not exists(local(root,'TOOLS','mo2-lock.ps1')):return ''
    data=local(root,'ModOrganizer.ini').read_bytes()
    profile=item(data,b'selected_profile')
    require(simple(profile),'공용 잠금에 필요한 프로필을 확인하세요.')
    return profile


def inspect(root,action):
    require(action in ('check','enable','verify','restore'),'작업을 확인하세요.')
    target=local(root,*TREE)
    vault=local(root,BACKUP)
    original=local(root,BACKUP,'rootbuilder_paths.py.original')
    require(target.is_file() and 0<target.stat().st_size<=128*1024,'Root Builder 소스 파일을 확인하세요.')
    if action!='restore':
        exe=local(root,'ModOrganizer.exe')
        require(exe.is_file() and sha(exe)==EXE,'확인한 MO2 2.5.2 빌드와 다릅니다.')
    require(not exists(vault) or vault.is_dir(),'백업 폴더가 잘못되었습니다.')
    if exists(original):
        require(original.is_file() and sha(original)==ORIGINAL,'보관한 원본이 변경됐습니다.')
    raw=target.read_bytes()
    if digest(raw)==ORIGINAL:
        require(action!='verify','아직 최적화가 적용되지 않았습니다.')
        expected=transform(raw)
        if action=='restore':return target,original,raw,raw
        if exists(original) and action=='enable':
            require(original.stat().st_mtime_ns==target.stat().st_mtime_ns,
                    '기존 백업과 원본의 수정 시각이 다릅니다. 기존 백업을 보관하고 확인하세요.')
        return target,original,raw,expected
    require(original.is_file(),'지원 버전과 다르거나 원본 백업이 없습니다.')
    before=original.read_bytes()
    require(raw==transform(before),'사용자 또는 업데이트가 변경한 파일을 덮어쓰지 않습니다.')
    return target,original,raw,(before if action=='restore' else raw)


def save_as(path,data,metadata):
    write_once(path,data)
    os.utime(path,ns=(metadata.st_atime_ns,metadata.st_mtime_ns))
    require(path.read_bytes()==data and path.stat().st_mtime_ns==metadata.st_mtime_ns,
            '백업 내용 또는 시각 검증 실패')


def apply(root,action):
    target,original,current,next_data=inspect(root,action)
    if action in ('check','verify') or next_data==current:
        return '적용 상태' if digest(current)!=ORIGINAL else '지원하는 원본 상태'
    info=target.stat()
    require(not (getattr(info,'st_file_attributes',0)&1),'원본이 읽기 전용입니다.')
    if not exists(original):
        require(action=='enable','원본 백업을 찾을 수 없습니다.')
        original.parent.mkdir(exist_ok=True)
        local(root,BACKUP)
        save_as(original,current,info)
    require(sha(original)==ORIGINAL,'백업 확인 실패')
    pending=local(root,BACKUP,uuid.uuid4().hex+'.part')
    if action=='restore':save_as(pending,next_data,original.stat())
    else:write_once(pending,next_data)
    require(pending.read_bytes()==next_data and local(root,*TREE).read_bytes()==current and
            target.stat().st_mtime_ns==info.st_mtime_ns and sha(local(root,BACKUP,original.name))==ORIGINAL,
            '작업 중 파일이 달라져 교체를 취소했습니다.')
    os.replace(pending,target)
    require(target.read_bytes()==next_data,'최종 검증 실패')
    if action=='restore':
        require(target.stat().st_mtime_ns==original.stat().st_mtime_ns,'원래 수정 시각 검증 실패')
        return '원본 복원 완료'
    return '적용 완료'


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('action',nargs='?',default='check',choices=('check','enable','verify','restore'))
    cli.add_argument('--root',type=Path)
    args=cli.parse_args()
    require(sys.platform=='win32' and sys.version_info>=(3,11),'Windows와 Python 3.11 이상이 필요합니다.')
    if args.root is None:
        from tkinter import Tk,filedialog
        window=Tk()
        window.withdraw()
        path=filedialog.askdirectory(parent=window,title='ModOrganizer.exe가 있는 폴더 선택',mustexist=True)
        window.destroy()
        if not path:return
        args.root=Path(path)
    root=rooted(args.root)
    with access(root,args.action in ('enable','restore'),identity(root)):
        print(apply(root,args.action))
        print(local(root,*TREE))


if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,subprocess.SubprocessError) as exc:
        print(f'중단했습니다. {exc}',file=sys.stderr)
        sys.exit(1)
