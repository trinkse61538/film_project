import os, json, time, random
from schema import SCHEMA
from dotenv import load_dotenv
load_dotenv()

def rate_limited_client(base, api_error, clock=time.monotonic, sleep=time.sleep, jitter=random.uniform):
    """One sequential client, <=40 request starts/minute; retry explicit 429 only."""
    class RateLimitedHTTPClient(base):
        _last_start = None

        def request(self, *args, **kwargs):
            for attempt in range(6):
                if self._last_start is not None:
                    delay = 1.5 - (clock() - self._last_start)
                    if delay > 0:
                        sleep(delay)
                self._last_start = clock()
                try:
                    return super().request(*args, **kwargs)
                except api_error as exc:
                    response = getattr(exc, 'response', None)
                    if getattr(response, 'status_code', None) != 429 or attempt == 5:
                        raise
                    delay = min(64, 2 ** (attempt + 2)) + jitter(0, 1)
                    retry_after = getattr(response, 'headers', {}).get('Retry-After', '')
                    if str(retry_after).isdigit():
                        delay = max(delay, min(120, int(retry_after)))
                    print(f'Sheets quota 429; retry {attempt + 1}/5 in {delay:.1f}s', flush=True)
                    sleep(delay)
    return RateLimitedHTTPClient


def worksheet(book, name):
    # Cache worksheet handles, never row contents: external edits remain visible.
    cache = getattr(book, '_filmos_worksheets', None)
    if cache is None:
        cache = {s.title: s for s in book.worksheets()}
        book._filmos_worksheets = cache
    if name not in cache:
        cache[name] = book.worksheet(name)
    return cache[name]


def spreadsheet():
    import gspread
    from gspread.http_client import HTTPClient
    from gspread.exceptions import APIError
    http_client = rate_limited_client(HTTPClient, APIError)
    if os.getenv('GOOGLE_SERVICE_ACCOUNT_JSON'):
        client = gspread.service_account_from_dict(json.loads(os.environ['GOOGLE_SERVICE_ACCOUNT_JSON']), http_client=http_client)
    else:
        client = gspread.service_account(filename=os.getenv('GOOGLE_SERVICE_ACCOUNT_FILE','service-account.json'), http_client=http_client)
    return client.open_by_key(os.getenv('SHEET_ID','1mDGdBOOjcBm6SF3Q_2aE9GjfV3MoYj0EJCMx4fF_NPU'))

def init_sheet(book):
    existing = {s.title: s for s in book.worksheets()}
    book._filmos_worksheets = existing
    for name, cols in SCHEMA.items():
        ws = existing.get(name) or book.add_worksheet(title=name, rows=1000, cols=len(cols))
        existing[name] = ws
        header = ws.row_values(1)
        if header and header != cols:
            raise ValueError(f'Header mismatch: {name}; no overwrite')
        if not header:
            ws.update(range_name='A1', values=[cols], value_input_option='RAW')
            ws.freeze(rows=1)
            ws.format('A1:'+chr(64+len(cols))+'1', {'backgroundColor': {'red':.12,'green':.22,'blue':.35},'textFormat':{'bold':True,'foregroundColor':{'red':1,'green':1,'blue':1}}})

def read_rows(book, name):
    vals = worksheet(book, name).get_all_values(value_render_option='UNFORMATTED_VALUE')
    if not vals or vals[0] != SCHEMA[name]:
        raise ValueError(f'Invalid header: {name}')
    return [dict(zip(vals[0], [str(v) if v is not None else '' for v in row] + ['']*(len(vals[0])-len(row)))) for row in vals[1:] if row and row[0]]

def upsert(book, name, records):
    if not records: return 0
    ws = worksheet(book, name)
    cols = SCHEMA[name]; old = ws.get_all_values(value_render_option='UNFORMATTED_VALUE')
    if not old or old[0] != cols: raise ValueError(f'Invalid header: {name}')
    idx = {str(r[0]): (i, dict(zip(cols,r))) for i,r in enumerate(old[1:],2) if r and r[0]}
    changes, new = [], []
    unique = {str(r[cols[0]]):r for r in records}
    for key, record in unique.items():
        previous = idx.get(key)
        if previous:
            i, merged = previous
            # Only non-empty fields from the same source may update an existing row.
            merged.update({k:v for k,v in record.items() if v is not None and v!=''})
            changes.append({'range': f'A{i}:{chr(64+len(cols))}{i}', 'values': [[merged.get(c,'') for c in cols]]})
        else: new.append([record.get(c,'') for c in cols])
    for i in range(0,len(changes),100): ws.batch_update(changes[i:i+100], value_input_option='RAW')
    for i in range(0,len(new),100): ws.append_rows(new[i:i+100], value_input_option='RAW', insert_data_option='INSERT_ROWS')
    return len(unique)
