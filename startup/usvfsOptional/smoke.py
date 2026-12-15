"""Cross-check the two manually observed SSEEdit module-selection screens with USVFS logs."""
from pathlib import Path
import json
import re

import pefile
from startup.usvfsOptional.compare import restored, validate_install, vfs_log
from startup.usvfsOptional.identity import sha
from startup.suite.compare_trials import load, require

OBSERVED = ('ccasvsse001-almsivi.esm','ccbgssse001-fish.esm','ccbgssse041-netchleather.esl')


def inspect(folder, root):
    checks = restored(folder,'smoke-final.json')
    validate_install(folder)
    tool = root/'TOOLS/SSEEdit (4.1.5)'
    rows = []
    for arch, name, expected in [('86','SSEEdit',0x14c), ('64','SSEEdit64',0x8664)]:
        exe = tool/(name+'.exe')
        pe = pefile.PE(data=exe.read_bytes(),fast_load=True)
        require(pe.FILE_HEADER.Machine==expected, 'Wrong editor architecture')
        p = folder/('smoke'+arch)
        launch = load(p/'launch.json')
        raw = (p/'usvfs.log').read_bytes()
        lines = raw.decode('utf8','replace')
        pid, = re.findall(r'inithooks called .*?in process .*?\\'+name+r'\.exe:(\d+) ',lines,re.I)
        log = vfs_log(raw, launch['mo_pid'],int(pid),True)
        if arch=='86':
            require('usvfs_proxy_x86.exe' in lines and 'proxy run successful' in lines, 'Missing x86 proxy')
        filename = name+'Exception.log'
        base = (folder/'backup'/filename).read_bytes()
        captured = (folder/'held'/filename).read_bytes()
        require(captured.startswith(base) and (tool/filename).read_bytes()==base, 'Exception log drift')
        extra = captured[len(base):].decode('utf-16-le')
        rows.append(dict(editor=name, title=launch['title'], machine=hex(expected),sha256=sha(exe.read_bytes()),
                         log=log, exception_codes=re.findall(r'ExceptionCode: \$(\w+)',extra),
                         uia_event='UiaRaiseAutomationEvent' in extra,
                         exception_log_restore='pre-run prefix length' if arch=='86' else 'pre-run SHA-256'))
    for filename in OBSERVED:
        require(not (root/'Stock Game/Data'/filename).exists() and
                (root/'mods/Creation Club Files'/filename).is_file(),'Unexpected file origin')
    require((tool/'SSEEdit_log.txt').read_bytes()==(folder/'backup/SSEEdit_log.txt').read_bytes(),
            'Editor log was not restored')
    return dict(rows=rows,observed_in_both_module_selection_dialogs=OBSERVED,
                action='cancel before module load',protected_state=checks,
                editor_settings_preimage_available=False, x86_exception_log_original_mtime_known=False)


if __name__=='__main__':
    print(json.dumps(inspect(Path('.local/opt2bSmoke'),Path('G:/TAKEALOOK')), indent=2))
