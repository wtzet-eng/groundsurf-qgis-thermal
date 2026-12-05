import unittest
from groundsurf_thermal_link import bgr

class BgrTests(unittest.TestCase):
    def test_bounds(self):
        self.assertEqual(bgr.bounds_for({'geometry':{'type':'Point','coordinates':[13.4,52.5]}},.01),(13.39,52.49,13.41,52.51))
        with self.assertRaises(ValueError):bgr.validate_bounds((0,0,1,1))
        with self.assertRaises(ValueError):bgr.validate_bounds((12,52,13,53))
    def test_header_only(self):
        b=(13.39,52.49,13.41,52.51)
        row={'type':'Feature','geometry':{'type':'Point','coordinates':[13.4,52.5]},'properties':{'gml_ID':'synthetic','totalLength':42,'SGD':'BE'}}
        v=bgr.parse({'type':'FeatureCollection','features':[row,row,{'geometry':None}],'exceededTransferLimit':True},b)
        self.assertEqual(len(v['records']),1);self.assertEqual(v['records'][0]['length_m'],42);self.assertTrue(v['limited']);self.assertEqual(v['invalid'],1)
        self.assertNotIn('intervals',v['records'][0])
        self.assertEqual(bgr.parse({'type':'FeatureCollection','features':[]},b)['records'],[])
        with self.assertRaises(ValueError):bgr.parse({'error':{}},b)
