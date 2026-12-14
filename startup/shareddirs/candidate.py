"""Embedded only by the private mapper renderer. Standalone scanner stays authoritative."""
import json
import os
from pathlib import Path
import time


def present_inventory(options,paths):
    """Call only a known module that MO2 has already loaded. No late DLL load."""
    import ctypes as c
    handle,dword,wide=c.c_void_p,c.c_uint32,c.c_wchar_p
    binary=regular(Path(options['binary']))
    need(checksum(binary)==options['sha256'])
    library=regular(Path(options['instance'])/'usvfs_x64.dll')
    need(checksum(library)==options['snapshot_dll'])
    win=c.WinDLL('kernel32.dll',use_last_error=True)
    where=win.GetModuleHandleW
    where.argtypes=[wide]
    where.restype=handle
    h=where(library.name)
    need(h,'no module')
    locate=win.GetModuleFileNameW
    locate.argtypes=[handle,wide,dword]
    locate.restype=dword
    buf=c.create_unicode_buffer(32768)
    need(0<locate(h,buf,len(buf))<len(buf) and regular(Path(buf.value))==library,'module path')
    class Result(c.Structure):
        _fields_=[('files',c.c_uint64),('subfolders',c.c_uint64),('enabled',c.c_uint64),
                  ('reused',c.c_uint64),('stamp',c.c_ubyte*32)]
    result=Result()
    need(c.sizeof(result)==64)
    fn=c.WinDLL(library.name,handle=h).usvfsStartupInventoryV1
    fn.argtypes=[dword,c.POINTER(wide),dword,c.POINTER(Result)]
    fn.restype=dword
    tail=['catalog',*map(str,paths),*ROOTS]
    argv=(wide*len(tail))(*tail)
    code=fn(len(argv),argv,c.sizeof(result),c.byref(result))
    if code:return code,None
    need(0<result.reused<=result.enabled and result.files>0 and any(result.stamp))
    return 0,dict(files=result.files,subfolders=result.subfolders,enabled=result.enabled,
                  stamp=bytes(result.stamp).hex(),reused=result.reused)


def dir_inventory(options,paths):
    root=Path(options['storage'])
    details={'mode':'reference','used':False,'code':None,'match':None}
    t=time.perf_counter()
    try:
        directive=regular(root/'selection').read_bytes()
        need(directive in (b'check',b'use',b'reference'))
        mode=details['mode']=directive.decode('ascii')
        candidate=None
        if mode!='reference':
            code,candidate=present_inventory(options,paths)
            details.update(code=code,attempt=time.perf_counter()-t)
    except Exception as e:
        details['error']=type(e).__name__
        candidate=None
    if candidate is not None and mode=='use':
        result=candidate
        details['used']=True
    else:
        result=inventory(options,paths)
    if candidate is not None:
        details.update(reused=candidate['reused'],enabled=candidate['enabled'])
        if mode=='check':
            details['match']=all(candidate[k]==result[k] for k in ('files','subfolders','enabled','stamp'))
    details.update(stamp=result['stamp'],files=result['files'],subfolders=result['subfolders'],
                   seconds=time.perf_counter()-t)
    if options['audit']:
        try:
            exclusive(root/('reuse-'+str(os.getpid())+'.json'),json.dumps(details).encode('ascii'))
        except Exception:
            if details['used']:return inventory(options,paths)
    return result
