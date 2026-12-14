from html.parser import HTMLParser
from unittest import TestCase
from startup.post.current import render,safe
from startup.reference.verify_direct import compare,WARM,PROFILED
from test_reference_direct import trials


def sample():
    rows=list(trials())
    for i,r in enumerate(rows[1:-1]):
        r.update(mapper={'mode':'CACHE' if i<2 else 'LOAD'},unified={'fast':1},
                 profiled=r['label'] in PROFILED,metadata={'complete':True})
    rows[5].update(navigation=dict(indices=[0,1,0]),save=dict(hud=True,player=True,frames=240),
                   order={'added':['one']})
    rows[5]['seconds']['save_pre_to_post']=21.8
    groups,delta=compare(rows)
    return dict(runs=rows,ordinary=WARM,profiled=PROFILED,groups=groups,reduction=delta,
                restoration=dict(restored={'lease_released':True},screenshot_bytes=2*10**9,images=5),
                package={'addon_verified':True,'files':37})


class Fragment(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tree=[]
    def handle_starttag(self,tag,attrs):
        if tag not in {'div','p','strong','table','thead','tbody','tr','th','td','ul','li'}:
            raise ValueError(tag)
        for k,v in attrs:
            if k!='style' or 'url(' in v:raise ValueError('external element')
        self.tree.append(tag)
    def handle_endtag(self,tag):
        if self.tree.pop()!=tag:raise ValueError(tag)


class CurrentDraft(TestCase):
    def test_pasteable_and_profile_runs_omitted(self):
        title,body=render(sample())
        self.assertIn('102.0초 → 61.0초',title)
        self.assertIn('61.00 / 62.00 / 60.00초',body)
        self.assertNotIn('200.00초',body)
        self.assertNotIn('G:',body)
        self.assertIn('21.80초',body)
        tree=Fragment()
        tree.feed(body)
        tree.close()
        self.assertFalse(tree.tree)
    def test_unknown_pack_cannot_export(self):
        for n in (None,0,36,40):
            d=sample()
            d['package']['files']=n
            with self.assertRaises(ValueError):render(d)

    def test_early_or_unverified_cannot_export(self):
        d=sample()
        d['runs'][5]['navigation']['indices']=[0]
        with self.assertRaises(ValueError):safe(d)
        d=sample()
        d['runs'][3]['profiled']=True
        with self.assertRaises(ValueError):safe(d)
        d=sample()
        d['groups']['stock']['mo_to_ready']['mean']=200
        with self.assertRaises(ValueError):safe(d)
