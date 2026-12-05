# SPDX-License-Identifier: GPL-3.0-or-later
import json
import uuid
from pathlib import Path
from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature,
                       QgsField, QgsGeometry, QgsPointXY, QgsProject, QgsSettings, QgsVectorLayer, QgsApplication, QgsTask)
from qgis.PyQt.QtCore import QUrl, QVariant
from qgis.PyQt.QtGui import QDesktopServices, QIcon
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtWidgets import (QDialog, QFileDialog, QInputDialog, QLabel, QComboBox, QFormLayout, QDialogButtonBox, QPlainTextEdit,
                                 QMessageBox, QPushButton, QVBoxLayout)
from .contract import SCHEMA, site, read, result
from . import evidence, bgr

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

def bgr_header_layer(value):
    rows = value['records']
    if not rows:
        raise ValueError('No usable headers')
    layer = QgsVectorLayer('Point?crs=EPSG:4326', 'BGR borehole locations (headers only)', 'memory')
    provider = layer.dataProvider()
    provider.addAttributes([QgsField('borehole_id', QVariant.String), QgsField('length_m', QVariant.Double), QgsField('survey', QVariant.String), QgsField('orig_src', QVariant.String), QgsField('source', QVariant.String), QgsField('credit', QVariant.String), QgsField('terms', QVariant.String), QgsField('retrieved', QVariant.String)])
    layer.updateFields(); features = []
    for row in rows:
        f = QgsFeature(layer.fields()); f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(*row['xy'])))
        f.setAttributes([row['id'], row['length_m'], row['survey'], row['original_source'], value['source'], value['attribution'], value['terms'], value['retrieved_utc']]); features.append(f)
    if not provider.addFeatures(features)[0]:
        raise ValueError('Could not construct BGR header layer.')
    layer.updateExtents()
    layer.setCustomProperty('groundsurf/discovery', json.dumps({k:v for k,v in value.items() if k!='records'}))
    return layer

class GeothermalPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None
        self.task = None
        self.active = True
    def initGui(self):
        self.action = QAction(QIcon(str(Path(__file__).with_name('icon.svg'))), NAME, self.iface.mainWindow())
        self.action.triggered.connect(self.show)
        self.iface.addPluginToMenu(NAME, self.action)
        self.iface.addToolBarIcon(self.action)
    def unload(self):
        self.active = False
        if self.task:
            self.task.cancel()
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
        for label, fn in [('1. Export selected site', self.export_site), ('2. Ground evidence', self.ground_evidence), ('3. Open Thermal', self.open_thermal), ('4. Import Thermal result', self.import_result)]:
            b = QPushButton(label)
            b.clicked.connect(fn)
            layout.addWidget(b)
        self.dialog.resize(460, 270)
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
    def ground_evidence(self):
        choice, ok = QInputDialog.getItem(self.dialog, NAME, 'Ground evidence',
            ['Find official data portals', 'Find German BGR borehole locations', 'Export selected borehole intervals', 'Review existing interval CSV (including Studio Connector)'], 0, False)
        if not ok:
            return
        try:
            if choice == 'Find official data portals':
                jurisdiction, ok = QInputDialog.getItem(self.dialog, NAME, 'Select region (portal catalogue only)', ['DE', 'PL', 'INT'], 0, False)
                if not ok:
                    return
                portals = evidence.PORTALS[jurisdiction]
                names = [name+' — '+role for name, url, role in portals]
                selected, ok = QInputDialog.getItem(self.dialog, NAME, 'Open official portal in browser. No coordinates sent by plugin.', names, 0, False)
                if ok:
                    QDesktopServices.openUrl(QUrl(portals[names.index(selected)][1]))
                return
            if choice == 'Find German BGR borehole locations':
                self.find_bgr()
                return
            if choice == 'Export selected borehole intervals':
                layer = self.iface.activeLayer()
                if not isinstance(layer, QgsVectorLayer):
                    raise ValueError('Select borehole interval points in QGIS.')
                dialog = QDialog(self.dialog); dialog.setWindowTitle('Map geological observation fields')
                layout = QVBoxLayout(dialog); form = QFormLayout(); layout.addLayout(form)
                note = QLabel('Depths and collar elevations must be in metres. Collar XY comes from the point geometry. Confirm the declared vertical datum and source; no values are inferred.')
                note.setWordWrap(True); layout.addWidget(note)
                fields = layer.fields().names(); controls = {}
                for key in evidence.FIELDS:
                    box = QComboBox(); box.addItem(''); box.addItems(fields)
                    if key in fields: box.setCurrentText(key)
                    form.addRow(key, box); controls[key] = box
                buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
                buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
                if dialog.exec() != QDialog.DialogCode.Accepted:
                    return
                rows = evidence.from_layer(layer, {k:v.currentText() for k,v in controls.items()})
            else:
                path, _ = QFileDialog.getOpenFileName(self.dialog, NAME, '', 'Borehole intervals (*.csv)')
                if not path:
                    return
                rows = evidence.read_csv(path)
            stats = evidence.summary(rows)
            text = evidence.encode(rows)
            review = QDialog(self.dialog); review.setWindowTitle('Review geological evidence'); review.resize(700, 450)
            layout = QVBoxLayout(review)
            note = QLabel(f"{stats['boreholes']} boreholes · {stats['intervals']} intervals · {stats['gaps']} gaps including missing collar intervals · maximum depth {stats['max_depth']:g} m" + chr(10) + f"{stats['crs']} / {stats['datum']}" + chr(10) + "No site representativeness or thermal properties inferred. Gaps remain missing. Review before export.")
            note.setWordWrap(True); layout.addWidget(note)
            preview = QPlainTextEdit(); preview.setReadOnly(True); preview.setPlainText(text); layout.addWidget(preview)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Export reviewed observations')
            buttons.accepted.connect(review.accept); buttons.rejected.connect(review.reject); layout.addWidget(buttons)
            if review.exec() != QDialog.DialogCode.Accepted:
                return
            path, _ = QFileDialog.getSaveFileName(self.dialog, NAME, 'borehole-intervals.csv', 'CSV (*.csv)')
            if not path:
                return
            target = Path(path)
            if target.suffix.lower() != '.csv':
                target = target.with_suffix('.csv')
            with target.open('x', encoding='utf-8', newline='') as stream:
                stream.write(text)
            QMessageBox.information(self.dialog, NAME, 'Import this CSV into Thermal’s geological profile section. Select and review a representative log and assign thermal properties there. The site link is a separate file.')
        except (ValueError, OSError, TypeError, KeyError, RuntimeError, OverflowError) as exc:
            self.warn(exc)
    def find_bgr(self):
        if self.task:
            self.warn('A borehole search is already running.')
            return
        spatial = selected_site(self.iface.activeLayer(), 'Search area', 'DE', QgsProject.instance())
        pad, ok = QInputDialog.getDouble(self.dialog, NAME, 'Search padding (degrees, not metres)', .01, .001, .1, 3)
        if not ok:
            return
        bounds = bgr.bounds_for(spatial, pad)
        message = 'Send only this WGS84 search rectangle to the official BGR service? ' + str(bounds) + chr(10) + bgr.CREDIT + chr(10) + bgr.TERMS
        if QMessageBox.question(self.dialog, NAME, message) != QMessageBox.StandardButton.Yes:
            return
        def work(task):
            if task.isCanceled():
                return None
            value = bgr.query(bounds)
            return None if task.isCanceled() else value
        def done(exc, value=None):
            self.task = None
            if not self.active:
                return
            if exc:
                self.warn('BGR query failed. Coverage unknown. ' + str(exc))
                return
            if value is None:
                return
            rows = value['records']
            warning = (' Record limit reached; results incomplete.' if value['limited'] else '') + f" Rejected records: {value['invalid']}."
            if not rows:
                QMessageBox.information(self.dialog, NAME, 'No usable records returned; geology and coverage remain unknown.' + warning)
                return
            if QMessageBox.question(self.dialog, NAME, f"Add {len(rows)} BGR borehole headers to the current QGIS project? No lithological intervals or groundwater levels are inferred." + warning) != QMessageBox.StandardButton.Yes:
                return
            try:
                layer = bgr_header_layer(value)
            except (ValueError, RuntimeError, TypeError) as err:
                self.warn(err)
                return
            QgsProject.instance().addMapLayer(layer)
        self.task = QgsTask.fromFunction('GroundSurf: BGR borehole search', work, on_finished=done)
        QgsApplication.taskManager().addTask(self.task)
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
