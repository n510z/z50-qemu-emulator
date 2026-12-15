import unittest
from downstream_contract_lab import inspect,ROOT,parameter_set


class NativeDownstream(unittest.TestCase):
    def test_s87_s88_s89_separate_the_two_geometry_faults(self):
        ps=parameter_set(ROOT/'output/open-gate-s84/EG1630UR.BIN',width=3968)
        for build,suffix,expected in ((87,'UU',{'imp_output_rectangle_exceeds_input','pyramid_width_mismatch'}),
                                     (88,'UV',{'pyramid_width_mismatch'}),(89,'UW',set())):
            result=inspect((ROOT/f'output/open-gate-s{build}/EG1630{suffix}.BIN').read_bytes(),ps)
            self.assertEqual(set(result['hazards']),expected)
            self.assertFalse(result['recording_verified'])
            self.assertEqual(result['recording_outcome'],'unknown')

    def test_3440_all_consumers_read_actual_override(self):
        ps=parameter_set(ROOT/'output/open-gate-s83/EG1630UQ.BIN',width=3440)
        r=inspect((ROOT/'output/open-gate-s89/EG1630UW.BIN').read_bytes(),ps)
        self.assertEqual(r['resizer'],[3440,2268]);self.assertEqual(r['imp_rect'],[10,14,3420,2240])
        self.assertEqual(r['quarter'][0],860);self.assertEqual(r['eighth'][0],430)
        self.assertEqual(r['hazards'],[])

    def test_unarmed_and_bisect_are_distinct(self):
        image=(ROOT/'output/open-gate-s89/EG1630UW.BIN').read_bytes()
        self.assertEqual(inspect(image)['hazards'],[])
        ps=parameter_set(ROOT/'output/open-gate-s84/EG1630UR.BIN',width=3968,buffer_width=4000)
        self.assertIn('resizer_imp_raster_mismatch',inspect(image,ps)['hazards'])
        ps['quarter']=1000 | 500<<16
        self.assertIn('pyramid_width_mismatch',inspect(image,ps)['hazards'])


if __name__=='__main__':unittest.main()
