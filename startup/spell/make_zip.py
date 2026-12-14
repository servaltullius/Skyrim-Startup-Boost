"""Create a local MO2 override only for the tested Spell Absorption Rework INI."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZipInfo

TARGET = 'SKSE/Plugins/SkyPatcher/spell/SpellAbsorptionRework/SpellAbsorptionRework.ini'
# This optional overlay was checked against this exact release. Refuse to
# package unseen revisions which could add filters or change distribution.
ORIGINAL = '0468125A854AB13A485D9876A5037EEC677537D86ED15842A003F05BCBBB75CD'
TESTED = '7702418CE0F9BF7728DFBEDA64127ABAE9C9C3D2A980156FFCEF1893CBD8A515'


def digest(data):
    return hashlib.sha256(data).hexdigest().upper()


def collapse(text):
    active = [v.strip() for v in text.splitlines() if v.strip()]
    if len(active)!=6 or any(':mgefsToAdd=' not in v for v in active[:2]):
        raise ValueError('Unrecognized effect rules')
    # A keyword and its complement cover all spells. Only a sequence of
    # identical, idempotent flag writes after all effect edits can be folded.
    present, absent = set(),set()
    for v in active[2:]:
        match = re.fullmatch(r'filterByKeywords(Excluded)?=([^|,:\s]+\|[0-9a-fA-F]+):setFlags=noabsorb',v)
        if not match:
            raise ValueError('Unexpected conditional or side effect')
        (absent if match[1] else present).add(match[2])
    if not present.intersection(absent):
        raise ValueError('Incomplete coverage')
    return '\r\n'.join(active[:2]+['','setFlags=noabsorb','']).encode('ascii')


def build(original, out):
    if digest(original)!=ORIGINAL:
        raise ValueError('Original spell INI differs. No override created.')
    candidate=collapse(original.decode('ascii'))
    if digest(candidate)!=TESTED:
        raise ValueError('Candidate differs from the in-game trial')
    out.parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(out,'x') as archive:
        archive.writestr(ZipInfo(TARGET),candidate)
    with ZipFile(out) as archive:
        if archive.namelist()!=[TARGET] or archive.read(TARGET)!=candidate:
            raise ValueError('Package verification failed')
    return dict(archive=out.name,sha256=digest(out.read_bytes()),entry=TARGET,
                original_sha256=ORIGINAL,trial_sha256=TESTED)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path,help='Path to the existing spell INI')
    parser.add_argument('archive',type=Path,help='New local MO2 archive')
    args=parser.parse_args()
    print(json.dumps(build(args.source.read_bytes(),args.archive),indent=2))

