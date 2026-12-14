"""Revalidate an archive after a changed shader input digest.

Tests use only local traces from known closed, owner-verified sessions.
Never promote the old cache or a new key based on bytecode overlap alone.
"""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import io, json, sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from shaders.compare import client
from combo.compare import load,read,check
REVIEW=ROOT/'.local/shaderReviewTrial'
OLD=ROOT/'.local/referenceTrial'


def decode(raw):
    if len(raw)<40 or sha256(raw[:-32]).digest()!=raw[-32:]:
        raise ValueError('Damaged shader archive')
    f=io.BytesIO(raw[:-32])
    def take(n):
        if n<0 or n>len(raw):
            raise ValueError('Bad blob length')
        data=f.read(n)
        if len(data)!=n:
            raise ValueError('Truncated archive')
        return data
    def u32():
        return int.from_bytes(take(4),'little')
    if u32()!=0x31534353:raise ValueError('Unsupported schema')
    count=u32()
    if not 0<count<=len(raw)//72:raise ValueError('Invalid entry count')
    entries={}
    for _ in range(count):
        key=take(32)
        code=take(u32())
        warnings=take(u32())
        if not code.startswith(b'DXBC') or len(code)<32 or key in entries:
            raise ValueError('Bad entry')
        entries[key]=(sha256(code).digest(),sha256(warnings).digest())
    if f.read(1):
        raise ValueError('Extra bytes after records')
    return entries


def archive(t):
    path=t/'held/SkyrimStartupShaders-v1.bin'
    raw=path.read_bytes()
    checksum=sha256(raw).hexdigest().upper()
    check(checksum==read(t/'cache.sha').strip(),'archive drift')
    return checksum,decode(raw)


def checked_run(t,tag,mode):
    d=t/tag
    m=load(d/'session.json')
    check(m['label']==tag and m['variant']=='B','unexpected pass')
    check(load(d/'menu.json')['pid']==m['game_pid'],'wrong process')
    return client(read(d/'SkyrimStartupShaders.log'),m['game_pid'],mode)


def approval():
    old_hash,base=archive(OLD)
    new_hash,updated=archive(REVIEW)
    original=checked_run(OLD,'B2','fast')
    scored={tag:checked_run(REVIEW,tag,mode) for tag,mode in
            [('B1','fill'),('B2','check'),('B3','fast'),('B4','fast')]}
    checked=scored['B2']
    check(all(row['signature']==checked['signature'] and row['calls']==original['calls']
              for row in scored.values()), 'changed request signature within test')
    check(checked['entries']==len(updated) and checked['compared']==checked['calls'],
          'incomplete original-compiler validation')
    check(Counter(base.values())==Counter(updated.values()),'bytecode or warning set changed')
    check(all(base[k]==updated[k] for k in base.keys()&updated.keys()), 'same input, different result')
    check(load(REVIEW/'before.json')['plugins']==load(OLD/'before.json')['plugins'],
          'suite binaries differ during control check')
    return dict(original_sha256=old_hash,reviewed_sha256=new_hash,entries=len(updated),
                identical_outputs=len(updated),shared_keys=len(base.keys()&updated.keys()),
                old_signature=original['signature'],signature=checked['signature'],calls=checked['calls'],
                reviewed_all=checked['compared'],reviewed=scored)


def reference_for(t,runs,ref):
    if all(row['shader_cache']['signature']==ref['shader_cache']['signature'] for row in runs):
        return ref
    ok=approval()
    check(archive(t)[0]==ok['reviewed_sha256'],'cache has not been validated')
    check(all(row['shader_cache']['signature']==ok['signature'] and
              row['shader_cache']['calls']==ok['calls'] for row in runs),
          'unreviewed request signature')
    return {**ref,'shader_cache':ok['reviewed']['B3']}


if __name__=='__main__':
    out=ROOT/'verification/shaderReview'
    out.mkdir(parents=True,exist_ok=True)
    r=approval()
    (out/'audit.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf8')
    print(r['entries'],r['reviewed_all'],r['shared_keys'])
