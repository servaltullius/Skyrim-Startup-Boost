import unittest
from startup.overlapcheck.audit import active
from startup.overlapcheck.costs import label,outermost,compare,bands


class Hypotheses(unittest.TestCase):
    def test_inactive_and_implicit(self):
        self.assertEqual(active(['a.esm','b.esp','C.ESL'],['b.esp','*c.esl'],{'a.esm'}),([0,2],1))
        for mods in (['b.esp','*b.ESP'],['*C.esl'],['*d.esp','*c.esl','*b.esp'],['a.esm','b.esp','*c.esl']):
            with self.assertRaises(ValueError):active(['a.esm','b.esp','C.esl'],mods,{'a.esm'})

    def test_ambiguous_exports(self):
        self.assertIsNone(label({'foo@@x','bar@@y'}))
        self.assertEqual(label({'foo@@x','foo@@y'}),'foo')
        class Names:
            resolve=lambda self,i: i
        self.assertEqual(outermost([('qt6core.dll',2),('qt6core.dll',3),('qt6core.dll',4)],Names(),
                                   {2:'inner',3:'outer',4:None}),'outer')
        self.assertEqual(outermost([('other.dll',2)],Names(),{2:'wrong'}),'unknown')

    def test_time_is_allowed_to_differ(self):
        z=dict(Records=5,Superseded=1,Bytes=300,EarlierBytes=90,UnpackedPayload=180,
               EarlierPayload=36,Compressed=0,EarlierCompressed=0)
        meta=dict(tagShifts=0,duplicatesInFile=0,unmapped=0,plugins=2,physical=5,distinct=4,counts=z,
                  bytes=414,headers=90,groups=1,byType={'TEST':dict(z)},digest='sample',seconds=1)
        entry=dict(checked=1,implicit=1,listed=3,inventory=meta)
        result=compare(entry,{**entry,'inventory':{**meta,'seconds':2}})
        self.assertEqual(result['percent'],{'Superseded':20,'EarlierBytes':30,'EarlierPayload':20})
        for k,v in [('bytes',1),('physical',1),('unmapped',1),('digest','change')]:
            with self.assertRaises(Exception):compare(entry,{**entry,'inventory':{**meta,k:v}})

    def test_nested_bands(self):
        select={'13760':dict(samples=10,owners={'skyrimse.exe':6,'decompression':2,'other':2},first=5,last=6),
                '13690':dict(samples=5)}
        row=dict(samples=15,selected=select,exclusive={'decompression':2})
        self.assertEqual(bands(row)['other'],2)
        select['13760']['samples']=9
        with self.assertRaises(Exception):bands(row)
