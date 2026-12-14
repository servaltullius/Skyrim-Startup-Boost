import unittest
from startup.combo.verify_unified import verify_client


class ClientUse(unittest.TestCase):
    def test_route_reporting(self):
        for name,used in [('SkyrimStartupForms',14),('SkyrimStartupPixels',28)]:
            head=name+' v0-1-2-0\n'
            def result(a,b,pid=81):
                return verify_client(head+'[I] STARTUPLINK1 81 '+a+' '+str(b),name,pid,True)
            self.assertTrue(result('true',0)['local'])
            self.assertEqual(result('false',used)['bytes'],used)
            for key,n in [('true',used),('false',0),('false',used+1),('other',0)]:
                with self.assertRaises(ValueError):result(key,n)
            with self.assertRaises(ValueError):result('true',0,82)
            with self.assertRaises(ValueError):verify_client(head,name,81,True)
            with self.assertRaises(ValueError):verify_client(head,name,81,False)
            with self.assertRaises(ValueError):verify_client(head+'STARTUPLINK1 81 true 0\n'*2,name,81,True)
            self.assertIsNone(verify_client(name+' v0-1-1-0',name,81,False))
