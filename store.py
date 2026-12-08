import os, json
from schema import SCHEMA
from dotenv import load_dotenv
load_dotenv()

def spreadsheet():
    import gspread
    if os.getenv('GOOGLE_SERVICE_ACCOUNT_JSON'):
        client = gspread.service_account_from_dict(json.loads(os.environ['GOOGLE_SERVICE_ACCOUNT_JSON']))
    else:
        client = gspread.service_account(filename=os.getenv('GOOGLE_SERVICE_ACCOUNT_FILE','service-account.json'))
    return client.open_by_key(os.getenv('SHEET_ID','1mDGdBOOjcBm6SF3Q_2aE9GjfV3MoYj0EJCMx4fF_NPU'))

def init_sheet(book):
    existing = {s.title: s for s in book.worksheets()}
    for name, cols in SCHEMA.items():
        ws = existing.get(name) or book.add_worksheet(title=name, rows=1000, cols=len(cols))
        header = ws.row_values(1)
        if header and header != cols:
            raise ValueError(f'Header mismatch: {name}; no overwrite')
        if not header:
            ws.update(range_name='A1', values=[cols], value_input_option='RAW')
            ws.freeze(rows=1)
            ws.format('A1:'+chr(64+len(cols))+'1', {'backgroundColor': {'red':.12,'green':.22,'blue':.35},'textFormat':{'bold':True,'foregroundColor':{'red':1,'green':1,'blue':1}}})

def read_rows(book, name):
    vals = book.worksheet(name).get_all_values(value_render_option='UNFORMATTED_VALUE')
    if not vals or vals[0] != SCHEMA[name]:
        raise ValueError(f'Invalid header: {name}')
    return [dict(zip(vals[0], [str(v) if v is not None else '' for v in row] + ['']*(len(vals[0])-len(row)))) for row in vals[1:] if row and row[0]]

def upsert(book, name, records):
    if not records: return 0
    ws = book.worksheet(name)
    cols = SCHEMA[name]; old = ws.get_all_values(value_render_option='UNFORMATTED_VALUE')
    if not old or old[0] != cols: raise ValueError(f'Invalid header: {name}')
    idx = {r[0]: (i, dict(zip(cols,r))) for i,r in enumerate(old[1:],2) if r and r[0]}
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
