import unittest
from types import SimpleNamespace
from startup.stacks.loader_sites import assign,Parent,verify_reference,GAME,GAME_SHA


class LoaderSites(unittest.TestCase):
    def collection(self):
        return dict(image='02',entries={'15':['0x100','0x210']},
                    groups={'15':{'130':None,'138':0x80,'153':1}})

    def verify(self,doc):
        return verify_reference(SimpleNamespace(ranges={0x80:0x190}),{0x80:15},doc,
                                dict(installed=GAME_SHA,reference='02',checks=[dict(id=15,match=True)]),0x80)

    def test_match(self):
        self.assertEqual(self.verify(self.collection()),{15:{130:'indirect',138:'15',153:'other'}})

    def test_wrong_branches(self):
        for key in ['128','400','0130']:
            doc=self.collection()
            doc['groups']['15'][key]=None
            with self.assertRaises(ValueError):self.verify(doc)
        doc=self.collection()
        doc['image']='03'
        with self.assertRaises(ValueError):self.verify(doc)
        doc=self.collection()
        doc['entries']['15'][0]='0x101'
        with self.assertRaises(ValueError):self.verify(doc)

    def test_only_inner_in_recursion(self):
        parent=Parent({15:'indirect',20:'22'})
        assign([(GAME,100),(GAME,15),(GAME,20)],lambda x:x,{100:11,15:10,20:10},
               {10:parent},GAME)
        result=parent.export(1)
        self.assertEqual(result['groups'][0]['next'],[(11,1)])
        self.assertEqual(result['groups'][0]['target'],'indirect')
        self.assertEqual(result['named'],0)
        with self.assertRaises(ValueError):parent.export(2)

    def test_unmatched(self):
        parent=Parent({10:'18'})
        for s in [[(GAME,9)],[('worker',8),(GAME,11)],[('worker',1),(GAME,10)]]:
            assign(s,lambda _:1,{1:2},{2:parent},'worker')
        r=parent.export(3)
        self.assertEqual((r['samples'],r['matched'],r['named']),(3,1,1))
        self.assertEqual({x['target']for x in r['groups']},{'own','unmatched','18'})
