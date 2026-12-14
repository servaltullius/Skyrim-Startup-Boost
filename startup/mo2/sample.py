"""Record resource totals for only the two PIDs identified by an owned trial."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
from time import monotonic, sleep
import psutil


def collect(state, output, stop, seconds, *, threads=False):
    previous = None
    procs = {}
    with output.open('x', encoding='utf8', newline='') as out:
        writer = csv.writer(out)
        header = ('time','label','kind','pid','born','cpu','kernel','read_count',
                  'read_bytes','rss','private')
        writer.writerow(header + (('thread_cpu',) if threads else ()))
        until = monotonic()+seconds
        while monotonic() < until and not stop.exists():
            sleep(0.25)
            try:
                current = state.read_text(encoding='utf-8-sig')
                if current != previous:
                    new = json.loads(current)
                    if new.get('lease') == 'released':
                        return
                    pids = {}
                    if new.get('mo'):
                        pids['ModOrganizer'] = int(new['mo'])
                    if new.get('stamp'):
                        pids['SkyrimSE'] = int(new['stamp'].split('-')[1])
                    procs = {kind: psutil.Process(pid) for kind,pid in pids.items()}
                    label = new.get('label')
                    previous = current
                for kind, proc in procs.items():
                    if not proc.is_running() or proc.name().casefold() != kind.lower()+'.exe':
                        continue
                    with proc.oneshot():
                        cpu, io, mem = proc.cpu_times(), proc.io_counters(), proc.memory_info()
                        row = [datetime.now().astimezone().isoformat(), label, kind, proc.pid,
                               proc.create_time(),cpu.user+cpu.system, cpu.system,
                               io.read_count, io.read_bytes, mem.rss, mem.private]
                        if threads:
                            counters = {}
                            if kind == 'SkyrimSE':
                                counters = {t.id: t.user_time+t.system_time for t in proc.threads()
                                            if t.user_time+t.system_time > 0}
                            row.append(json.dumps(counters, separators=(',',':')))
                        writer.writerow(row)
                out.flush()
            except (psutil.Error, json.JSONDecodeError, PermissionError):
                continue


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('--seconds',type=int,default=1400)
    parser.add_argument('--threads',action='store_true',
                        help='Include cumulative game thread CPU times after verified connection')
    args = parser.parse_args()
    collect(args.trial/'ours.json', args.trial/'process.csv', args.trial/'stop', args.seconds,
            threads=args.threads)
