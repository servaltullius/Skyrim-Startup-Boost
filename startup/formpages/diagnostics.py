"""Cross-check the measured Engine Fixes image in a direct CPU comparison."""
import argparse,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from formpages.verify import PIN,check,load,store
from stacks.report import checksum
from stacks.plugin_symbols import build_images,images


def analyze(t,output,mods,providers):
    paths=images(mods,providers)
    name='enginefixes.dll'
    installed=load(ROOT/'verification/pluginSymbols/samples.json')['modules']
    check(set(paths)==set(installed) and name in paths,'unexpected modules')
    check(all(checksum(p).lower()==installed[k]['dll_sha256'] for k,p in paths.items()),'installed image changed')
    paths[name]=ROOT/'.local/efPaged95/EngineFixes.dll'
    check(checksum(paths[name])==load(t/'before.json')['plugins']['EngineFixes.dll']==PIN,'trial source')
    doc=load(output/'comparison.json')
    check(doc['plugins']['EngineFixes.dll']==PIN and doc['profiled']==['B6','B7'],'unverified samples')
    criteria=[('97-'+tag,t/tag,output/(tag+'-critical.json')) for tag in doc['profiled']]
    data=build_images(criteria,paths)
    for tag,row in data['runs'].items():
        print(tag, row[name]['data']['primary']['inclusive'],row[name]['data']['primary']['classified_here'],
              list(row[name]['data']['primary']['nearest_function'].items())[:4])
    store(output/'symbols.json',data)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('trial','results','mods','providers'):p.add_argument(key,type=Path)
    a=p.parse_args()
    analyze(a.trial,a.results,a.mods,load(a.providers))
