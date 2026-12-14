import copy
import unittest
from startup.resourcework import verify as v

PH='[t] Game version : 1-6-1170-0\n[t] DATA LOADED\n[t] Installed StartPhotoMode console command\n[t] Installed StopPhotoMode console command\n'
FS='[t] Game version : 1-6-1170-0\n[t] DATA LOADED\n[t] Parsing .ILSTRINGS files took 100 ms. 550 localized strings found\n[t] Max subtitle distance: 1\n[t] Subtitle speaker color: 2\n'
IM=('[t] ResourceImages1 pid=37 mode=1 count=7 loaded=7 workers=4 slots=4 largest=1600 bytes=9900 '
    'compared=7 mismatch=0 fallback=0 order=0 us=2000\n')
SUB=('[t] ResourceStrings1 pid=37 mode=1 texts=550 identifiers=425 shape=5549 compared=1 '
     'mismatch=0 fallback=0 us=99000\n')


class Verify(unittest.TestCase):
    def test_actual_mode(self):
        a=v.measure(PH,FS,0,37)
        self.assertEqual(a['texts'],550)
        self.assertEqual(a['fast'],0)
        b=v.measure(PH+IM,FS+SUB,1,37)
        self.assertEqual(b['images']['compared'],7)
        self.assertEqual(v.measure(PH+IM,FS.replace('100 ms','1 s')+SUB,1,37)['elapsed'],1000)
        with self.assertRaises(ValueError):
            v.measure(PH+IM,FS.replace('100 ms','1 min')+SUB,1,37)
        c=v.measure(PH+IM.replace('mode=1','mode=2').replace('compared=7','compared=0'),
                    FS+SUB.replace('mode=1','mode=2').replace('compared=1','compared=0'),2,37)
        self.assertEqual(c['fast'],1)
        for bad in (0,2):
            with self.assertRaises(ValueError):v.measure(PH+IM,FS+SUB,bad,37)

    def test_image_failures(self):
        for before,after in [('order=0','order=1'),('loaded=7','loaded=6'),('mode=1','mode=0'),
                            ('pid=37','pid=38'),('mismatch=0','mismatch=1'),('compared=7','compared=6'),
                            ('workers=4','workers=9'),('largest=1600 bytes=9900','largest=64000000 bytes=90000000'),
                            ('fallback=0','fallback=1')]:
            with self.subTest(change=before),self.assertRaises(ValueError):
                v.measure(PH+IM.replace(before,after),FS+SUB,1,37)
        with self.assertRaises(ValueError):v.measure(PH+IM+IM,FS+SUB,1,37)

    def test_text_failures(self):
        for before,after in [('texts=550','texts=42'),('identifiers=425','identifiers=0'),
                            ('mismatch=0','mismatch=1'),('compared=1','compared=0'),
                            ('fallback=0','fallback=1'),('shape=5549','shape=0')]:
            with self.subTest(change=before),self.assertRaises(ValueError):
                v.measure(PH+IM,FS+SUB.replace(before,after),1,37)
        with self.assertRaises(ValueError):v.measure(PH,FS+'[t] error\n',0,37)

    def test_repeatability_requires_same_launch_check(self):
        sample=v.measure(PH+IM,FS+SUB,1,37)
        rows=[copy.deepcopy(sample) for _ in range(4)]
        for i,row in enumerate(rows):
            for key in ('images','strings'):
                row[key]['pid']=20+i
                if i==1:
                    row[key]['mode']=2
                    row[key]['compared']=0
                    row['mode']=2
        rows[2]['strings']['shape']+=1
        doc=dict(timings_eligible=False,restoration=dict(restored=dict(lease_released=True)),
                 observations=rows,reviewed=[5549,5550])
        self.assertEqual(len(v.repeatability(doc)),3)
        v.consistency(rows)
        rows[2]['strings']['shape']-=1
        with self.assertRaisesRegex(ValueError,'variation'):v.repeatability(doc)
        rows[2]['strings']['shape']+=1
        rows[2]['strings']['mismatch']=1
        with self.assertRaisesRegex(ValueError,'discrepancy'):v.repeatability(doc)
        with self.assertRaisesRegex(ValueError,'evidence'):v.consistency(rows)
        rows[2]['strings']['mismatch']=0
        rows[-1]['strings']['identifiers']-=1
        with self.assertRaisesRegex(ValueError,'coverage'):v.consistency(rows)

    def test_trial_marker(self):
        spec={n+'.dll':dict(trial=dict(sha=n))for n in (v.PH,v.FS)}
        for i,mode in enumerate([*v.TRIAL,0],1):
            files={k:d['trial']['sha']for k,d in spec.items()} if mode else {}
            if mode:files['SkyrimStartupResources.'+('audit' if mode==1 else 'fast')]='mark'
            expected=dict(tag='exit' if i==9 else 'B'+str(i),mode=mode,files=files)
            self.assertEqual(mode,v.selection(spec,i,expected,'mark'))
            bad=copy.deepcopy(expected)
            bad['files']['po3_PhotoMode.dll']='foreign'
            with self.assertRaises(ValueError):v.selection(spec,i,bad,'mark')
