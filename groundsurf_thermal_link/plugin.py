# SPDX-License-Identifier: GPL-3.0-or-later
import json
import uuid
from pathlib import Path
from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature,
                       QgsField, QgsGeometry, QgsPointXY, QgsProject, QgsSettings, QgsVectorLayer)
from qgis.PyQt.QtCore import QUrl, QVariant
from qgis.PyQt.QtGui import QDesktopServices, QIcon
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtWidgets import (QDialog, QFileDialog, QInputDialog, QLabel,
                                 QMessageBox, QPushButton, QVBoxLayout)
from .contract import SCHEMA, site, read, result

NAME = 'GroundSurf Geothermal'

def selected_site(layer, name, jurisdiction, project):
    if not isinstance(layer, QgsVectorLayer) or not layer.crs().isValid() or layer.selectedFeatureCount() != 1:
        raise ValueError('Select exactly one point or polygon in a layer with a known CRS.')
    feature = next(layer.getSelectedFeatures())
    geom = QgsGeometry(feature.geometry())
    if geom.isEmpty() or not geom.isGeosValid():
        raise ValueError('Empty or invalid geometry.')
    transform = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem('EPSG:4326'), project)
    if int(geom.transform(transform)) != 0:
        raise ValueError('Coordinate transformation failed.')
    # GeoJSON is deliberately 2D; collar elevation is not inferred.
    g = json.loads(geom.asJson(12))
    def xy(v):
        if v and isinstance(v[0], (int, float)):
            return v[:2]
        return [xy(p) for p in v]
    g['coordinates'] = xy(g['coordinates'])
    return site(dict(schema=SCHEMA, id=str(uuid.uuid4()), name=name, jurisdiction=jurisdiction,
                     crs='EPSG:4326', geometry=g))

def result_layer(value):
    spatial, data = result(value)
    g = spatial['geometry']
    if g['type'] == 'Point':
        geom = QgsGeometry.fromPointXY(QgsPointXY(*g['coordinates']))
    else:
        geom = QgsGeometry.fromPolygonXY([[QgsPointXY(*p) for p in ring] for ring in g['coordinates']])
    if geom.isEmpty() or not geom.isGeosValid():
        raise ValueError('Invalid returned geometry.')
    layer = QgsVectorLayer(spatial['geometry']['type']+'?crs=EPSG:4326', 'Thermal site screening – '+spatial['name'], 'memory')
    provider = layer.dataProvider()
    provider.addAttributes([QgsField('site_id', QVariant.String), QgsField('years', QVariant.Int),
                            QgsField('min_c', QVariant.Double), QgsField('max_c', QVariant.Double),
                            QgsField('final_c', QVariant.Double), QgsField('status', QVariant.String)])
    layer.updateFields()
    f = QgsFeature(layer.fields())
    f.setGeometry(geom)
    f.setAttributes([spatial['id'], data['years'], data['min_c'], data['max_c'], data['final_c'], data['status']])
    if not provider.addFeatures([f])[0]:
        raise ValueError('Unable to create result layer.')
    layer.updateExtents()
    return layer

class GeothermalPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None
    def initGui(self):
        self.action = QAction(QIcon(str(Path(__file__).with_name('icon.svg'))), NAME, self.iface.mainWindow())
        self.action.triggered.connect(self.show)
        self.iface.addPluginToMenu(NAME, self.action)
        self.iface.addToolBarIcon(self.action)
    def unload(self):
        if self.dialog:
            self.dialog.close()
        if self.action:
            self.iface.removePluginMenu(NAME, self.action)
            self.iface.removeToolBarIcon(self.action)
    def show(self):
        if self.dialog:
            self.dialog.show()
            self.dialog.raise_()
            return
        self.dialog = QDialog(self.iface.mainWindow())
        self.dialog.setWindowTitle(NAME)
        layout = QVBoxLayout(self.dialog)
        note = QLabel('Closed-loop geothermal • local data\nSelect one point or polygon in QGIS. Export the site, then import it in Thermal. Results describe the site, not individual borehole locations.')
        note.setWordWrap(True)
        layout.addWidget(note)
        for label, fn in [('1. Export selected site', self.export_site), ('2. Open Thermal', self.open_thermal), ('3. Import Thermal result', self.import_result)]:
            b = QPushButton(label)
            b.clicked.connect(fn)
            layout.addWidget(b)
        self.dialog.resize(420, 230)
        self.dialog.show()
    def warn(self, exc):
        QMessageBox.warning(self.dialog, NAME, str(exc))
    def export_site(self):
        try:
            name, ok = QInputDialog.getText(self.dialog, NAME, 'Site name')
            if not ok:
                return
            jurisdiction, ok = QInputDialog.getItem(self.dialog, NAME, 'Site jurisdiction (not interface language)', ['INT', 'DE', 'PL'], 0, False)
            if not ok:
                return
            value = selected_site(self.iface.activeLayer(), name, jurisdiction, QgsProject.instance())
            path, _ = QFileDialog.getSaveFileName(self.dialog, NAME, 'thermal-site.gstsite', 'Thermal site (*.gstsite)')
            if not path:
                return
            target = Path(path)
            if target.suffix.lower() != '.gstsite':
                target = target.with_suffix('.gstsite')
            with target.open('x', encoding='utf-8') as stream:
                json.dump(value, stream, indent=2, allow_nan=False)
            QMessageBox.information(self.dialog, NAME, 'Saved locally. Open Thermal and import this .gstsite file. No attributes or engineering assumptions were exported.')
        except (ValueError, OSError, TypeError, KeyError, RuntimeError, OverflowError) as exc:
            self.warn(exc)
    def open_thermal(self):
        settings = QgsSettings()
        choice, ok = QInputDialog.getItem(self.dialog, NAME, 'Open Thermal', ['Local browser edition', 'Running local numerical engine'], 0, False)
        if not ok:
            return
        if choice == 'Running local numerical engine':
            url, ok = QInputDialog.getText(self.dialog, NAME, 'Paste the loopback URL printed by Thermal launch-engine.sh')
            if not ok:
                return
            address = QUrl(url.strip())
            if (address.scheme() != 'http' or address.host() != '127.0.0.1'
                    or not 1 <= address.port() <= 65535 or address.userInfo()
                    or address.path() not in ('', '/') or address.hasQuery() or address.hasFragment()):
                self.warn('Only a local http://127.0.0.1:PORT/ address is accepted.')
                return
        else:
            path, _ = QFileDialog.getOpenFileName(self.dialog, 'Select trusted local Thermal index.html', settings.value('GroundSurfGeothermal/index', ''), 'HTML (index.html)')
            if not path:
                return
            if Path(path).name != 'index.html' or not Path(path).is_file():
                self.warn('Choose the installed Thermal index.html.')
                return
            settings.setValue('GroundSurfGeothermal/index', path)
            address = QUrl.fromLocalFile(path)
        if not QDesktopServices.openUrl(address):
            self.warn('Unable to open the browser.')
            return
        QMessageBox.information(self.dialog, NAME, 'Import the exported .gstsite in Thermal. Long-term calculations need the separately launched local numerical engine.')
    def import_result(self):
        path, _ = QFileDialog.getOpenFileName(self.dialog, NAME, '', 'Thermal result (*.json)')
        if not path:
            return
        try:
            layer = result_layer(read(path))
            if QMessageBox.question(self.dialog, NAME, 'Map this site-level screening result? Imported values are not authenticated or a design approval.') != QMessageBox.StandardButton.Yes:
                return
            QgsProject.instance().addMapLayer(layer)
        except (ValueError, OSError, TypeError, KeyError, AttributeError, RuntimeError, OverflowError) as exc:
            self.warn(exc)
