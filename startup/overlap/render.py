"""Render the experimental early catalog reader separately from the 76 package."""
import argparse
import hashlib
import json
from pathlib import Path

from startup.walkcache.mapper import regular, checksum, PROVIDER
from startup.walkcache.config import material
from startup.walkcache.render_mapper import script as standard


def script(options):
    base=standard(options).decode('utf-8')
    early=Path(__file__).with_name('early.py').read_text('utf-8')
    edits=[
        ('paths=(profile/\'modlist.txt\',mods,data,overwrite)',
         '''disk_spelling=stable_roots(options,data)[2]
    paths=(profile/'modlist.txt',mods,disk_spelling,overwrite)'''),
        ('class Catalog:',early+'\n\nclass Catalog:'),
        ('self.snapshot=snapshot','self.snapshot=snapshot\n        self.early=EarlyInventory()'),
        ('key,stats,ini,target=self.snapshot(self.org,self.options)',
         '''def inventory_now(options,paths):
            return self.early.run(options,paths,ROOTS,inventory)
        if self.snapshot is fingerprint:
            key,stats,ini,target=fingerprint(self.org,self.options,inventory_now)
        else:
            key,stats,ini,target=self.snapshot(self.org,self.options)'''),
        ('self.model=Catalog(organizer,SETTINGS)',
         '''self.model=Catalog(organizer,SETTINGS)
            try:
                from PyQt6.QtCore import QCoreApplication, QTimer
                early=self.model.early
                app=QCoreApplication.instance()
                args=app.arguments()
                if (SETTINGS.get('audit') and eligible_shortcut(args,SETTINGS)
                        and Path(app.applicationFilePath())==Path(args[0])
                        and Path(organizer.modsPath())==Path(SETTINGS['instance'])/'mods'):
                    app.aboutToQuit.connect(early.close)
                    self.deadline=QTimer(app)
                    self.deadline.setSingleShot(True)
                    self.deadline.timeout.connect(early.close)
                    self.deadline.start(8200)
                    compare=(regular(self.model.base,True)/'compare').exists()
                    early.start(args,SETTINGS,ROOTS,audit=compare)
            except Exception as ex:
                self.model.early.close()
                self.model.early.evidence=dict(state='init-error',error=type(ex).__name__)'''),
        ('self.model.request(app)\n                self.note',
         'self.model.request(app)\n                if not self.model.pending:self.model.early.close()\n                self.note'),
        ('seconds=time.perf_counter()-started)',
         'seconds=time.perf_counter()-started,inventory_check=self.model.early.evidence)'),
        ("self.note('fallback',**diagnostics(e))","self.model.early.close()\n                self.note('fallback',**diagnostics(e))"),
        ("self.note('off')","self.model.early.close()\n                    self.note('off')"),
        ('mobase.VersionInfo(0,1,0)','mobase.VersionInfo(0,2,0)'),
    ]
    for before,after in edits:
        if base.count(before)!=1:raise ValueError('standalone generation failed '+before)
        base=base.replace(before,after)
    compile(base,'StartupCatalog.py','exec')
    return base.encode('utf-8')


def create(folder,profile,game,provider,config,exe,storage,output,log,audit=False):
    for d in (folder,profile,game,storage):
        regular(d,True)
    if not (profile.parent==folder/'profiles' and provider.name.lower()=='crdw.dll'
            and config.name.lower()=='crdw.ini' and checksum(provider)==PROVIDER
            and log.name.lower()=='crdw.log' and audit):
        raise ValueError('requires a controlled test on a known profile')
    if any(storage.iterdir()):raise FileExistsError(storage)
    material(regular(config).read_bytes(),storage/'trees'/('0'*64)/'two'/'list',b'LOAD')
    raw=script(dict(instance=str(folder),profile=str(profile),game=str(game),binary=str(exe),
               storage=str(storage),ini=checksum(config),sha256=checksum(exe),log=str(log),
               max_versions=2,audit=True))
    with output.open('xb') as f:f.write(raw)
    return dict(script=hashlib.sha256(raw).hexdigest(),inventory=checksum(exe))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ('folder','profile','game','provider','config','exe','storage','output','log'):
        parser.add_argument(key,type=Path)
    parser.add_argument('--audit',action='store_true')
    print(json.dumps(create(**vars(parser.parse_args()))))
