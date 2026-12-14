"""Tie a non-accelerating exclusion histogram to the observed game's PID."""
import re
import sys
from pathlib import Path
if __package__:
    from . import verify as raw
else:
    import verify as raw
FIELDS='unknown extended tooLong otherTree baseCase otherTop dataCase directChild depth innerSlash inputShape badName trailing unknownShape'.split()


def exclusions(text,v):
    assert_raw=v['mode']==1 and v['used']==0
    raw.check(assert_raw,'unexpected experiment')
    lines=re.findall(r'(?m)^.*?\bSTARTUPNAMES1 ([\d ]+)\s*$',text)
    raw.check(len(lines)==1,'missing or duplicate histogram')
    nums=[int(i) for i in lines[0].split()]
    raw.check(len(nums)==len(FIELDS)+1 and nums[0]==v['pid'],'histogram columns or PID')
    raw.check(sum(nums[1:])==v['foreign'],'exclusion coverage')
    return dict(zip(FIELDS,nums[1:]))


def inspect(d):
    v=raw.activity(d,1,raw=True)
    return exclusions(raw.read(d/'usvfs.log'),v)


if __name__=='__main__':
    p=raw.argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('mode',type=int,choices=[1])
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    counts=inspect(args.path/'B1' if args.out else args.path)
    if args.out:
        raw.audit_only(args.path,args.out,raw=True)
        raw.store(args.out/'exclusions.json',counts)
    print(counts)
