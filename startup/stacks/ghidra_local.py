"""Open an isolated local Ghidra project on the loopback port used by the desktop client."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import time


def stamp():
    return datetime.now(timezone.utc).isoformat()


def checksum(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest().lower()


def serve(binary, project, installation, state, pin):
    from ghidra_mcp.headless import HeadlessSession, HeadlessOptions
    from ghidra_mcp.backend import DeferredBackend
    if checksum(binary) != pin or binary.name != 'SkyrimSE.exe':
        raise ValueError('wrong game image')
    if not project.is_dir() or not state.is_dir() or state.parent != project:
        raise ValueError('unrecognized working folder')
    if any((state/name).exists() for name in ('stop','ready.json','closed.json')):
        raise ValueError('use a fresh session folder')
    class LocalSession(HeadlessSession):
        def _serve(self):
            import jpype
            sha=str(self._program.getExecutableSHA256()).lower()
            if sha!=pin or str(self._program.getName())!=binary.name:
                raise ValueError('project differs from source image')
            entry=jpype.JClass('com.lauriewired.ghidramcp.headless.HeadlessBackend')
            self._server=entry.start(self._program,8080)
            if int(self._server.getPort())!=8080:
                raise RuntimeError('unexpected server port')
            self.backend.set_ready('http://127.0.0.1:8080/')
    opts=HeadlessOptions(binary=binary,project_dir=project,project_name='SkyrimSE_'+pin[:16],
                         analyze=False,save=False,ghidra_install_dir=installation)
    session=LocalSession(opts,DeferredBackend(5,90,30))
    def record(name,**data):
        with (state/name).open('x',encoding='utf8') as f:
            json.dump(dict(pid=os.getpid(),sha256=pin,utc=stamp(),**data),f)
    session.start()
    try:
        session.load()
        record('ready.json',project=opts.project_name,port=8080)
        while not (state/'stop').exists():
            time.sleep(1)
    finally:
        session.close()
        record('closed.json')


if __name__=='__main__':
    logging.basicConfig(level=logging.INFO)
    p=argparse.ArgumentParser()
    for k in ('binary','project','installation','state'):
        p.add_argument(k,type=Path)
    p.add_argument('pin')
    serve(**vars(p.parse_args()))
