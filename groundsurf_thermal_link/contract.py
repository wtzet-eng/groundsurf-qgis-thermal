# SPDX-License-Identifier: GPL-3.0-or-later
"""Passive local site and result exchange, no scientific solver."""
import json
import math
import uuid
from pathlib import Path

SCHEMA = 'groundsurf.thermal.site.v1'
LIMIT = 2_000_000

def number(v, lo, hi):
    if type(v) not in (int, float) or not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError('Invalid number')
    return v

def site(value):
    if not isinstance(value, dict) or set(value) != {'schema', 'id', 'name', 'jurisdiction', 'crs', 'geometry'} or value['schema'] != SCHEMA or value['crs'] != 'EPSG:4326':
        raise ValueError('Unsupported site contract')
    if not isinstance(value['id'], str) or str(uuid.UUID(value['id'])) != value['id']:
        raise ValueError('Invalid investigation identity')
    name = value['name']
    if not isinstance(name, str) or not name.strip() or len(name) > 200 or any(ord(c) < 32 for c in name):
        raise ValueError('Invalid site name')
    if value['jurisdiction'] not in ('INT', 'DE', 'PL'):
        raise ValueError('Unsupported jurisdiction')
    geom = value['geometry']
    if not isinstance(geom, dict) or set(geom) != {'type', 'coordinates'}:
        raise ValueError('Invalid geometry')
    def point(p):
        if not isinstance(p, list) or len(p) != 2:
            raise ValueError('Only 2D coordinates supported')
        number(p[0], -180, 180)
        number(p[1], -90, 90)
    coords = geom['coordinates']
    if geom['type'] == 'Point':
        point(coords)
    elif geom['type'] == 'Polygon':
        if not isinstance(coords, list) or not 1 <= len(coords) <= 32:
            raise ValueError('Invalid polygon')
        count = 0
        for ring in coords:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError('Unclosed polygon')
            count += len(ring)
            if count > 10000:
                raise ValueError('Too many vertices')
            for p in ring:
                point(p)
    else:
        raise ValueError('Select a single point or polygon')
    return value

def read(path):
    with Path(path).open('rb') as stream:
        raw = stream.read(LIMIT+1)
    if len(raw) > LIMIT:
        raise ValueError('File exceeds size limit')
    def pairs(items):
        d = {}
        for k, v in items:
            if k in d:
                raise ValueError('Duplicate JSON key')
            d[k] = v
        return d
    def bad(v):
        raise ValueError('Nonfinite JSON')
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=bad)

def result(value):
    if not isinstance(value, dict) or value.get('schema') != 'groundsurf.thermal.fls-result.v1' or value.get('status') not in ('monthly-screening-only', 'peak-screening-only'):
        raise ValueError('Select a Thermal long-term result JSON')
    request = value['request']
    if request.get('schema') != 'groundsurf.thermal.fls-request.v1' or value.get('engine', {}).get('name') != 'pygfunction':
        raise ValueError('Unsupported result contract')
    spatial = site(request['spatialContext'])
    if request['site'] != spatial['name'] or request['jurisdiction'] != spatial['jurisdiction'] or request['approved'] is not True:
        raise ValueError('Site/result mismatch')
    years = number(request['years'], 1, 50)
    if type(years) is not int:
        raise ValueError('Invalid years')
    months = value['months']
    if not isinstance(months, list) or len(months) != 12*years:
        raise ValueError('Incomplete monthly history')
    temps = [number(m['fluidMeanC'], -1000000, 1000000) for m in months]
    summary = value['summary']
    for k, expected in [('minMonthlyEndFluidC', min(temps)), ('maxMonthlyEndFluidC', max(temps)), ('finalMonthlyEndFluidC', temps[-1])]:
        if abs(number(summary[k], -1000000, 1000000)-expected) > 1e-7*max(1, abs(expected)):
            raise ValueError('Result summary mismatch')
    return spatial, {'years': years, 'min_c': min(temps), 'max_c': max(temps), 'final_c': temps[-1], 'status': value['status']}
