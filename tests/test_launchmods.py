"""Compare the MO2 read-only exchange against the live participant API."""
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from pathlib import Path
import sys,json
from startup.launchmods import render


class App:
    def __init__(self):self.props={}
    def property(self,key):return self.props.get(key)
    def setProperty(self,key,value):self.props[key]=value


class Order:
    def __init__(self,root):
        self.root=root
        self.current=root/'profiles'/'example'
        self.names=['메쉬 '+str(i)for i in range(130)]
        self.enabled={n:i%3!=0 for i,n in enumerate(self.names)}
        self.calls=0
        self.callbacks=[]

    def modList(self):return self
    def profilePath(self):return self.current.as_posix()
    def modsPath(self):return (self.root/'mods').as_posix()
    def allModsByProfilePriority(self):return self.names.copy()
    def state(self,name):
        self.calls+=1
        return 3 if self.enabled[name] else 1
    def subscribe(self,fn):self.callbacks.append(fn);return True
    onModStateChanged=onModInstalled=onModRemoved=onModMoved=subscribe


class LaunchState(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.app=App()
        core=SimpleNamespace(QCoreApplication=SimpleNamespace(instance=lambda:self.app))
        mobase=SimpleNamespace(ModState=SimpleNamespace(ACTIVE=2))
        mapping=patch.dict(sys.modules,{'PyQt6':SimpleNamespace(QtCore=core),'PyQt6.QtCore':core,'mobase':mobase})
        mapping.start()
        self.addCleanup(mapping.stop)
        self.org=Order(root)
        self.opts=dict(storage=str(root/'state'),instance=str(root),profile=str(self.org.current))
        g={'Path':Path,'mobase':mobase}
        exec((render.HERE/'provider.py').read_text('utf8'),g)
        self.provider=g['startup_root_dirs']
        self.env={}
        exec(render.script(None),self.env)
        self.a=self.env['ACTIVITY']
        self.owner=SimpleNamespace(_organiser=self.org,_strings=SimpleNamespace(moModsPath=self.org.modsPath()))
        for i in (2,3,61,85,90,127):
            (root/'mods'/self.org.names[i]/'Root').mkdir(parents=True)

    def produce(self,mode='try',result=None):
        self.a.begin(self.org,self.opts,mode,self.app)
        def old():
            return result if result is not None else [
                str(Path(self.org.modsPath())/n/'Root') for n in self.org.names
                if self.org.enabled[n] and (Path(self.org.modsPath())/n/'Root').exists()]
        return self.provider(self.owner,old)

    def consume(self,fast):
        self.org.calls=0
        rows=self.a.read(self.org,self.org,self.org.names,2)
        self.assertEqual(rows,[(k,self.org.enabled[k])for k in self.org.names])
        if fast:
            self.assertGreater(self.org.calls,1)
            self.assertLess(self.org.calls,8)
        else:self.assertGreaterEqual(self.org.calls,len(rows))
        return rows

    def test_only_one_consumer(self):
        self.assertEqual(len(self.produce()),4)
        self.consume(True)
        self.consume(False)
        self.a.check_after(self.org)
        self.assertTrue(self.a.stats['exit_match'])

    def test_audit_both(self):
        self.assertEqual(len(self.produce('check')),4)
        self.consume(False)
        self.assertTrue(self.a.stats['match'])
        self.assertFalse(self.a.stats['reuse'])

    def test_different_roots_keep_original(self):
        self.assertEqual(self.produce('check',['actual']),['actual'])
        self.consume(False)

    def test_disabled(self):
        self.assertIsNone(self.produce('direct'))
        self.consume(False)

    def test_change_event(self):
        self.produce()
        self.org.enabled[self.org.names[17]]=False
        self.org.callbacks[0]({})
        self.consume(False)

    def test_name_order(self):
        self.produce()
        self.org.names.reverse()
        self.consume(False)

    def test_profile(self):
        self.produce()
        self.org.current=self.org.current.parent/'second'
        self.consume(False)

    def test_changed_endpoint(self):
        self.produce()
        self.org.enabled[self.org.names[-1]]=True
        self.consume(False)

    def test_expiry(self):
        self.produce()
        key=self.a.wire+'Result'
        req=json.loads(self.app.props[key])
        req['at']-=9
        self.app.props[key]=json.dumps(req)
        self.consume(False)

    def test_malformed_reply(self):
        self.produce()
        self.app.setProperty(self.a.wire+'Result','{')
        self.consume(False)

    def test_no_original_rewrite_for_other_version(self):
        with self.assertRaises(ValueError):render.builder(b'new source')
