import unittest

from startup.walkcache.compare_suite import catalog_events, contrasts, observation


class WalkTests(unittest.TestCase):
    def test_generation_is_not_reuse(self):
        events = [{'event': 'request', 'selected': True},
                  dict(event='mapping', mode='CACHE', slot='two', stamp='1'*64, key='a'*64, seconds=.75),
                  dict(event='finished', code=0, status='verified')]
        self.assertEqual(catalog_events(events, 'Gen2')['seconds'], .75)
        for wrong in ('Gen1', 'On1', 'Off1'):
            with self.assertRaises(ValueError):
                catalog_events(events, wrong)
        events[1]['mode'] = 'LOAD'
        events[2]['status'] = 'reuse'
        self.assertEqual(catalog_events(events, 'On1')['mode'], 'LOAD')
        events[2]['code'] = 1
        with self.assertRaises(ValueError):
            catalog_events(events, 'On1')

    def test_audit_keeps_late_and_divergent_results_visible(self):
        line = ('[I] WALK_STUDY ahead=1 installed=1 restored=1 failed=0 ready=1 live=11 files=4 '
                'opens=2 ends=2 wait_us=3000 live_us=150 api_us=120 prepared=11 items=4 '
                'worker_us=3100 lead_us=-100 changed=0 names=0 sizes=0 attrs=0 errors=0')
        stats = observation(line, True)
        self.assertTrue(stats['equal'])
        self.assertLess(stats['lead_us'], 0)
        for old, new in [('errors=0', 'errors=1'), ('attrs=0', 'attrs=1'), ('prepared=11', 'prepared=9')]:
            self.assertFalse(observation(line.replace(old, new), True)['equal'])
        for invalid in ('restored=1', 'installed=1', 'ready=1'):
            with self.assertRaises(ValueError):
                observation(line.replace(invalid, invalid[:-1]+'0'), True)

    def test_pair_order_and_cost_of_mapping(self):
        def row(mo, game, load):
            return dict(menu=mo+game+50, load=load, phases=dict(mo_to_game=mo, game_to_input=game,
                        input_to_data=25, data_to_ready=25), spans=dict(game_device=game-6))
        data = dict(Off1=row(14, 16, 23), On1=row(15, 14, 24),
                    On2=row(17, 14, 23), Off2=row(14, 16, 23))
        result = contrasts(data)
        self.assertEqual([p['off_minus_on_s']['menu'] for p in result['pairs']], [1, -1])
        self.assertEqual(result['mean_s']['On']['menu'], result['mean_s']['Off']['menu'])
        self.assertEqual(result['mean_s']['On']['game_input'], 14)
        self.assertEqual(result['mean_s']['On']['load'], 23.5)
