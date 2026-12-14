"""Audit the local evidence used to optimize modules, omitting full machine paths."""
from datetime import datetime
import json
from pathlib import Path
import re
from target import ROOT, PRIVATE, fingerprint as sha, need
from rebuild import PROJECTS, check_graph, verify_binary


def read(p):
    return json.loads(p.read_text('utf-8-sig'))


def report():
    t=PRIVATE/'sampleCompilerTrial'
    source=PRIVATE/'trained84'
    target=ROOT/'verification/compilerTraining'
    plan=read(t/'compiler.json')
    need(plan['mode']=='sample','training type')
    stages={}
    for tag in ['B1','B2','B3']:
        d=t/tag
        folder=source/'counters'/(t.name+'-'+tag)
        samples=read(folder/'samples.json')
        pid=samples['pid']
        result=read(d/'result.json')
        begin=datetime.fromisoformat(result['timestamps']['game'])
        end=datetime.fromisoformat(result['timestamps']['menu'])
        need(pid==result['session']['game_pid']==read(d/'arrival.json')['pid'],'PID mismatch')
        menu=read(d/'menu.json')
        need(menu['main'] and menu['inputReady'] and menu['controlsReady'],'no menu confirmation')
        need(len(samples['samples'])==len(plan['clients']),'capture count')
        sums={}
        for name,entry in samples['samples'].items():
            p=folder/entry['sample']
            need(p.parent==folder and re.fullmatch(re.escape(Path(name).stem)+r'-Startup!\d+\.pgc',p.name),'sample kind')
            need(sha(p)==entry['sha256'] and entry['instrumented']==plan['clients'][name]['sha256'],'provenance')
            stamp=p.stat().st_mtime
            need(begin.timestamp()<stamp and abs(stamp-end.timestamp())<=6,'stale capture')
            sums[name]=dict(sha256=sha(p),size=p.stat().st_size,menu_delta_ms=round((stamp-end.timestamp())*1000,3))
        stages[tag]=dict(pid=pid,menu=end.isoformat(),input=menu['inputReady'],counters=sums,used=tag!='B1')
    result={}
    for key,(_,_,name,_) in PROJECTS.items():
        d=source/key
        spec=read(d/'build.json')
        check_graph(spec)
        optimized=read(d/'optimized/image.json')
        merged=read(d/'profile-sample/merged.json')
        proof=verify_binary(Path(spec['reference']),d/'optimized'/name,False)
        need(proof['reference']==plan['clients'][name]['baseline'],'wrong original')
        need(all(optimized[k]==v for k,v in proof.items()),'changed file')
        need(merged['sources']==[dict(pid=r['pid'],sha256=r['counters'][name]['sha256'],
             bytes=r['counters'][name]['size']) for r in stages.values() if r['used']],'other source')
        need(optimized['functions'][0]/optimized['functions'][1]>=.95,'insufficient coverage')
        result[name]=dict(baseline=proof['reference'],optimized=proof['sha256'],trained=plan['clients'][name]['sha256'],
             units=len(spec['units']),functions=optimized['functions'],bytes=proof['bytes'],
             original_bytes=Path(spec['reference']).stat().st_size,pgd_merged=merged['hash'])
    after=read(t/'verified.json')
    need(after['lease_released'] and after['rootbuilder'] and not after['running'],'trial active')
    ini=read(t/'ini-check.json')
    need(ini['only_counter'] and ini['delta']==3 and read(t/'images-before.json')==read(t/'images-after.json'),'settings')
    data=dict(captures=stages,proof=result,restoration={k:v for k,v in after.items() if not isinstance(v,(list,dict))},
              mo2_count=ini['delta'],helper=plan['helper']['sha256'])
    path=target/'evidence.json'
    if path.exists():need(read(path)==data,'previous study differs')
    else:
        with path.open('x',encoding='utf8') as f:json.dump(data,f,indent=2)
    for name,r in result.items():print(name,r['units'],r['functions'],r['original_bytes'],r['bytes'])


if __name__=='__main__':report()
