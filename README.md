# GroundSurf Geothermal

An independent open-source QGIS plugin for local scientific data exchange with GroundSurf Thermal. The Thermal application and numerical engine are distributed separately. This plugin does not contain thermal calculations, geological discovery, or private application source.

## Installation

Download the plugin ZIP from the repository release, then in QGIS choose Plugins > Manage and Install Plugins > Install from ZIP. The initial experimental package is tested on QGIS 3.34.4 on Ubuntu. Qt6, Windows and other versions are not yet verified.

## Workflow

1. **Export selected site**: select one valid point or single polygon in a vector layer with a known CRS, name the site and explicitly choose DE, PL or INT. The local .gstsite JSON preserves its WGS84 geometry and a generated UUID.
2. **Export geological data**: select existing borehole interval points in QGIS or review an existing GroundSurf interval CSV. Map the observation fields, review the source, vertical datum, projected metre CRS, depths and gaps, then save the local CSV. Geological data can come from Studio Connector or any other source; Connector is not required.
3. **Open Thermal**: select the trusted local Thermal index.html, or start the separately installed compatible Thermal 0.6.1 QGIS-site-link local engine and enter its printed http://127.0.0.1:PORT/ address. Import the .gstsite and interval CSV in Thermal. Review site representativeness, ground properties and design inputs there.
4. **Import Thermal result**: export a completed long-term simulation JSON from Thermal and import it into QGIS. The site-level screening summary is mapped as a temporary point or polygon layer. Save it as GeoPackage if persistence is needed.

No automatic data uploads, discovery requests, external packages or command execution. Opening the explicitly selected local file or loopback URL is delegated to the browser. The site and geological CSV are separate files: they are not automatically spatially matched. No thermal properties are inferred by the plugin.

## Exchange contracts

The site schema is groundsurf.thermal.site.v1 with exactly schema, id (canonical UUID), name, jurisdiction (INT/DE/PL), crs (EPSG:4326), geometry (2D GeoJSON Point or single Polygon, longitude/latitude). Up to 10,000 vertices and 32 rings. Unknown CRS, invalid QGIS geometry and unsupported types are rejected.

The borehole interval CSV contains the following fields:

    borehole_id,x_m,y_m,collar_z_m,from_depth_m,to_depth_m,unit,source,crs,vertical_datum

Each feature represents one observed interval. Coordinates use a known projected EPSG CRS in metres. Users must confirm depth/elevation units and the declared vertical datum. Up to 100 logs and 2,500 intervals. Overlapping intervals, missing sources, mixed coordinate frames and inconsistent collars are rejected. Gaps remain missing; observations are sorted deterministically by ID and starting depth. Do not execute spreadsheet formulas contained in untrusted imported text.

The existing Thermal long-term result schema groundsurf.thermal.fls-result.v1 must echo the spatialContext in the request, with matching site name and jurisdiction. The plugin checks finite monthly values and summary consistency, not numerical correctness or source authenticity. Returned values are field-average month-end fluid temperatures; the mapped polygon is not a spatial temperature distribution or a regulatory or engineering approval.

## Verification

Run the tests on an existing QGIS installation:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=. /usr/bin/python3 -m unittest discover -s tests -v

Set GS_LINK_RESULT to an actual compatible Thermal result file to exercise the full return-layer test. The supplied fixtures are synthetic, not actual geological observations. The compatible Thermal 0.6.1 development version was separately tested with QGIS-generated site and interval files, browser import, real local pygfunction execution and QGIS return-layer construction.

Arbitrary borefield coordinates, TRT spatial transfer and ensemble result mapping are future work. This experimental plugin is not a professional engineering design tool. No official QGIS repository submission has been performed.

## Licence

GPL-3.0-or-later; see LICENSE. GroundSurf Thermal and any third-party scientific engines retain their own licences. GroundSurf Studio Connector is a separate project.
