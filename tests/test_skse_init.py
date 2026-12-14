import unittest
from hashlib import sha256
from startup.dispatch.initial import decode,aggregate


class SkseStartup(unittest.TestCase):
    def record(self):
        blocks=[b'SKSE64 runtime: initialize (v)\r\nchecking plugin ABC.dll\r\nchecking plugin DEF.dll\r\n',
                b'preinit complete\r\nloading plugin "ABC"\r\nloading plugin "DEF"\r\n',
                b'plugin ABC.dll (00000001 ABC 1) loaded correctly (handle 1)\r\n'
                b'plugin DEF.DLL (00000001 DEF 2) loaded correctly (handle 2)\r\n',
                b'dispatch message (0) to plugin listeners\r\ndispatch message (1) to plugin listeners\r\ninit complete\r\n']
        data=b''.join(blocks)
        v=dict(launcher=75,origin=0,utc=1_000_000_000,drift_ns=5,cpu_ns=124,ticks=14,
            events=[[len(b''.join(blocks[:i+1])),i*10**6,(i+1)*10**6] for i in range(4)],
            size=len(data),sha256=sha256(data).hexdigest())
        return v,data,dict(mo_pid=75,game_pid=441,game='1970-01-01T00:00:01+00:00',label='A1')

    def test_shared_lines(self):
        x=decode(*self.record())
        self.assertEqual(x['checks'][0]['min_ms'],0)
        self.assertTrue(x['loads'][0]['coalesced'])
        self.assertEqual(x['initialized_ms'],4)
        self.assertEqual(aggregate([x])['active'],2)
        with self.assertRaises(ValueError):aggregate([x,x])

    def test_reject_partial_mismatched_capture(self):
        v,data,s=self.record()
        for a,b in [(v,data[:-1]),(v,b'y'+data[1:]),(dict(v,launcher=7),data),
                    (dict(v,drift_ns=-20_000_000),data),(dict(v,events=v['events'][:-1]),data),
                    (dict(v,events=v['events'][::-1]),data)]:
            with self.assertRaises(ValueError):decode(a,b,s)
