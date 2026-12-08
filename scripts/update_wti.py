"""Download the three official EIA WTI series; publish only after validation."""
import io
import json
import math
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

TARGET = Path('files/wti-data.json')
FREQUENCIES = {'daily': 'd', 'monthly': 'm', 'annual': 'a'}

def download(suffix):
    url = f'https://www.eia.gov/dnav/pet/hist_xls/RWTC{suffix}.xls'
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                content = response.read()
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    frame = pd.read_excel(io.BytesIO(content), sheet_name='Data 1', skiprows=2)
    if 'WTI' not in str(frame.columns[1]):
        raise ValueError('Unexpected EIA workbook: not the WTI series')
    rows = []
    for date, value in frame.iloc[:, :2].itertuples(index=False, name=None):
        if pd.isna(date) or pd.isna(value):
            continue
        day = pd.Timestamp(date).strftime('%Y-%m-%d')
        value = float(value)
        if not math.isfinite(value):
            raise ValueError('Invalid price')
        rows.append([day, value])
    if not rows or any(a[0] >= b[0] for a, b in zip(rows, rows[1:])):
        raise ValueError('Missing or unordered data')
    return rows

def main():
    old = json.loads(TARGET.read_text()) if TARGET.exists() else None
    series = {name: download(suffix) for name, suffix in FREQUENCIES.items()}
    minimum = {'daily': 9000, 'monthly': 450, 'annual': 35}
    for name, rows in series.items():
        if len(rows) < minimum[name] or not rows[0][0].startswith('1986'):
            raise ValueError(f'Incomplete historical series: {name}')
        if old and (len(rows) < len(old['series'][name]) or rows[-1][0] < old['series'][name][-1][0]):
            raise ValueError(f'Data moved backwards: {name}')
    result = {'retrieved_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
              'source': 'U.S. Energy Information Administration', 'series': series}
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    temporary = TARGET.with_suffix('.tmp')
    temporary.write_text(json.dumps(result, separators=(',', ':'), allow_nan=False) + '\n')
    temporary.replace(TARGET)
    for name, rows in series.items():
        print(f'{name}: {len(rows)} observations; latest: {rows[-1][0]}')

if __name__ == '__main__':
    main()
