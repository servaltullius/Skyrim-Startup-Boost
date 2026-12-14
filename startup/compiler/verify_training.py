"""Verify the game startup event and runtime identity before using a profile."""
import argparse
from pathlib import Path
import sys
import re
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from combo.compare import load,read,check
from combo import verify_unified as prior
from overlap.verify import other_components


def inspect(d):
    prior.catalog(d.parent,d.name,prior.CACHE)
    c=prior.activity(d,full_after_audit=True,local=True)
    event=load(d/'arrival.json')
    check(re.findall(r'TrainingRuntime1 pid=(\d+) active=(\d+)',read(d/'ActiveStartup.log'))
          ==[(str(event['pid']),'1')],'training runtime')
    timings=other_components(d)
    print(d.name,event['pid'],c['links'],timings['data']['us'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('trial',type=Path)
    inspect(parser.parse_args().trial)
