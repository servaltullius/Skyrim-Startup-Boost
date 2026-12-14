"""Create isolated KID source/objects for a complete old/new comparison."""
from pathlib import Path
from hashlib import sha256
import argparse
import re
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SRC=ROOT/'.local/kid'
OUT=ROOT/'.local/kidVS'
HASHES={
    'include/DependencyResolver.h':'697af51bee13f423658f7dd0a4e20abafab2cbdd70c15f483a5d58684344ca25',
    'include/KeywordData.h':'e04761469966300320ecc55d61c408600e144622422178197490103faaf79054',
    'include/KeywordDependencies.h':'02ca9ad823506ee2a56818f74e39caa989ef390a72ff5545fc3b6f2dcca860e3',
    'src/LookupFilters.cpp':'c0db5c5c5e4bde5e42cd093baf7c5d50327e0d0dde4fa7759d1950b093ab8791',
    'src/LookupForms.cpp':'4285552d119a1fcc5ec2b30ea01eefaf08b803d5621a8c065558c3da87d4c330',
    'src/Distribute.cpp':'0c2b015a4d894b51a739245d51a8e67eb3f52ef3bb8d1e352e12742d30de5a5d',
    'include/LookupFilters.h':'a0dafea552a70c2929522c7019eec6062e669086ec913c1a43f2ca7b43b1152d',
}
INC='#include "../../../../startup/rules/Activity.h"\n'
EDID='''auto original = [&]() -> RE::BGSKeyword* {
                @ORIGINAL
            };
            auto* session=::startup::rules::active;
            if (!session) return original();
            auto& c=session->keywords;
            const bool audit=c.audit(session->enabled());
            const auto result=session->lengths.find(a_keywordArray,std::string_view(a_edid.c_str()));
            if (audit) {
                ++c.checked;
                const auto expected=original();
                if (result != expected) ++c.errors;
                return expected;
            }
            ++c.used;
            return result;'''
DEP='''bool dependsOn(Node* const node, std::stack<Value>& path) const
        {
            auto* session=::startup::rules::active;
            if (!session || !path.empty()) return referenceDepends(node,path);
            auto& c=session->deps;
            if (c.audit(session->enabled())) {
                std::stack<Value> result;
                const auto found=session->visits.search(this,node,result);
                const auto ref=referenceDepends(node,path);
                ++c.checked;
                if (found!=ref || path!=result) ++c.errors;
                return ref;
            }
            ++c.used;
            return session->visits.search(this,node,path);
        }

        '''
REGEX='''auto* session=::startup::rules::active;
        if (session) {
            auto& c=session->expressions;
            const bool audit=c.audit(session->enabled());
            auto trial=a_string;
            @FAST
            if (!audit) {
                ++c.used;
                a_string=std::move(trial);
                return;
            }
            @BASE
            ++c.checked;
            if (trial!=a_string) ++c.errors;
            return;
        }
        @BASE'''


def change(s,old,new):
    if s.count(old)!=1:
        raise ValueError(old)
    return s.replace(old,new)


def alter(files):
    k='include/KeywordData.h'
    s=files[k]
    first=s.index('// iterate from last added')
    last=s.index('\n\t\t}',first)
    files[k]=INC+s[:first]+EDID.replace('@ORIGINAL',s[first:last])+s[last:]
    k='include/DependencyResolver.h'
    s=files[k]
    i=s.index('bool dependsOn(Node* const')
    j=s.index('/// May throw',i)
    files[k]=INC+s[:i]+DEP+s[i:j].replace('dependsOn(', 'referenceDepends(')+s[j:]
    k='src/LookupForms.cpp'
    s=change(files[k],'bool empty = true;', '::startup::rules::Lifetime scope;\n\t\tbool empty = true;')
    files[k]=INC+change(s,'return !empty;', 'scope.work.report();\n\t\treturn !empty;')
    k='src/LookupFilters.cpp'
    s=files[k]
    i=s.index('a_string = srell::regex_replace(')
    j=s.index('\n\t}',i)
    base=s[i:j]
    parts=[]
    for n,line in enumerate(base.splitlines()):
        left,expr=line.strip().split('srell::regex(',1)
        pattern,tail=expr.rsplit('), ',1)
        parts.append(f'static thread_local const srell::regex re{n}({pattern});')
        parts.append(f'trial=srell::regex_replace(trial,re{n}, {tail}')
    if len(parts)!=6:
        raise ValueError('sanitizer changed')
    files[k]=INC+s[:i]+REGEX.replace('@BASE',base).replace('@FAST','\n            '.join(parts))+s[j:]


def plan():
    files={}
    for p in [*(SRC/'src').glob('*.cpp'),*(SRC/'include').glob('*.h')]:
        key=p.relative_to(SRC).as_posix()
        if p.name in ('PCH.h','Cache.h','Defs.h','LogBuffer.h','Version.h'):
            continue
        data=p.read_bytes().replace(b'\r\n',b'\n')
        if key in HASHES and sha256(data).hexdigest()!=HASHES[key]:
            raise ValueError(key)
        files[key]=data.decode('utf-8-sig')
    if set(HASHES)-set(files):
        raise ValueError('missing base sources')
    alter(files)
    g=(OUT/'build.ninja').read_text(encoding='utf8')
    if 'TAKEALOOK' in g.upper() or 'COPY_OUTPUT:BOOL=ON' in (OUT/'CMakeCache.txt').read_text(encoding='utf8'):
        raise ValueError('build graph must not deploy')
    new=OUT/'Queries'
    name='po3_KeywordItemDistributor'
    for ext in ('dll','lib','pdb'):
        g=g.replace(name+'.'+ext,name+'Queries.'+ext)
    original='-I"'+str(SRC/'include')+'"'
    if original not in g:
        raise ValueError('no target include')
    g=g.replace(original,'-I"'+str(new/'include')+'" '+original)
    def escape(p):
        return str(p).replace(':','$:').replace(' ','$ ')
    for f in files:
        if f.endswith('.cpp'):
            p=Path(f)
            g=change(g,escape(SRC/p)+' |',escape(new/p)+' |')
            obj=name+'.dir\\src\\'+p.name+'.obj'
            if g.count(obj)!=2:
                raise ValueError(obj)
            g=g.replace(obj,obj.replace('.obj','.queries.obj'))
    return {**{new/f:data for f,data in files.items()},OUT/'Filtered.ninja':g}


def prepare(verify=False):
    outputs=plan()
    for p,s in outputs.items():
        if p.exists():
            if p.read_text(encoding='utf8')!=s: raise ValueError(p)
        elif verify:
            raise ValueError(p)
        else:
            p.parent.mkdir(parents=True,exist_ok=True)
            with p.open('x',encoding='utf8',newline='\n') as f:f.write(s)
    print('KID prepared',len(outputs))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    prepare(parser.parse_args().verify)
