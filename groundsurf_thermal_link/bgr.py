# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded read-only BGR header discovery; no profile reconstruction."""
import datetime
import json
import math
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler, Request

ENDPOINT = 'https://services.bgr.de/arcgis/rest/services/geologie/gbl/MapServer/2'
CREDIT = 'Datenquelle: GBL, (c) Staatliche Geologische Dienste, 2016'
TERMS = 'https://www.bgr.bund.de/AGB_en'
LIMIT = 500

def bounds_for(spatial, padding):
    g=spatial['geometry']
    pts=[g['coordinates']] if g['type']=='Point' else [p for ring in g['coordinates'] for p in ring]
    x,y=zip(*pts)
    return validate_bounds((min(x)-padding,min(y)-padding,max(x)+padding,max(y)+padding))

def validate_bounds(b):
    if len(b)!=4 or not all(type(v) in (float,int) and math.isfinite(v) for v in b):
        raise ValueError('Invalid search rectangle')
    x1,y1,x2,y2=b
    if not (5.4<=x1<x2<=15.7 and 46.9<=y1<y2<=55.1 and x2-x1<=.25 and y2-y1<=.25):
        raise ValueError('BGR pilot requires a small rectangle inside the German regional bounding box (max 0.25 degrees per axis).')
    return tuple(b)

def query_url(b):
    b=validate_bounds(b)
    return ENDPOINT+'/query?'+urlencode(dict(where='1=1',geometry=','.join(map(str,b)),geometryType='esriGeometryEnvelope',inSR='4326',spatialRel='esriSpatialRelIntersects',outFields='OBJECTID,gml_ID,totalLength,SGD,MERGE_SRC',returnGeometry='true',outSR='4326',resultRecordCount=str(LIMIT),orderByFields='OBJECTID',f='geojson'))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

def parse(data,b):
    b=validate_bounds(b)
    if not isinstance(data,dict) or data.get('type')!='FeatureCollection' or data.get('error') or not isinstance(data.get('features'),list):
        raise ValueError('BGR response invalid; coverage unknown.')
    rows=data['features']
    seen=set(); records=[]; invalid=0
    for row in rows[:LIMIT]:
        if not isinstance(row,dict):
            invalid+=1;continue
        g=row.get('geometry') or {};p=row.get('properties') or {}
        if not isinstance(g,dict) or not isinstance(p,dict):
            invalid+=1;continue
        xy=g.get('coordinates'); ident=p.get('gml_ID')
        if (g.get('type')!='Point' or not isinstance(xy,list) or len(xy)!=2 or not all(type(v) in (int,float) and math.isfinite(v) for v in xy)
            or not b[0]-1e-8<=xy[0]<=b[2]+1e-8 or not b[1]-1e-8<=xy[1]<=b[3]+1e-8
            or not isinstance(ident,str) or not ident.strip() or len(ident)>120 or any(ord(v)<32 for v in ident)):
            invalid+=1;continue
        key=(ident,tuple(xy))
        if key in seen:continue
        seen.add(key)
        d=p.get('totalLength')
        if type(d) not in (int,float) or not math.isfinite(d) or d<0 or d>15000:d=None
        records.append(dict(id=ident,xy=xy,length_m=d,survey=str(p.get('SGD') or '')[:120],original_source=str(p.get('MERGE_SRC') or '')[:500]))
    props=data.get('properties') or {}
    limited=bool(data.get('exceededTransferLimit') or (isinstance(props,dict) and props.get('exceededTransferLimit')) or len(rows)>=LIMIT)
    return dict(records=records,invalid=invalid,limited=limited,bounds=list(b),retrieved_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),source=ENDPOINT,attribution=CREDIT,terms=TERMS)

def query(b):
    url=query_url(b)
    with build_opener(NoRedirect()).open(Request(url,headers={'Accept':'application/geo+json, application/json'}),timeout=15) as response:
        raw=response.read(2_000_001)
    if len(raw)>2_000_000:raise ValueError('BGR response too large; choose a smaller area.')
    return parse(json.loads(raw),b)
