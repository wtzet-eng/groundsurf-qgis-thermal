import copy
import json
import os
import unittest
from pathlib import Path
from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer
from groundsurf_thermal_link.plugin import selected_site, result_layer
from groundsurf_thermal_link.contract import site, result
app = QgsApplication([], False)
app.initQgis()
class LinkTests(unittest.TestCase):
    def setUp(self):
        self.layer = QgsVectorLayer('Polygon?crs=EPSG:25833', 'Synthetic site', 'memory')
        f = QgsFeature(self.layer.fields())
        f.setGeometry(QgsGeometry.fromWkt('POLYGON ((300000 5900000,300060 5900000,300060 5900060,300000 5900060,300000 5900000))'))
        self.layer.dataProvider().addFeatures([f])
        self.layer.selectAll()
    def test_select_transform(self):
        v = selected_site(self.layer, 'Synthetic QGIS site', 'DE', QgsProject.instance())
        x,y = v['geometry']['coordinates'][0][0]
        self.assertTrue(10 < x < 15 and 50 < y < 55)
        self.assertEqual(v['crs'],'EPSG:4326')
        self.assertEqual(v['geometry']['type'],'Polygon')
    def test_selection_required(self):
        self.layer.removeSelection()
        with self.assertRaises(ValueError):
            selected_site(self.layer,'Site','INT',QgsProject.instance())
    def test_point(self):
        l = QgsVectorLayer('Point?crs=EPSG:4326','point','memory')
        f = QgsFeature(l.fields());f.setGeometry(QgsGeometry.fromWkt('POINT (12 54)'))
        l.dataProvider().addFeatures([f]);l.selectAll()
        self.assertEqual(selected_site(l,'Point','INT',QgsProject.instance())['geometry']['coordinates'],[12,54])
    def test_invalid_contract(self):
        v = selected_site(self.layer,'Site','INT',QgsProject.instance())
        for key,bad in [('crs','EPSG:3857'),('id','no'),('geometry',{'type':'Point','coordinates':[181,54]})]:
            with self.assertRaises(ValueError):
                site({**v,key:bad})
    def test_result_layer_actual(self):
        path = os.environ.get('GS_LINK_RESULT')
        if not path:
            self.skipTest('Set GS_LINK_RESULT to actual Thermal solver output')
        r=json.loads(Path(path).read_text());l=result_layer(r)
        self.assertEqual(l.featureCount(),1)
        f=next(l.getFeatures())
        self.assertEqual(f['site_id'],r['request']['spatialContext']['id'])
        self.assertAlmostEqual(f['min_c'],r['summary']['minMonthlyEndFluidC'])
        bad=copy.deepcopy(r);bad['summary']['minMonthlyEndFluidC']+=1
        with self.assertRaises(ValueError):result(bad)
if __name__=='__main__':unittest.main()

class PluginLifecycle(unittest.TestCase):
    def test_init_show_unload(self):
        from qgis.PyQt.QtWidgets import QMainWindow
        from groundsurf_thermal_link import classFactory
        class Iface:
            def __init__(self):
                self.window = QMainWindow()
                self.menu = []
                self.toolbar = []
            def mainWindow(self): return self.window
            def addPluginToMenu(self, name, action): self.menu.append(action)
            def addToolBarIcon(self, action): self.toolbar.append(action)
            def removePluginMenu(self, name, action): self.menu.remove(action)
            def removeToolBarIcon(self, action): self.toolbar.remove(action)
        iface=Iface()
        plugin=classFactory(iface)
        plugin.initGui()
        plugin.show()
        self.assertEqual(len(iface.menu),1)
        self.assertEqual(len(iface.toolbar),1)
        self.assertEqual(plugin.dialog.windowTitle(),'GroundSurf Geothermal')
        plugin.unload()
        self.assertEqual(iface.menu,[])
        self.assertEqual(iface.toolbar,[])
