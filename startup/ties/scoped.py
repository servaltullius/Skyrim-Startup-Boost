"""Build the restricted startup-only OAR variant alongside the earlier audit DLL."""
from prepare import generate, write, once, OUT
import argparse


def scoped():
    outputs={}
    for p,s in generate().items():
        if p.suffix=='.ninja':
            outputs[OUT/'Scoped.ninja']=s.replace('Ties.cpp','Scoped.cpp').replace('OpenAnimationReplacerTies.','OpenAnimationReplacerScoped.')
            continue
        s='#define STARTUP_STATIONARY_ONLY\n'+s
        if p.name=='OpenAnimationReplacerTies.cpp':
            s=once(s,'\t\tInitDefaultProjects();',
               '\t\t::startup::ties::InitialProjects lifetime;\n\t\tInitDefaultProjects();')
            s=once(s,'if (!StartupBatch::reference()) projectData->startupNames.emplace();',
               'if (::startup::ties::initialProjects && !StartupBatch::reference()) projectData->startupNames.emplace();')
            s=once(s,'const bool batch = !StartupBatch::reference();',
               'const bool batch = ::startup::ties::initialProjects && !StartupBatch::reference();')
            s=once(s,'::startup::ties::trace();',
               'if (::startup::ties::initialProjects) ::startup::ties::trace();')
        outputs[p.with_name(p.name.replace('Ties.cpp','Scoped.cpp'))]=s
    return outputs


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    write(scoped(),parser.parse_args().verify)
