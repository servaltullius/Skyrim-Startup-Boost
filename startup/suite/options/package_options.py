import sys,zipfile
from pathlib import Path
import hashlib
from startup.suite import package_suite as pkg
from startup.suite.package_nexus import BOOST
d=Path(sys.argv[1])
src=d/'sources'
core=d.parents[1]/'dist'/f'Skyrim-Startup-Boost-SKSE-AE1170-{BOOST}-MO2.zip'
assert pkg.digest(core.read_bytes())=="A892B0E49D00F6A8B1AA65116C8776BF75159AA80522AE3BF298E9EF3233F695"
pkg.check_manifest(pkg.read_archive(core.read_bytes()),BOOST)
for kind in ('Full','USVFS','MO2'):
 files={'BoostManager.exe':(d/kind/'BoostManager.exe').read_bytes(),'README.md':(d/'Options.md').read_bytes(),'Docs/NOTICE.md':(src/'NOTICE.md').read_bytes(),'Docs/LICENSE.txt':Path("LICENSE").read_bytes()}
 if kind=='Full':files[core.name]=core.read_bytes()
 for dep,tag in [('MO2','MO2-Refresh-Sources-B431433C54.zip'),('USVFS','USVFS-2P.1-Sources-CDA6FB205B.zip')]:
  if kind not in ('Full',dep):continue
  files['Docs/'+dep+'-LICENSE.txt']=(src/(dep+'-LICENSE.txt')).read_bytes()
  with zipfile.ZipFile(src/tag) as z:
   for n in z.namelist():
    if n.startswith(('licenses/','notices/')) and not n.endswith('/'):
     files['Docs/'+dep+'/'+n]=z.read(n)
 for name in ['Boost.cs','build_options.py','qa.ps1','package_options.py','Pins.cs']:
  files['Docs/Manager/'+name]=((d/kind if name=='Pins.cs' else d)/name).read_bytes()
 files['SHA256.txt']=''.join(pkg.digest(b)+'  '+n+'\n' for n,b in sorted(files.items())).encode()
 assert len(set(n.lower() for n in files))==len(files)
 for n,b in files.items():
  assert not Path(n).is_absolute() and '..' not in Path(n).parts and not n.lower().endswith(('.pdb','.dll','.bat','.cmd','.lnk')),n
  assert all(token.encode(codec) not in b.lower().replace((token+'[username]').encode(codec),b'') for token in ('c:'+chr(92)+'users'+chr(92),) for codec in ('ascii','utf-16le')),n
 out=d/('Boost-'+kind+'-Test1.zip')
 out.write_bytes(pkg.write_zip(files))
 with zipfile.ZipFile(out) as z:
  assert z.testzip() is None and {n:z.read(n) for n in z.namelist()}==files
 print(kind,len(files),max(map(len,files)),pkg.digest(out.read_bytes()))
