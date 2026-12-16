"""Sample a DevBench-launched MO2 process from outside it. Requires psutil."""
import json
from pathlib import Path
import time
from datetime import datetime


def capture(folder, include_threads=False):
    import psutil
    launch = json.loads((folder/'launch.json').read_bytes())
    proc = psutil.Process(launch['mo_pid'])
    if (proc.name().lower() != 'modorganizer.exe' or
            abs(proc.create_time()-datetime.fromisoformat(launch['mo']).timestamp()) > .01):
        raise ValueError('MO2 launch mismatch')
    samples = []
    start = time.monotonic()
    while time.monotonic()-start < 22:
        before = time.time_ns()
        cpu = proc.cpu_times()
        io = proc.io_counters()
        threads = proc.threads() if include_threads else ()
        samples.append(dict(begin=before, end=time.time_ns(), user=cpu.user,
                            kernel=cpu.system, reads=io.read_count, writes=io.write_count,
                            other=io.other_count, read_bytes=io.read_bytes,
                            threads={t.id: t.user_time+t.system_time for t in threads}))
        time.sleep(.025)
    with (folder/'mo-samples.json').open('x', encoding='utf8') as f:
        json.dump(dict(pid=proc.pid, samples=samples), f)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--threads", action="store_true", help="slow diagnostic mode")
    args = parser.parse_args()
    capture(args.folder, args.threads)
