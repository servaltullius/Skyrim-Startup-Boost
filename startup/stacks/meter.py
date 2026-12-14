"""Time series of system-wide utilization per CPU with no process details."""
import ctypes as c
import json
from pathlib import Path
import struct
import sys
import time
import psutil


def read_topology(buf,ncpus):
    cores={}
    offset=0
    while offset<len(buf):
        size,kind=struct.unpack_from('<II',buf,offset)
        if size<16 or size+offset>len(buf):raise ValueError('Unexpected CPU entry')
        if kind==0:
            group,logical,core=struct.unpack_from('<HBB',buf,offset+12)
            if group or logical in cores:return []
            cores[logical]=core
        offset+=size
    if set(cores)!=set(range(ncpus)):return []
    return [cores[i] for i in range(ncpus)]


def physical():
    fn=c.WinDLL('kernel32',use_last_error=True).GetSystemCpuSetInformation
    fn.argtypes=[c.c_void_p,c.c_uint32,c.POINTER(c.c_uint32),c.c_void_p,c.c_uint32]
    fn.restype=c.c_int
    n=c.c_uint32()
    fn(None,0,c.byref(n),None,0)
    if not 0<n.value<2**20:raise ValueError('CPU set size')
    buf=c.create_string_buffer(n.value)
    if not fn(buf,n,c.byref(n),None,0):raise c.WinError(c.get_last_error())
    return read_topology(buf.raw[:n.value],psutil.cpu_count())


def measure(folder):
    until=time.monotonic()+230
    dst=folder/'percpu.json'
    if dst.exists() or (folder/'launch.json').exists():raise ValueError('New trial required')
    cores=physical()
    samples=[]
    while time.monotonic()<until:
        a=time.time()
        busy=psutil.cpu_percent(interval=0.25,percpu=True)
        samples.append([a,time.time(),busy])
        if (folder/'menu.json').is_file():break
        if len(samples)>220 and not (folder/'launch.json').is_file():raise ValueError('No launcher')
    if not (folder/'menu.json').is_file():raise ValueError('No menu')
    with dst.open('x',encoding='utf-8') as f:
        json.dump(dict(cores=cores,samples=samples),f,separators=(',',':'))
    print(len(samples),'observations',len(cores),'logical processors')


if __name__=='__main__':
    measure(Path(sys.argv[1]))
