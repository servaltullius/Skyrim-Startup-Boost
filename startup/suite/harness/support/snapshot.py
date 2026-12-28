from pathlib import Path
import sys, os, json, hashlib, shutil, gzip, stat
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pg_cache import SMART_TALK, classification
R=Path(os.environ["SPS_HARNESS_MO2"])
L=Path(os.environ['LOCALAPPDATA'])/'Skyrim Special Edition'
B=Path(__file__).parent
P=Path("profiles") / os.environ["SPS_HARNESS_PROFILE"]
d=Path(sys.argv[2]).resolve()
tools=d.name.endswith('Smoke')
roots={'mods':R/'mods','overwrite':R/'overwrite','profile':R/P,'logs':R/'logs','local':L}
if tools:
 for key in ('SSEEdit (4.1.5)','PG Patcher','SSE-AT'): roots[key]=R/'TOOLS'/key
known=set(json.loads(Path(os.environ["SPS_HARNESS_AUDIT"]).read_text(encoding='utf8'))['changed'])
known.update(json.loads(Path(os.environ["SPS_HARNESS_AUDIT"]).read_text(encoding='utf8'))['removed'])
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def meta(p):
 s=p.stat()
 return [s.st_size,s.st_mtime_ns]
def bad(e):
 raise e
def each(function,items):
 # The results in order. The first failure is raised.
 with ThreadPoolExecutor(4) as pool:return list(pool.map(function,items))
def walk(base,key):
 pending=[(base,key)]
 while pending:
  base,key=pending.pop()
  with os.scandir(base) as entries:
   for f in entries:
    if f.is_symlink() or f.is_junction():raise ValueError(f.path)
    if f.is_dir(follow_symlinks=False):pending.append((f.path,key+f.name+'/'))
    else:
     info=f.stat(follow_symlinks=False)
     yield key+f.name,f.path,[info.st_size,info.st_mtime_ns]
def files():
 for k,base in roots.items():
  if base.resolve()!=base:raise ValueError(base)
  yield from walk(base,k+'/')
def mutable(key,p):
 k,rel=key.split('/',1)
 if k in ('mods','overwrite'):
  return (classification(key) or rel.lower().endswith('/interface/simpleime/simpleime.toml') or key.endswith('/SkyrimDiag_WER_LocalDumps_Hint.txt') or key.replace('/',chr(92)) in known or '/nr_fg-' in key or
          (os.path.splitext(rel)[1].lower() in ('.yaml','.yml','.ini','.json','.toml','.xml','.log','.cfg','.sqlite','.localstorage','.localstorage-wal','.localstorage-shm') and ('skse/' in rel.lower() or k=='overwrite')))
 if k=='profile':return '/' not in rel
 return True
def dest(key):
 k,rel=key.split('/',1)
 p=roots[k]/rel
 assert p.resolve().is_relative_to(roots[k]) and not p.is_symlink()
 return p
def backup(key):
 return d/'backup/extra'/hashlib.sha256(key.encode()).hexdigest()
def previous():
 done=[x for x in d.parent.iterdir() if x!=d and (x/'before.gz').is_file() and (x/'backup/extra').is_dir()]
 return max(done,key=lambda x:(x/'before.gz').stat().st_mtime_ns,default=None)
def same(p,old):
 a,b=p.stat(),old.stat()
 return (not os.path.samestat(a,b) and [a.st_size,a.st_mtime_ns,a.st_mode]==[b.st_size,b.st_mtime_ns,b.st_mode] and
         digest(old)==digest(p))
def store(p,q,prior):
 # Backups are only read after this, so an unchanged file can share the previous trial's copy.
 try:
  if prior and same(p,old:=prior/'backup/extra'/q.name):
   os.link(old,q)
   return
 except OSError:pass # missing, unreadable or at the NTFS link limit: make a separate copy
 shutil.copy2(p,q)
def write(path,obj):
 path.write_text(json.dumps(obj,ensure_ascii=False,indent=1),encoding='utf8')
def statmap():
 return {k:row for k,p,row in files()}
def run():
 mode=sys.argv[1]
 index=d/'before.gz'
 if mode=='before':
  (d/'backup/extra').mkdir()
  prior=previous()
  before,copies={},[]
  for k,p,row in files():
   before[k]=row
   if mutable(k,p):copies.append((k,Path(p),row))
  def keep(item):
   k,p,row=item
   q=backup(k)
   store(p,q,prior)
   row.append(digest(q))
   if meta(p)!=row[:2] or meta(q)!=row[:2] or row[2]!=digest(p):raise ValueError('Backup drift '+k)
  each(keep,copies)
  if len(before['local/Plugins.sseviewsettings'])!=3:raise ValueError('missing settings')
  with gzip.open(index,'xt',encoding='utf8',compresslevel=1) as out:out.write(json.dumps(before,ensure_ascii=False)) # json.dump encodes every value in Python
  print('Backup',len(before),sum(len(v)==3 for v in before.values()),flush=True)
  write(d/'classification.json',{k:[v[2],v[1]] for k,v in before.items() if classification(k)})
  write(d/'register.json',[dict(path=str(dest(k)),backup=str(backup(k))) for k,v in before.items() if len(v)==3 and
         (classification(k) or k==SMART_TALK or k=='local/Plugins.sseviewsettings' or (tools and k in ['PG Patcher/cfg/settings.json','PG Patcher/log/PGPatcher.log','SSE-AT/data/user/config.json','SSEEdit (4.1.5)/SSEEdit_log.txt','SSEEdit (4.1.5)/SSEEditException.log','SSEEdit (4.1.5)/SSEEdit64Exception.log']))])
  return
 with gzip.open(index,'rt',encoding='utf8') as f:before=json.load(f)
 now=statmap()
 same_time=[k for k,v in before.items() if len(v)==3 and v[:2]==now.get(k)]
 rewritten={k for k,value in zip(same_time,each(lambda k:digest(dest(k)),same_time)) if value!=before[k][2]}
 delta={k:[v,now.get(k)] for k,v in before.items() if v[:2]!=now.get(k) or k in rewritten}
 added={k:now[k] for k in now.keys()-before.keys()}
 print(mode,'diff',Counter(k.split('/')[0] for k in delta),'added',list(added)[:8],flush=True)
 if mode=='inspect':
  def observe(k,row):
   if not row:return None
   p=dest(k)
   first=p.stat()
   value=digest(p)
   last=p.stat()
   if [last.st_size,last.st_mtime_ns]!=row or first.st_ino!=last.st_ino:raise ValueError('Race '+k)
   return [*row,value,last.st_ino]
  with (d/'inspect.json').open('x',encoding='utf8') as log:
   json.dump(dict(changed={k:[v,observe(k,x)] for k,(v,x) in delta.items()},
                  added={k:observe(k,x) for k,x in added.items()}),log)
  return
 write(d/(mode+'.json'),dict(total=len(now),changed=delta,added=added,protected=sum(len(v)==3 for v in before.values())))
 if mode=='restored':
  # Before the start somebody else may have changed files. Those changes stay.
  others=json.loads((d/'others.json').read_text(encoding='utf8')) if (d/'others.json').exists() else {}
  if added or any(others.get(k,0)!=row for k,(_,row) in delta.items()):raise ValueError('remaining changes')
  return
 if mode!='natural':raise ValueError(mode)
 extra=[]
 for k,v in added.items():
  p=dest(k)
  if not (k.startswith('logs/usvfs-') or (k.startswith('overwrite/UpscalerBasePlugin/Apex Neural Rendering FG/dlssg/nr_fg-') and k.endswith('.log')) or (tools and k.startswith(('SSE-AT/data/logs/','PG Patcher/log/')) and k.endswith('.log'))): continue
  q=d/'held'/hashlib.sha256(k.encode()).hexdigest()
  shutil.copy2(p,q)
  if digest(q)!=digest(p):raise ValueError(k)
  extra.append(dict(path=str(p),backup=str(q)))
 write(d/'newlogs.json',extra)
 for k,(v,expected) in delta.items():
  p=dest(k)
  if len(v)!=3:print('NO COPY',k);continue
  q=backup(k)
  if digest(q)!=v[2] or (meta(p) if p.exists() else None)!=expected:raise ValueError('Race '+k)
  if p.exists() and digest(p)!=v[2]:
   held=d/'held'/q.name
   shutil.copy2(p,held)
   if digest(held)!=digest(p):raise ValueError('Copy failed '+k)
  if not p.exists() or digest(p)!=v[2]:shutil.copy2(q,p)
  else:os.utime(p,ns=(p.stat().st_atime_ns,v[1]))
  if digest(p)!=v[2] or meta(p)!=v[:2]:raise ValueError('Restore drift '+k)
run()


