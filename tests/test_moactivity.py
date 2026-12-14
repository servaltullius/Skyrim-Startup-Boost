import unittest,os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as S
from unittest.mock import patch
from startup.moactivity.provider import startup_root_dirs
from startup.moactivity.verify import observations,signature
from startup.moactivity.profile import profile as classify,EMPTY
from startup.moactivity.render import builder


class RootSelection(unittest.TestCase):
    def setUp(self):
        td=TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path=Path(td.name)
        self.names=['빈 폴더','first','👒','off','second']
        self.active={'빈 폴더','first','👒','second'}
        self.calls=[]
        for item in self.names:(self.path/item).mkdir()
        for item in ['second','first','off']:(self.path/item/'Root').mkdir()
        (self.path/'👒'/'Root').touch()
        def state(name):
            self.calls.append(name)
            return 6 if name in self.active else 4
        runtime=S(allModsByProfilePriority=lambda:self.names,state=state)
        self.model=S(_organiser=S(modList=lambda:runtime,modsPath=lambda:str(self.path)),
                     _strings=S(moModsPath=str(self.path)))

    def test_fresh_order_and_membership(self):
        stats={}
        def read():return startup_root_dirs(self.model,2,stats)
        self.assertEqual(read(),[str(self.path/x/'Root') for x in ('first','👒','second')])
        self.assertEqual(stats,dict(names=5,queried=4))
        self.assertEqual(self.calls,self.names[1:])
        self.calls.clear()
        self.names.reverse()
        self.active={'off','빈 폴더'}
        (self.path/'빈 폴더'/'Root').mkdir()
        self.assertEqual(read(),[str(self.path/x/'Root') for x in ('off','빈 폴더')])
        self.assertEqual(self.calls,self.names)

    def test_does_not_cache_absence_or_guess(self):
        for bad in ('.','..','a/other','b\\sub','drive:alternate','trailing ','end.','\0'):
            with self.subTest(name=bad):
                self.names=[bad]
                self.assertIsNone(startup_root_dirs(self.model,2,{}))
        self.names=['first']
        with patch('os.stat',side_effect=PermissionError()):
            self.assertIsNone(startup_root_dirs(self.model,2,{}))
        self.model._strings.moModsPath=str(self.path/'x')
        self.assertIsNone(startup_root_dirs(self.model,2,{}))
        with self.assertRaises(ValueError):builder(b'unknown',self.path,self.path)

    def test_vanishing_positive_falls_back(self):
        self.names=['first']
        def state(name):
            (self.path/name/'Root').rmdir()
            return 2
        self.model._organiser.modList().state=state
        self.assertIsNone(startup_root_dirs(self.model,2,{}))

    def test_bad_comparison_cannot_pass(self):
        a=dict(pid=1,mode='check',fallback=False,fast_s=.1,original_s=.4,match=True,
               names=20,queried=3,roots=2,order='a'*64)
        self.assertEqual(signature(observations([a,a],'check',1)),[(2,'a'*64)]*2)
        for bad in [dict(match=False),dict(error='x'),dict(fallback=True),dict(mode='try'),
                    dict(pid=9),dict(queried=1),dict(fast_s=float('inf')),dict(order='aa')]:
            with self.assertRaises(ValueError):observations([a,dict(a,**bad)],'check',1)

    def test_pid_reuse_is_not_an_event_key(self):
        from startup.shareddirs.trial_events import startup_observation_dir
        from walkcache.verify_mapper import log,observation_dir
        base=self.path/'state'
        base.mkdir()
        self.assertEqual(observation_dir(self.path,'B1'),base)
        folder=base/'attempts'
        folder.mkdir()
        for i in [1,2]:
            tag='B'+str(i)
            (folder/'current').write_text(tag,encoding='ascii')
            (folder/tag).mkdir()
            d=self.path/tag
            d.mkdir()
            (d/'session.json').write_text('{"mo_pid": 101}',encoding='utf8')
            out=startup_observation_dir(base)
            self.assertEqual(out,observation_dir(self.path,tag))
            (out/'mo-101.jsonl').write_text('{"event":"'+tag+'"}\n',encoding='utf8')
            with (out/'reuse-101.json').open('x') as fp:fp.write('{}')
        self.assertEqual(log(self.path,'B1'),[dict(event='B1')])
        self.assertEqual(log(self.path,'B2'),[dict(event='B2')])
        (base/'mo-101.jsonl').touch()
        with self.assertRaises(ValueError):observation_dir(self.path,'B3')
        for bad in ('../B1','B1\n','B0','B-1','B1/other','C1'):
            (folder/'current').write_text(bad,encoding='ascii')
            with self.assertRaises(ValueError):startup_observation_dir(base)

    def test_exclusive_stack_selection(self):
        f=[EMPTY,'ModList::state','ModList::state','ModListProxy::state',
           'OrganizerCore::fileMapping','OrganizerCore::beforeRun']
        refs={'mo':{i:(s,None)for i,s in enumerate(f)}}
        stack=[('mo',i)for i in range(len(f))]+[('mobase.cp312.pyd',3)]
        out=classify([(0.1,1,stack),(.21,1,stack[:4]+stack[5:]),(.2,2,stack),
                      (.29,1,stack[:-1]),(.3,1,[('mo',1)]+stack)],refs)
        self.assertEqual(out['samples'],5)
        self.assertEqual(out['busiest'],4)
        self.assertEqual(out['via'],dict(python_mapping=1,python_before_run=1,other=1))
        self.assertEqual(out['empty'],3)
