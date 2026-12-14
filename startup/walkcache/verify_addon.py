"""Check the private archive against the actual recovered MO2 script and inventory."""
from pathlib import Path
import sys,json,zipfile,tempfile,subprocess
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
if not __debug__ or Path.cwd()!=ROOT:raise RuntimeError('Run from project root without -O')
from startup.walkcache.build_addon import package_inputs,manager,archive,digest,script_settings,TRIAL,TEMPLATE,HELPER,FILE
h=json.loads(Path('verification/mapper/package.json').read_text())
file=Path('dist')/h['archive']
assert digest(file.read_bytes())==h['sha256']
with zipfile.ZipFile(file) as z:
 members={k:z.read(k) for k in z.namelist()}
assert len(members)==9 and digest(members['catalog.json'])==h['manifest']
assert archive(members)==file.read_bytes()
assert members['catalog.py']==manager(h['manifest'])
bound=script_settings((TRIAL/'held'/FILE).read_bytes())
private_tokens={Path(bound['instance']).name,Path(bound['profile']).name,ROOT.parent.name,TRIAL.name,Path.home().name}
assert all(all(k.lower().encode('utf-8') not in s.lower() for k in private_tokens if len(k)>3) for s in members.values())
assert json.loads(members['catalog.json'])['tested']==package_inputs(TRIAL)
actual=(TRIAL/'held'/FILE).read_bytes()
assert members[TEMPLATE].replace(b'SETTINGS = None',b'SETTINGS = '+ascii(script_settings(actual)).encode())==actual
assert digest(members[HELPER])==script_settings(actual)['sha256'].upper()
with tempfile.TemporaryDirectory(dir=Path('.local').resolve()) as tmp:
 tmp=Path(tmp)
 for name,data in members.items():
    assert Path(name).name==name
    with (tmp/name).open('xb') as f:f.write(data)
 r=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(tmp/'catalog.py'),'--help'],capture_output=True,check=True)
 assert b'enable' in r.stdout and b'restore' in r.stdout
 print('ZIP verified',len(members),h['sha256'])
