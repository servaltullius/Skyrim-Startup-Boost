"""Regression checks for release matching, log boundaries and sample grouping."""
from datetime import datetime
from pathlib import Path
from unittest import TestCase
import importlib.util
import sys

ROOT=Path(__file__).resolve().parents[1]
def load_compass(name):
    spec=importlib.util.spec_from_file_location('compass_'+name,ROOT/'startup/compass'/f'{name}.py')
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


t=load_compass('timing')
p=load_compass('prepare')
GAME=datetime.fromisoformat('2026-12-12T23:59:54+09:00')
EQ='[2026-12-12 23:59:56.100] [log] [info] Compare Equipment NG Plugin Loaded'
CNO=('12/13/26 - 00:00:02.102456 [info] Loading CompassNavigationOverhaul 2.2.0.0...\n'
     'Succesfully loaded!\nSuccessfully registered for Infinity UI messages!\n'
     'Started loading HUD patches\nAfter replacing:\nFinished loading HUD patches\n')
SKSE='loading plugin "CompareEquipmentNG"\nloading plugin "CompassNavigationOverhaul"\n'


class TestCompass(TestCase):
    def test_distinct_formats_midnight(self):
        left,right,msg=t.compass(GAME,EQ,CNO,SKSE)
        self.assertAlmostEqual((right-left).total_seconds(),6.002456)
        self.assertEqual(msg['After replacing:'],1)
        quick=CNO.replace('12/13/26 - 00:00:02','12/12/26 - 23:59:56')
        left,right,msg=t.compass(GAME,EQ,quick,SKSE)
        self.assertAlmostEqual((right-left).total_seconds(),.002456)

    def test_missing_ambiguous_or_different_session(self):
        for eq,cno,skse in [(EQ,CNO.replace('12/13','12/12'),SKSE),(EQ+'\n'+EQ,CNO,SKSE),
                             (EQ,CNO+'[error] Aborted',SKSE),(EQ,CNO.replace('Infinity','Other'),SKSE),
                             (EQ,CNO,SKSE.replace('\n','\nloading plugin "other"\n',1))]:
            with self.assertRaises(ValueError):
                t.compass(GAME,eq,cno,skse)

    def test_repeated_sessions_and_configuration_changes(self):
        row=dict(config={'ini':'a'},game='1',compass='test',seconds={'gap':1})
        with self.assertRaises(ValueError):
            t.summarize([row,row])
        with self.assertRaises(ValueError):
            t.summarize([row,dict(row,game='2',config={'ini':'b'})])
        result=t.summarize([row,dict(row,game='2',seconds={'gap':2}),dict(row,game='3',compass='stock')])
        self.assertEqual(result['medians']['test']['gap'],1.5)
        self.assertEqual(result['medians']['stock']['gap'],1)

    def test_single_statement_only(self):
        wait=b'std::this_thread::sleep_for(6s);'
        self.assertEqual(p.replace_once(b'begin'+wait+b'end',wait,b''),b'beginend')
        for value in (b'none',wait+wait):
            with self.assertRaises(ValueError):
                p.replace_once(value,wait,b'')


    def test_hud_ownership_and_complete_capture(self):
        root='_root.HUDMovieBaseInstance.'
        c=root+'CompassShoutMeterHolder.Compass.'
        q=root+'QuestItemList.'
        paths=[c+'_name',q+'_name',c+'_visible',c+'_xscale',c+'SetUnits',c+'SetMarkers',q+'AddToHudElements']
        entries=[dict(ok=True,truncated=False,value=v) for v in ['Compass','QuestItemList',True,100,{},{},{}]]
        snapshot=dict(pid=500,paths=paths,values=dict(ok=True,results=entries))
        msgs=dict.fromkeys(['Started loading HUD patches','After replacing:',
                           'Finished loading HUD patches','QuestItemList added to HUD elements',
                           'Extensions initialization finished'],1)
        self.assertTrue(t.hud_snapshot(snapshot,dict(game_pid=500),msgs)['visible'])
        with self.assertRaises(ValueError):
            t.hud_snapshot(snapshot,dict(game_pid=501),msgs)
        entries[-1]['truncated']=True
        with self.assertRaises(ValueError):
            t.hud_snapshot(snapshot,dict(game_pid=500),msgs)
