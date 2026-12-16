from pathlib import Path
import hashlib,sys,json,os,stat
d,out=map(Path,sys.argv[1:])
assert d.is_dir() and not d.is_junction() and not d.is_symlink()
files={}
for p in sorted(d.rglob('*')):
 assert not p.stat(follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
 if not p.is_file():continue
 assert p.suffix.lower()=='.fco' and p.stat().st_size>0,p
 files[p.relative_to(d).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
assert files
manifest=json.dumps(files,ensure_ascii=False,sort_keys=True,indent=1).encode()
out.write_bytes(manifest)
print('FCL',out.name,len(files),hashlib.sha256(manifest).hexdigest())
