"""DSC 620 proposal: executable 50-record source proof (Python 3.10+).
Run: pip install requests pandas && python proof_extract.py
Creates two 50-row CSVs and a printable evidence text file.
"""
from pathlib import Path
from io import BytesIO
import json
import zipfile
import requests
import pandas as pd

OUT = Path('proposal_evidence')
OUT.mkdir(exist_ok=True)
SESSION = requests.Session()
SESSION.headers.update({'User-Agent': 'DSC620-student-project/1.0 (academic data extraction)'})

# Source 1: USGS Earthquake Catalog API: geographic rectangle, M >= 4.
api = 'https://earthquake.usgs.gov/fdsnws/event/1/query'
params = {
    'format': 'geojson', 'starttime': '2020-01-01', 'endtime': '2026-11-12',
    'minlatitude': 32, 'maxlatitude': 43,
    'minlongitude': 25, 'maxlongitude': 42,
    'minmagnitude': 4, 'limit': 200, 'orderby': 'time'
}
resp = SESSION.get(api, params=params, timeout=90)
resp.raise_for_status()
raw_usgs = resp.content
(OUT / 'usgs_raw_unchanged.geojson').write_bytes(raw_usgs)
features = resp.json()['features']
if len(features) < 50:
    raise RuntimeError(f'USGS returned {len(features)} events: adjust window before proposal submission.')
quakes = pd.DataFrame([{
    'event_id': f['id'], 'time_ms': f['properties']['time'],
    'magnitude': f['properties']['mag'], 'place': f['properties']['place'],
    'longitude': f['geometry']['coordinates'][0],
    'latitude': f['geometry']['coordinates'][1],
} for f in features[:50]])
quakes.to_csv(OUT / 'usgs_first_50.csv', index=False)

# Source 2: GeoNames Lebanon country file (tab-separated, zipped, no API key).
url = 'https://download.geonames.org/export/dump/LB.zip'
resp = SESSION.get(url, timeout=90)
resp.raise_for_status()
raw_geonames = resp.content
(OUT / 'geonames_LB_raw_unchanged.zip').write_bytes(raw_geonames)
with zipfile.ZipFile(BytesIO(raw_geonames)) as archive:
    with archive.open('LB.txt') as handle:
        places = pd.read_csv(handle, sep='\t', header=None, dtype=str,
                             usecols=[0, 1, 4, 5, 6, 7],
                             names=['geoname_id', 'place_name', 'latitude',
                                    'longitude', 'feature_class', 'feature_code'])
places = places[places['feature_class'] == 'P'].copy()
if len(places) < 50:
    raise RuntimeError(f'GeoNames returned only {len(places)} populated-place records.')
places.head(50).to_csv(OUT / 'geonames_first_50.csv', index=False)

with (OUT / 'PROOF_PRINT_THIS.txt').open('w', encoding='utf-8') as f:
    print('SOURCE 1 - USGS |', resp.url if False else SESSION.prepare_request(requests.Request('GET',api,params=params)).url, file=f)
    print('Total API event features returned:', len(features), file=f)
    print(quakes.to_string(index=False), file=f)
    print('\nSOURCE 2 - GeoNames |', url, file=f)
    print('Total populated places in Lebanon file:', len(places), file=f)
    print(places.head(50).to_string(index=False), file=f)
print('SUCCESS: at least 50 actual records from BOTH sources.')
print('Evidence: proposal_evidence/usgs_first_50.csv, geonames_first_50.csv, PROOF_PRINT_THIS.txt')
print('Attach screenshots of both tables or the printed file to the proposal.')
