"""Add the measured, separate metadata plugin to the local catalog installer."""
from pathlib import Path
import re
from startup.kit.manage import exists, local, require, digest, sha, write_once, settings
from startup.walkcache.addon import CatalogInstall, canonical, move_new, FILE, HELPER

METADATA='StartupMetadata.py'
METASRC='metadata.py.txt'


class PairedInstall(CatalogInstall):
    def __init__(self,root,package,expected):
        super().__init__(root,package,expected)
        self.reader=local(self.plugins,METADATA)

    def empty_slot(self):
        super().empty_slot()
        for folder in (self.plugins,self.compiled):
            if exists(folder):
                require(not any(p.name.casefold().startswith('startupmetadata') for p in folder.iterdir()),
                        '기존 메타데이터 플러그인이나 컴파일된 파일이 있습니다.')

    def reader_bytes(self,folder):
        source=local(self.package,METASRC).read_bytes()
        require(digest(source)==self.meta['files'][METASRC],'메타데이터 플러그인 해시 오류')
        marker=b'TRIAL = None'
        require(source.count(marker)==1,'플러그인 설정 형식 오류')
        state=local(folder,'metadata','state')
        cfg=dict(instance=str(self.root),state=str(state),workers=4)
        raw=source.replace(marker,b'TRIAL = '+ascii(cfg).encode('ascii'))
        compile(raw,METADATA,'exec')
        return raw

    def prepare(self,profile,log):
        rec=super().prepare(profile,log)
        rec['metadata']=digest(self.reader_bytes(local(self.vault,rec['id'])))
        return rec

    def enable(self,profile,log):
        rec=self.prepare(profile,log)
        folder,state,binary,exe,code=self.payload(rec)
        self.vault.mkdir(exist_ok=True)
        folder.mkdir()
        state.mkdir()
        local(folder,'metadata','state').mkdir(parents=True)
        write_once(binary,exe)
        require(sha(binary)==self.meta['files'][HELPER],'저장한 실행 파일 해시 오류')
        first=local(folder,FILE)
        second=local(folder,METADATA)
        write_once(first,code)
        write_once(second,self.reader_bytes(folder))
        require(sha(first)==rec['plugin'] and sha(second)==rec['metadata'],'준비한 파일이 달라졌습니다.')
        self.empty_slot()
        require(settings(self.root)[0]==profile,'적용 중 프로필이 바뀌었습니다.')
        write_once(self.receipt,canonical(rec))
        # Each successful move is recoverable even on interruption. A competing
        # file that did not come from staging must not be treated as ours.
        try:
            move_new(first,self.module)
            move_new(second,self.reader)
            return self.verify()
        except (OSError,ValueError):
            self.restore()
            raise

    def read_active(self):
        rec,folder,state,binary=super().read_active()
        require(local(folder,'metadata','state').is_dir() and
                rec['metadata']==digest(self.reader_bytes(folder)),'메타데이터 설치 기록 오류')
        return rec,folder,state,binary

    def verify(self):
        rec=super().verify()
        require(sha(local(self.plugins,METADATA))==rec['metadata'],'메타데이터 플러그인이 변경됐습니다.')
        return rec

    def restore(self):
        rec,folder,state,binary=self.read_active()
        moves=[]
        for leaf,expected,dest in ((METADATA,rec['metadata'],'reader-recovered.py'),
                                   (FILE,rec['plugin'],'recovered.py')):
            src=local(self.plugins,leaf)
            stage=local(folder,leaf)
            if exists(stage):
                require(sha(stage)==expected,'임시 파일이 변경됐습니다.')
                continue
            recovered=local(folder,dest)
            if not exists(src):
                require(exists(recovered) and sha(recovered)==expected,'설치 파일 위치를 확인할 수 없습니다.')
                continue
            require(sha(src)==expected,'수정된 플러그인이 있어 복원을 중단합니다.')
            info=src.stat()
            name=Path(leaf).stem
            if exists(self.compiled):
                for path in self.compiled.iterdir():
                    if not path.name.casefold().startswith(name.casefold()+'.'):continue
                    p=local(self.compiled,path.name)
                    require(re.fullmatch(re.escape(name)+r'\.cpython-312(?:\.opt-[12])?\.pyc',p.name) and
                            p.is_file() and 16<=p.stat().st_size<262144,'다른 컴파일 파일 발견')
                    raw=p.read_bytes()
                    require(int.from_bytes(raw[4:8],'little')==0 and
                            int.from_bytes(raw[8:12],'little')==info.st_mtime_ns//10**9 and
                            int.from_bytes(raw[12:16],'little')==info.st_size,'컴파일 파일 출처 확인 실패')
                    moves.append((p,local(folder,p.name),digest(raw)))
            moves.append((src,recovered,expected))
        moves.append((self.receipt,local(folder,'restored.json'),digest(canonical(rec))))
        require(all(not exists(dst) and sha(src)==h for src,dst,h in moves),'복원 전 파일 검증 실패')
        for src,dst,h in moves:
            require(sha(src)==h,'복원 도중 파일이 바뀌었습니다.')
            move_new(src,dst)
        return rec
