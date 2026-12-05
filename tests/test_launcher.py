import unittest
from unittest.mock import patch
from qgis.core import QgsApplication
from qgis.PyQt.QtWidgets import QMainWindow
from groundsurf_thermal_link import classFactory
from groundsurf_thermal_link import plugin

app=QgsApplication([],False)
app.initQgis()

class Iface:
    def __init__(self):
        self.window=QMainWindow()
        self.menu=[]
        self.toolbar=[]
    def mainWindow(self): return self.window
    def addPluginToMenu(self,name,action): self.menu.append(action)
    def addToolBarIcon(self,action): self.toolbar.append(action)
    def removePluginMenu(self,name,action): self.menu.remove(action)
    def removeToolBarIcon(self,action): self.toolbar.remove(action)

class LauncherTest(unittest.TestCase):
    def test_lifecycle_and_click(self):
        iface=Iface()
        p=classFactory(iface)
        with patch.object(plugin.QDesktopServices,'openUrl',return_value=True) as launch:
            p.initGui()
            p.initGui()
            launch.assert_not_called()
            self.assertEqual(len(iface.toolbar),1)
            p.action.trigger()
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0].toString(),plugin.URL)
            p.unload()
            p.unload()
            self.assertEqual(iface.menu,[])
            self.assertEqual(iface.toolbar,[])
    def test_url(self):
        self.assertEqual(plugin.URL,'https://groundsurf.net/start/#thermal')
