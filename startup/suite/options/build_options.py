"""Build offline launch options from release-pinned inputs. Run from the project root."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest().upper()


def build(base, out):
    ids = json.loads(Path("verification/usvfsOptional2p/revision1/identity.json").read_bytes())
    mo = json.loads(Path("verification/mo2native/refresh-always.json").read_bytes())
    launcher = "ModOrganizer.exe"
    bins = {n:base/"usvfsOptional2p1/candidate"/n for n in ids}
    pins = {n:(item["stock"]["sha256"], item["candidate"]["sha256"]) for n,item in ids.items()}
    bins[launcher] = base/"moAlways/build/modorganizer"/launcher
    pins[launcher] = (mo["stock_sha256"],mo["built_sha256"])
    for name,path in bins.items():
        if path.name!=name or sha(path)!=pins[name][1]:
            raise ValueError("Unexpected trial binary: "+name)
    csc=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    for key,title,selected in [("Full","MO2 Refresh + USVFS 2P.1",list(bins)),("USVFS","USVFS 2P.1",list(ids)),("MO2","MO2 Refresh",[launcher])]:
        source = 'internal static class Pins { public const string Title="'+title+'";\n'
        source += 'public static string[] Selected = new string[]{'+','.join(json.dumps(n) for n in selected)+'};\n'
        source += 'public static System.Collections.Generic.Dictionary<string,string[]> Files=new System.Collections.Generic.Dictionary<string,string[]>{\n'
        for name,(stock,trial) in pins.items():
            source += '{"'+name+'", new string[]{"'+stock+'","'+trial+'"}},\n'
        dest=out/key
        dest.mkdir(exist_ok=True,parents=True)
        meta=dest/"Pins.cs"
        meta.write_text(source+'};}\n')
        exe=dest/"BoostManager.exe"
        subprocess.run([str(csc),"/nologo","/codepage:65001","/target:winexe","/platform:x64","/optimize+","/debug-","/out:"+str(exe),
                        *["/resource:"+str(bins[n])+","+n for n in selected],str(meta),str(Path(__file__).with_name("Boost.cs"))],check=True)
        print(key,sha(exe))


if __name__=="__main__":
    build(Path(sys.argv[1]),Path(sys.argv[2]))
