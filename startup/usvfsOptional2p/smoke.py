"""Verify the four tool launches and two stock controls, including restored settings."""
from pathlib import Path
import json
import re
import pefile

from startup.usvfsOptional2p.compare import EVIDENCE, load, require, restored, validate_install, vfs_log
from startup.usvfsOptional2p.identity import ORIGINAL_2P, sha

TOOLS = {'PG':'PG Patcher/PGPatcher.exe','AT':'SSE-AT/SSE-AT.exe',
         '86':'SSEEdit (4.1.5)/SSEEdit.exe','64':'SSEEdit (4.1.5)/SSEEdit64.exe'}


def inspect(folder, root):
    checks = restored(folder)
    validate_install(folder, EVIDENCE)
    final = load(folder/'restored.json')
    require(not final['changed'] and not final['added'], 'Tool restore drift')
    registered = load(folder/'register.json')
    copies = {Path(row['path']).name:Path(row['backup']) for row in registered}
    require('Plugins.sseviewsettings' in copies, 'Missing editor settings')
    for item in registered:
        require(Path(item['path']).read_bytes()==Path(item['backup']).read_bytes(), 'Settings drift')
    ids = load(EVIDENCE/'identity.json')
    at_logs = [Path(row['backup']) for row in load(folder/'newlogs.json') if 'SSE-AT' in row['path']]
    error = 'InstanceNotFoundError: The mod instance Portable > Default could not be found!'
    require(len(at_logs)==2 and all(error in p.read_text(encoding='utf8') for p in at_logs),
            'Different translator outcome')
    rows = []
    for arm,key in [('smoke',k) for k in TOOLS]+[('stock','AT'),('stock','PG')]:
        candidate = arm=='smoke'
        d = folder/(arm+key)
        launch, observed, exit_info = [load(d/(file+'.json')) for file in ('launch','observed','exit')]
        child = observed['child']
        exe = root/'TOOLS'/TOOLS[key]
        arch = 'x86' if key=='86' else 'x64'
        dll = 'usvfs_'+arch+'.dll'
        modules = {k.lower():v for k,v in observed['modules'].items()}
        require(exe.is_file() and pefile.PE(str(exe),fast_load=True).FILE_HEADER.Machine ==
                (0x14c if arch=='x86' else 0x8664), 'Wrong application architecture')
        require(modules[dll]['sha256']==ids[dll]['candidate' if candidate else 'stock']['sha256'],
                'Wrong loaded DLL')
        require(child==exit_info['pid'] and exit_info['code']=={'PG':-1,'AT':1}.get(key,0),'Exit code')
        raw = (d/'usvfs.log').read_bytes()
        log = vfs_log(raw,launch['mo_pid'],child,candidate,ORIGINAL_2P)
        require(re.search(r'inithooks called .*?in process .*?\\'+re.escape(exe.name)+r':'+str(child)+' ',
                          raw.decode('utf8','replace'),re.I),'Executable mismatch')
        if arch=='x86':
            require(b'proxy run successful' in raw and b'usvfs_proxy_x86.exe' in raw, 'Missing x86 proxy')
        row = dict(tool=exe.name,arch=arch,sha256=sha(exe.read_bytes()),vfs=log,exit_code=exit_info['code'])
        if key in ('PG','AT'):
            crt = modules['msvcp140.dll']
            require(Path(crt['path']).parent==exe.parent and crt['version']=='14.44.35211.0' and
                    crt['sha256']==ids[dll]['runtime']['checked'][exe.parent.name]['msvcp140.dll']['sha256'],
                    'App-local runtime mismatch')
            row.update(msvcp140_local=crt['version'],runtime_sha256=crt['sha256'],
                       outcome=error if key=='AT' else 'launcher cancelled before patching')
        else:
            name = exe.stem+'Exception.log'
            before = copies[name].read_bytes()
            held = (folder/'held'/copies[name].name).read_bytes()
            require(held.startswith(before),'Unknown exception log prefix')
            extra = held[len(before):].decode('utf-16le')
            row.update(exception_codes=re.findall(r'ExceptionCode: \$(\w+)',extra),
                       uia_event='UiaRaiseAutomationEvent' in extra,outcome='closed Module Selection')
        rows.append(row)
    return dict(rows=rows,settings_restored=True,protected_state=checks,
                protected_files=final['protected'],translator_error_logs=sorted(sha(p.read_bytes()) for p in at_logs))


if __name__=='__main__':
    print(json.dumps(inspect(Path('.local/opt2pSmoke'),Path('G:/TAKEALOOK')),indent=2))
