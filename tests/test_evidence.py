import copy
import tempfile
import unittest
from pathlib import Path
from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer
from groundsurf_thermal_link import evidence
from test_link import app

def layer():
    l=QgsVectorLayer('Point?crs=EPSG:25833&field=borehole_id:string&field=collar_z_m:double&field=from_depth_m:double&field=to_depth_m:double&field=unit:string&field=source:string&field=vertical_datum:string','Synthetic observations','memory')
    for start,end,unit in [(0,20,'sand'),(20,60,'clay'),(60,150,'sandstone')]:
        f=QgsFeature(l.fields());f.setGeometry(QgsGeometry.fromWkt('POINT (300000 5900000)'))
        f.setAttributes(['SYN-1',45,start,end,unit,'Synthetic teaching fixture; not field evidence','NHN'])
        l.dataProvider().addFeatures([f])
    l.selectAll()
    return l

class EvidenceTests(unittest.TestCase):
    def test_selected_layer(self):
        rows=evidence.from_layer(layer())
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[0]['x_m'],300000)
        self.assertEqual(evidence.summary(rows)['gaps'],0)
        self.assertEqual(evidence.summary(rows)['max_depth'],150)
    def test_roundtrip(self):
        rows=evidence.from_layer(layer())
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'data.csv';p.write_text(evidence.encode(rows))
            self.assertEqual(evidence.read_csv(p),rows)
    def test_gaps_preserved(self):
        rows=evidence.from_layer(layer());rows[1]['from_depth_m']=25
        self.assertEqual(evidence.summary(rows)['gaps'],1)
        self.assertEqual(evidence.validate_rows(rows)[1]['from_depth_m'],25)
    def test_bad_values(self):
        rows=evidence.from_layer(layer())
        for key,v in [('from_depth_m',10),('collar_z_m',None),('vertical_datum','other'),('source',''),('x_m',0)]:
            bad=copy.deepcopy(rows);bad[1][key]=v
            with self.assertRaises(ValueError):evidence.validate_rows(bad)
    def test_selection_and_crs(self):
        l=layer();l.removeSelection()
        with self.assertRaises(ValueError):evidence.from_layer(l)
        with self.assertRaises(ValueError):evidence.metre_crs('EPSG:4326')
    def test_fixture(self):
        rows=evidence.from_layer(layer())
        self.assertIn('Synthetic teaching fixture',evidence.encode(rows))
        self.assertEqual(evidence.read_csv(Path(__file__).with_name('synthetic-intervals.csv')),rows)

    def test_bgr_header_layer(self):
        from groundsurf_thermal_link import bgr
        from groundsurf_thermal_link.plugin import bgr_header_layer
        b=(13.39,52.49,13.41,52.51)
        r=bgr.parse({'type':'FeatureCollection','features':[
            {'geometry':{'type':'Point','coordinates':[13.4,52.5]},'properties':{'gml_ID':'synthetic-header','totalLength':42}},
            {'geometry':{'type':'Point','coordinates':[13.405,52.505]},'properties':{'gml_ID':'unknown-depth'}}
        ]},b)
        l=bgr_header_layer(r)
        self.assertEqual(l.featureCount(),2)
        self.assertEqual(l.crs().authid(),'EPSG:4326')
        self.assertNotIn('from_depth_m',l.fields().names())
        self.assertIn(bgr.CREDIT,l.customProperty('groundsurf/discovery'))
        self.assertEqual(next(f for f in l.getFeatures() if f['borehole_id']=='synthetic-header')['length_m'],42)
