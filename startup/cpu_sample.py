"""Record Windows system CPU utilisation locally without altering other jobs."""
from ctypes import WinDLL, byref, c_ulonglong, get_last_error, WinError
from datetime import datetime
from pathlib import Path
from time import sleep
import argparse


def sample():
    idle, kernel, user = c_ulonglong(), c_ulonglong(), c_ulonglong()
    if not get_times(byref(idle), byref(kernel), byref(user)):
        raise WinError(get_last_error())
    return (idle.value, kernel.value + user.value)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('output', type=Path)
    ap.add_argument('--seconds', type=int, default=180)
    ap.add_argument('--stop-file', type=Path, help='End this recording if this path exists')
    args = ap.parse_args()
    get_times = WinDLL('kernel32', use_last_error=True).GetSystemTimes
    idle, total = sample()
    with args.output.open('x', encoding='utf-8') as out:
        print('time,busy_percent', file=out)
        for _ in range(args.seconds):
            sleep(1)
            if args.stop_file and args.stop_file.exists():
                break
            i, t = sample()
            if t > total:
                busy = 100 * (1 - (i-idle) / (t-total))
                print(f'{datetime.now().astimezone().isoformat()},{busy:.1f}', file=out, flush=True)
            idle, total = i, t
