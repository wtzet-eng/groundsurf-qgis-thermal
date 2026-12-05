# SPDX-License-Identifier: GPL-3.0-or-later
"""One-click link to the GroundSurf application directory."""
from pathlib import Path
from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtGui import QDesktopServices, QIcon
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtWidgets import QMessageBox

NAME = 'GroundSurf Geothermal'
URL = 'https://groundsurf.net/start/#thermal'

class GeothermalPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None

    def initGui(self):
        if self.action is not None:
            return
        self.action = QAction(QIcon(str(Path(__file__).with_name('icon.svg'))), NAME, self.iface.mainWindow())
        self.action.setToolTip('Discover GroundSurf Thermal on the GroundSurf website')
        self.action.triggered.connect(self.open_thermal)
        self.iface.addPluginToMenu(NAME, self.action)
        self.iface.addToolBarIcon(self.action)

    def open_thermal(self):
        if not QDesktopServices.openUrl(QUrl(URL)):
            QMessageBox.warning(self.iface.mainWindow(), NAME, 'Could not open the website. Visit ' + URL)

    def unload(self):
        if self.action is not None:
            self.iface.removePluginMenu(NAME, self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action.deleteLater()
            self.action = None
