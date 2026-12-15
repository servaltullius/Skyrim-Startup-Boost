"""Passive DevBench observations after first-load HUD readiness."""
from hashlib import sha256
import json
from math import dist
import time

from startup.suite.compare_trials import require

OUTDOOR = 'TN_autotest_base'
INDOOR = 'Save120_TEST_WhiterunDragonsreach__________________________________________'
POINTS = (0, 10, 20, 35)


def fingerprints(records):
    # Hash sorted multisets, including counts. Do not export names or item lists.
    return {key: dict(count=rows.total(), sha256=sha256(
        json.dumps(sorted(rows.items()), separators=(',', ':')).encode()).hexdigest())
            for key, rows in records.items()}


def nearby(scene, refs):
    require(not refs['truncated'] and len(refs['refs']) == refs['count'], 'Incomplete actor scan')
    hostile = []
    for ref in refs['refs']:
        if int(ref['formId'],16) == 0x14:
            continue
        actor = ref['actor']
        require('hostileToPlayer' in actor, f"Missing hostility for {ref['formId']} {sorted(actor)}")
        if actor['hostileToPlayer'] and actor['alive']:
            hostile.append(dict(ref=ref['formId'], base=ref['base']['formId'],
                                distance=round(dist(scene['position'], ref['position'])),
                                loaded=actor['loaded3D'], attack=actor['attackState']))
    return sorted(hostile, key=lambda x: x['distance'])


def observe(call, start):
    def actor(function, form='0x14'):
        reply = call('papyrus', dict(action='call', script='Actor', function=function,
                                     self={'form': form}))
        require(reply['called'], 'Actor query failed')
        return reply['returned']

    samples = []
    for second in range(POINTS[-1] + 1):
        time.sleep(max(0, start + second - time.monotonic()))
        combat = actor('IsInCombat')
        elapsed = round(time.monotonic() - start, 3)
        require(type(combat) is bool, 'Missing combat state')
        values = call('inspect', dict(kind='player'))['actorValues']
        scene = call('inspect', dict(kind='scene'))
        refs = call('inspect', dict(kind='refs', formType='Actor', radius=8192, limit=1000))
        enemies = nearby(scene, refs)
        target = actor('GetCombatTarget') if combat else None
        if combat and (second in POINTS or not samples[-1]['combat']):
            for enemy in enemies:
                if enemy['loaded']:
                    aim = actor('GetCombatTarget', enemy['ref'])
                    enemy['target'] = aim['formId'] if aim else None
                    if aim and int(aim['formId'], 16) == 0x14:
                        race = actor('GetRace', enemy['ref'])
                        if race:
                            enemy['race'] = race['formId']
                            enemy['race_editor'] = race.get('editorId')
        menu = call('menu', dict(action='list'))
        require(menu['messageBoxOpen'] is False and 'HUD Menu' in menu['openMenus']
                and 'Loading Menu' not in menu['openMenus'], 'World interrupted')
        samples.append(dict(second=second, elapsed_s=elapsed, combat=combat,
                            health=values['health']['current'], magicka=values['magicka']['current'],
                            frame=call('inspect', dict(kind='state'))['frame'],
                            cell=scene['cell']['formId'], actors=refs['count'], hostile=enemies,
                            target=target['formId'] if target else None))
    return samples
