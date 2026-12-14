"""Local opt-in trial. Assemble only from an independently installed known version."""
from pathlib import Path
import argparse,hashlib,json
from startup.earlyviews.render import create as prepare_catalog,checksum,regular,script as catalog
from startup.launchmods.render import RBF,INPUT,edit

HERE=Path(__file__).resolve().parent
EMITTER=HERE.parent/'shareddirs'/'trial_events.py'


def script(options):
    raw=catalog(options)
    if not options or not options.get('audit'):return raw
    source=raw.decode('utf8')
    source=edit(source,"exclusive(base/('reuse-'","exclusive(startup_observation_dir(base)/('reuse-'")
    source=edit(source,"p=regular(self.model.base,True)/('mo-'",
                "p=startup_observation_dir(regular(self.model.base,True))/('mo-'")
    source+='\n\n'+EMITTER.read_text(encoding='utf8')
    compile(source,'StartupCatalog.py','exec')
    return source.encode('utf8')


def builder(data,storage,profile):
    if hashlib.sha256(data).hexdigest()!=INPUT:raise ValueError('unsupported Root Builder source')
    if not storage.is_absolute() or not profile.is_absolute():raise ValueError('relative path')
    before='    def enabledRootModFolders(self) -> List[str]:'
    after=before+'''
        return startup_root_trial(self,self._startup_direct_roots,
                                  Path('''+ascii(str(storage))+'''),Path('''+ascii(str(profile))+'''))

    def _startup_direct_roots(self) -> List[str]:'''
    old=data.decode('utf8')
    text=edit(old,before,after.replace('\n','\r\n') if '\r\n' in old else after)
    text+='\n\n'+EMITTER.read_text(encoding='utf8')
    for module in ('provider','trial'):
        text+='\n\n'+(HERE/(module+'.py')).read_text(encoding='utf8')
    compile(text,RBF.name,'exec')
    return text.encode('utf8')


def create(*, script_factory=script, **kwargs):
    target=kwargs['output'].parent/'participant.py'
    fragment=builder(regular(kwargs['folder']/RBF).read_bytes(),kwargs['storage'],kwargs['profile'])
    settings=prepare_catalog(script_factory=script_factory,**kwargs)
    with target.open('xb') as f:f.write(fragment)
    return dict(**settings,participant=checksum(target),original=INPUT)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    for key in ('folder','profile','game','provider','config','exe','storage','output','log'):
        cli.add_argument(key,type=Path)
    cli.add_argument('--audit',action='store_true')
    print(json.dumps(create(**vars(cli.parse_args()))))
