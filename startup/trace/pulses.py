"""Per-launch process counters and offline concentration of read calls before forms."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
from time import monotonic, sleep

def collect(trial, seconds):
    """Poll only a process already identified by DevBench and carrying its birth stamp."""
    import psutil
    until = monotonic()+seconds
    with (trial/'pulse.csv').open('x',encoding='utf-8',newline='') as stream:
        out = csv.writer(stream)
        out.writerow(('time','label','kind','pid','born','cpu','kernel','read_count',
                      'read_bytes','thread_cpu','write_count','write_bytes','other_count'))
        while monotonic() < until and not (trial/'stop').exists():
            sleep(.20)
            try:
                state = json.loads((trial/'ours.json').read_text(encoding='utf-8-sig'))
                if state['lease']=='released':
                    break
                if not state.get('stamp') or not state.get('mo'):
                    continue
                _,pid,ticks = state['stamp'].split('-')
                born = (int(ticks)-621355968000000000)/1e7
                process = psutil.Process(int(pid))
                if process.name().lower()!='skyrimse.exe' or abs(process.create_time()-born)>.02:
                    continue
                while process.is_running() and monotonic()<until:
                    current = json.loads((trial/'ours.json').read_text(encoding='utf-8-sig'))
                    if any(current.get(k)!=state[k] for k in ('lease','stamp','label','mo')):
                        break
                    values = process.io_counters()
                    now = datetime.now().astimezone()
                    cpu = process.cpu_times()
                    out.writerow((now.isoformat(),state['label'],'SkyrimSE',pid,born,
                                  cpu.user+cpu.system,cpu.system,values.read_count,
                                  values.read_bytes,'{}',values.write_count,values.write_bytes,
                                  getattr(values,'other_count','')))
                    if (trial/'stop').exists():
                        return
                    sleep(.012)
                stream.flush()
            except (psutil.Error,FileNotFoundError,PermissionError,json.JSONDecodeError):
                stream.flush()


def concentration(samples, start, end):
    """Shortest observed interval containing at least 80% of calls. No interpolation."""
    left, right = (min(range(len(samples)),key=lambda i:abs((samples[i]['time']-t).total_seconds()))
                   for t in (start,end))
    rows = samples[left:right+1]
    if len(rows)<3 or any(abs((row['time']-t).total_seconds())>.400
                          for row,t in [(rows[0],start),(rows[-1],end)]):
        raise ValueError('Insufficient coverage')
    gaps = []
    for a,b in zip(rows,rows[1:]):
        dt = (b['time']-a['time']).total_seconds()
        if dt<=0 or b['reads']<a['reads'] or b['size']<a['size']:
            raise ValueError('Inconsistent sample sequence')
        gaps.append(dt)
    count = rows[-1]['reads'] - rows[0]['reads']
    if count<=0:
        raise ValueError('No read activity')
    best = None
    j = 1
    for i,a in enumerate(rows):
        while j<len(rows) and (rows[j]['reads']-a['reads'])*5<count*4:
            j+=1
        if j>=len(rows):
            break
        b = rows[j]
        elapsed = (b['time']-a['time']).total_seconds()
        if best is None or elapsed < best[0]:
            best = elapsed,a,b
    seconds,a,b = best
    n = b['reads']-a['reads']
    size = b['size']-a['size']
    # This is a sample mean. IO counters alone cannot identify the individual
    # byte counts or whether any read was zero length.
    tiny = [(v['reads']-u['reads'], (v['time']-u['time']).total_seconds())
            for u,v in zip(rows, rows[1:]) if v['reads']-u['reads']>0 and
            v['reads']-u['reads']==v['size']-u['size']]
    return dict(samples=len(rows),max_spacing_ms=round(max(gaps)*1000,3),
                sampled_reads=count,sampled_bytes=rows[-1]['size']-rows[0]['size'],
                mean_one_byte_samples=len(tiny), mean_one_byte_reads=sum(x for x,_ in tiny),
                mean_one_byte_s=round(sum(t for _,t in tiny),6),
                start_s=round((a['time']-start).total_seconds(),6),
                stop_s=round((b['time']-start).total_seconds(),6),
                burst_s=round(seconds,6),burst_reads=n,burst_bytes=size,
                mean_bytes_per_call=round(size/n,2))


if __name__=='__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('trial',type=Path)
    cli.add_argument('--seconds',type=int,default=2100)
    args=cli.parse_args()
    collect(args.trial,args.seconds)
