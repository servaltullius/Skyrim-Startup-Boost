from startup.stacks.heap_sites import site,summarize
import unittest


class Owners(unittest.TestCase):
    def test_one_site_and_overlap(self):
        r=summarize([('data',[0,1,2,1,3]),('late',[0,1,4]),('data',[0])],
                    {n:(s,'') for n,s in enumerate(['_malloc_base','std::vector<>::_Emplace_reallocate<>',
                    'Owner::Move','Owner::Outer','Site::Add'])})
        self.assertEqual((r['samples'],r['vector_growth_samples']),(3,2))
        self.assertEqual(r['sites'],{'Owner::Move':1,'Site::Add':1,'unresolved':1})

    def test_skip_runtime(self):
        self.assertEqual(site(['_free_base','std::basic_string<>::~basic_string','operator delete','A::Clear']),'A::Clear')
        self.assertEqual(site([]),'unresolved')
        with self.assertRaises(ValueError):
            summarize([('a',[])],{})
