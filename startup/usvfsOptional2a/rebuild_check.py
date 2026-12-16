"""Check the extracted Corresponding Source by exercising both rebuilt DLLs."""
from pathlib import Path
import json
import shutil
import sys

from startup.usvfsOptional2a.identity import compare
from startup.usvfsOptional.offline import digest, equal, run


def verify(root, rebuilt):
    report = compare(root/'installed',rebuilt/'candidate')
    reference = json.loads((Path(__file__).resolve().parents[2]/'verification/usvfsOptional2a/offline.json').read_text())
    outputs=[]
    for arch in ('x64','x86'):
        name=f'Controller_{arch}.exe'
        tool=rebuilt/'candidate'/name
        shutil.copyfile(root/'candidate'/name,tool)
        dump=rebuilt/f'{arch}.edge'
        run(tool, root/'edge.tsv', dump)
        outputs.append(dict(arch=arch,sha256=digest(dump)))
    equal(outputs+reference['edge'])
    return dict(recompiled={k:v['candidate'] for k,v in report.items()},edge=outputs)


if __name__=='__main__':
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
