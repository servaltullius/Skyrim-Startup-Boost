"""Prepare a co-operating pair for one supported MO2 and Root Builder revision."""
from pathlib import Path
import argparse,sys,json,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.shareddirs.render_auto import script as original,DLL,regular,checksum,edit,render

RBF=Path('plugins/rootbuilder/plugin/rootbuilder/modules/rootbuilder_paths.py')
INPUT='08aadce0b0cce62cae991d666ea59e79732f5d05ebf3c286754cd1d096897646'


def builder(data):
    if hashlib.sha256(data).hexdigest()!=INPUT:raise ValueError('unsupported Root Builder source')
    old=data.decode('utf8')
    before='    def enabledRootModFolders(self) -> List[str]:'
    after=before+'''
        try:
            result=startup_root_dirs(self,self._startup_direct_roots)
            if result is not None:return result
        except Exception:
            pass
        return self._startup_direct_roots()

    def _startup_direct_roots(self) -> List[str]:'''
    text=edit(old,before,after.replace('\n','\r\n') if '\r\n' in old else after)
    text+='\n\n'+(HERE/'provider.py').read_text('utf8')
    compile(text,RBF.name,'exec')
    return text.encode('utf8')


def script(options,*,trial=True):
    text=original(options).decode('utf8')
    code=(HERE/'consumer.py').read_text('utf8')
    text=edit(text,'def fingerprint(org,options,runner=None):',code+'\ndef fingerprint(org,options,runner=None):')
    text=edit(text,'order=[(name,bool(runtime.state(name)&mobase.ModState.ACTIVE)) for name in names]',
              'order=ACTIVITY.read(org,runtime,names,mobase.ModState.ACTIVE)')
    mode="regular(Path(SETTINGS['storage'])/'activation').read_text('ascii')" if trial else "'try'"
    text=edit(text,'            self.model=Catalog(organizer,SETTINGS)',
              '''            self.model=Catalog(organizer,SETTINGS)
            try:
                from PyQt6.QtCore import QCoreApplication
                ACTIVITY.begin(organizer,SETTINGS,'''+mode+''',QCoreApplication.instance())
            except Exception:
                ACTIVITY.stop()''')
    text=edit(text,'                self.model.request(app)','''                self.model.request(app)
                if not self.model.pending:ACTIVITY.stop()''')
    original_finish='                status=self.model.finish(app,code)'
    if trial:
        text=edit(text,original_finish,original_finish+'''
                ACTIVITY.check_after(self.model.org)
                exclusive(self.model.base/('activity-'+str(os.getpid())+'.json'),
                          json.dumps(ACTIVITY.stats,ensure_ascii=True).encode('ascii'))''')
    text=edit(text,'            started=time.perf_counter()\n            try:\n                r=self.model.choose()',
              '''            started=time.perf_counter()
            try:
                r=self.model.choose()
                ACTIVITY.stop()''')
    compile(text,'StartupCatalog.py','exec')
    return text.encode('utf8')


def create(**kwargs):
    if checksum(regular(ROOT/'.local/dirshare104b/lib/usvfs_x64.dll'))!=DLL:
        raise ValueError('inventory provider')
    candidate=builder(regular(kwargs['folder']/RBF).read_bytes())
    target=kwargs['output'].parent/'participant.py'
    with target.open('xb') as f:f.write(candidate)
    saved=render.script
    try:
        render.script=script
        return dict(**render.create(**kwargs),participant=checksum(target),original=INPUT)
    finally:
        render.script=saved


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('folder','profile','game','provider','config','exe','storage','output','log'):
        p.add_argument(key,type=Path)
    p.add_argument('--audit',action='store_true')
    print(json.dumps(create(**vars(p.parse_args()))))
