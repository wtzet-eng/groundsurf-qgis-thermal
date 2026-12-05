# SPDX-License-Identifier: GPL-3.0-or-later
"""Review and transfer geological observations, never infer thermal properties."""
import csv
import io
import math
import re
from collections import defaultdict
from pathlib import Path
from qgis.core import QgsVectorLayer, QgsWkbTypes, Qgis

HEADER = ('borehole_id', 'x_m', 'y_m', 'collar_z_m', 'from_depth_m',
          'to_depth_m', 'unit', 'source', 'crs', 'vertical_datum')
FIELDS = ('borehole_id', 'collar_z_m', 'from_depth_m', 'to_depth_m', 'unit', 'source', 'vertical_datum')
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 2500
# Portal references follow the existing Connector discovery catalogue; no site queries.
PORTALS = {
    'DE': [('BGR Borehole Map', 'https://boreholemap.bgr.de/', 'Borehole records'),
           ('BGR Geoportal', 'https://geoportal.bgr.de/', 'Geology and hydrogeology')],
    'PL': [('PGI-PIB boreholes', 'https://otworywiertnicze.pgi.gov.pl/', 'Borehole records'),
           ('PGI-PIB Geoportal', 'https://geologia.pgi.gov.pl/', 'Geology and hydrogeology')],
    'INT': [('EGDI', 'https://www.europe-geology.eu/', 'European geological data catalogue')]
}

def label(v, limit):
    if not isinstance(v, str) or not v.strip() or len(v.strip()) > limit or any(ord(c) < 32 for c in v):
        raise ValueError('Missing or invalid evidence text')
    return v.strip()

def numeric(v):
    if type(v) not in (int, float, str) or (isinstance(v, str) and not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?', v.strip(), re.I)):
        raise ValueError('Missing or invalid numeric observation')
    x = float(v)
    if not math.isfinite(x) or abs(x) > 1e8:
        raise ValueError('Invalid numeric observation')
    return x

def validate_rows(rows):
    if not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError('Select 1–2500 geological intervals')
    logs = defaultdict(list)
    clean = []
    frame = None
    for row in rows:
        if set(row) != set(HEADER):
            raise ValueError('Missing interval fields')
        r = {k: label(row[k], n) for k,n in [('borehole_id',100),('unit',100),('source',500),('crs',120),('vertical_datum',120)]}
        for k in ('x_m','y_m','collar_z_m','from_depth_m','to_depth_m'):
            r[k] = numeric(row[k])
        if not 0 <= r['from_depth_m'] < r['to_depth_m'] <= 15000:
            raise ValueError('Invalid depth interval')
        if frame is None:
            frame = (r['crs'],r['vertical_datum'])
        if frame != (r['crs'],r['vertical_datum']):
            raise ValueError('Mixed coordinate frames or vertical datums')
        logs[r['borehole_id']].append(r)
        clean.append(r)
    if len(logs) > 100:
        raise ValueError('At most 100 boreholes')
    for intervals in logs.values():
        intervals.sort(key=lambda r:r['from_depth_m'])
        first = intervals[0]
        for i,r in enumerate(intervals):
            if any(r[k] != first[k] for k in ('x_m','y_m','collar_z_m')):
                raise ValueError('Inconsistent collar coordinates')
            if i and r['from_depth_m'] < intervals[i-1]['to_depth_m']:
                raise ValueError('Overlapping observations')
    return sorted(clean, key=lambda r: (r['borehole_id'], r['from_depth_m']))

def metre_crs(crs):
    # Accept declared projected metre CRS only, not degrees or ungeoreferenced local XY.
    from qgis.core import QgsCoordinateReferenceSystem
    obj = QgsCoordinateReferenceSystem(crs)
    if not obj.isValid() or obj.isGeographic() or obj.mapUnits() != Qgis.DistanceUnit.Meters or not obj.authid().startswith('EPSG:'):
        raise ValueError('Use a known projected EPSG CRS in metres')
    return obj.authid()

def from_layer(layer, mapping=None):
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid() or not 1 <= layer.selectedFeatureCount() <= MAX_ROWS:
        raise ValueError('Select interval features in a point vector layer')
    crs = metre_crs(layer.crs().authid())
    mapping = mapping or {k:k for k in FIELDS}
    if set(mapping) != set(FIELDS) or any(v not in layer.fields().names() for v in mapping.values()):
        raise ValueError('Map all required observation fields')
    rows = []
    for f in layer.getSelectedFeatures():
        g = f.geometry()
        if g.isEmpty() or g.isMultipart() or QgsWkbTypes.geometryType(g.wkbType()) != QgsWkbTypes.PointGeometry:
            raise ValueError('Each interval needs a single collar point')
        p = g.asPoint()
        r = {k:f[v] for k,v in mapping.items()}
        r.update(x_m=p.x(), y_m=p.y(), crs=crs)
        rows.append(r)
    return validate_rows(rows)

def encode(rows):
    rows = validate_rows(rows)
    metre_crs(rows[0]['crs'])
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, fieldnames=HEADER, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    text = out.getvalue()
    if len(text.encode('utf-8')) > MAX_BYTES:
        raise ValueError('CSV too large')
    return text

def read_csv(path):
    with Path(path).open('rb') as f:
        data = f.read(MAX_BYTES+1)
    if len(data) > MAX_BYTES:
        raise ValueError('CSV too large')
    reader = csv.DictReader(io.StringIO(data.decode('utf-8-sig')), strict=True)
    keys = reader.fieldnames or []
    if len(keys) != len(HEADER) or set(keys) != set(HEADER):
        raise ValueError('Use the GroundSurf borehole interval CSV format')
    rows = []
    try:
        for row in reader:
            rows.append(row)
            if len(rows) > MAX_ROWS:
                raise ValueError('Too many intervals')
    except csv.Error as exc:
        raise ValueError('Malformed interval CSV') from exc
    clean = validate_rows(rows)
    metre_crs(clean[0]['crs'])
    return sorted(clean, key=lambda r: (r['borehole_id'], r['from_depth_m']))

def summary(rows):
    rows = validate_rows(rows)
    logs = defaultdict(list)
    for r in rows:
        logs[r['borehole_id']].append(r)
    gaps = 0
    for intervals in logs.values():
        end = 0
        for r in sorted(intervals,key=lambda v:v['from_depth_m']):
            if r['from_depth_m'] > end:
                gaps += 1
            end = r['to_depth_m']
    return {'boreholes':len(logs),'intervals':len(rows),'gaps':gaps,
            'crs':rows[0]['crs'],'datum':rows[0]['vertical_datum'],
            'max_depth':max(r['to_depth_m'] for r in rows)}
