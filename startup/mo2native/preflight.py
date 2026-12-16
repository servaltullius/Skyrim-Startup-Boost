"""External pre-launch CPU check. Run only before MO2 launch, never at menu."""
from datetime import datetime, timezone
import json
import time


def busy_cores(before, after, logical):
    # psutil Windows system excludes idle. Interrupt and DPC are already in system.
    user, system, idle = (getattr(after,k)-getattr(before,k) for k in ('user','system','idle'))
    total = user+system+idle
    if min(user,system,idle)<0 or total<=0 or logical<=0:
        raise ValueError('CPU counters unavailable or reset')
    return (user+system)*logical/total


def sample(seconds=3):
    import psutil
    def idle_launcher():
        if any((p.info['name'] or '').lower() in
               ('modorganizer.exe','skyrimse.exe','skse64_loader.exe')
               for p in psutil.process_iter(['name'])):
            raise RuntimeError('Only measure background load before launch')
    idle_launcher()
    logical = psutil.cpu_count()
    start = time.monotonic()
    a = psutil.cpu_times()
    time.sleep(seconds)
    b = psutil.cpu_times()
    elapsed = time.monotonic()-start
    idle_launcher()
    cores = busy_cores(a,b,logical)
    return dict(time=datetime.now(timezone.utc).isoformat(), seconds=elapsed,
                logical_cores=logical, background_cores=cores,
                within_two_cores=cores<=2)


if __name__ == '__main__':
    result = sample()
    print(json.dumps(result))
    raise SystemExit(0 if result['within_two_cores'] else 2)
