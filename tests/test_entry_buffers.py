from startup.buffers.verify import entries,groups
import unittest


class EntryBuffers(unittest.TestCase):
    def test_counts_fail_closed(self):
        head="STARTUPENTRY1 "
        for m,row in enumerate(("42 0 0 0 0 0 0 0 0 0","42 1 44 40 3 85 0 0 415 1","42 2 44 40 3 0 0 41 415 1")):
            s=head+row
            self.assertEqual(entries(s,42,m)['mode'],m)
            for invalid in (s+"\n"+s,s+" 0",s.replace("42 ","68 "),s.replace("40 3","40 2"),head):
                if invalid!=s:
                    with self.assertRaises(ValueError):entries(invalid,42,m)

    def test_signatures_and_markers(self):
        common=("Found 75 record model uses of 40 meshes\nPlanned 30 mesh families with 10 variant paths\n"
                "Data-load work done in 800 ms: offline output 10 ms, uses 1 ms, plan 5 ms, streams 3 ms, records 2 ms\n")
        original=common+"StartupGroup1 42 0 1 75 55 10 0 0 0\nStartupGroup2 42 0 1 0 0 75 80 63 40 51 52 30 10"
        fast=common+"StartupGroup1 42 1 0 75 50 7 5 70 800\nStartupGroup2 42 1 0 76 2 0 0 0 0 14695981039346656037 7640891576956012809 30 10"
        self.assertEqual(groups(original,42,0,1)['plan']['members'],40)
        self.assertEqual(groups(fast,42,1,0)['time_ms']['uses'],1)
        for invalid in (fast.replace('70 800','70 90000000'),fast.replace('75 50','45 50'),
                        fast.replace('2 0 0 0','2 5 0 0'),fast.replace('76 2','0 2'),fast.replace('7640891576956012809','0'),original):
            with self.assertRaises(ValueError):groups(invalid,42,1,0)
