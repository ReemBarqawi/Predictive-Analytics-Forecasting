"""Builds the Forecast-page technical documentation as one HTML file; Edge prints it to PDF.
Sources of truth: the saved report layout (Desktop\\DSS prediction.pbix) and the live model in Power BI Desktop
(INFO.* DMV dump in meta/). Nothing is typed in by hand except explanations (explain.py) and visual purposes below."""
import json, sys, re, html, collections, datetime, base64
S = sys.argv[1]
sys.path.insert(0, S)
from explain import E

esc = lambda s: html.escape(str(s if s is not None else ''))
ld = lambda n: json.load(open(f'{S}/meta/{n}.json', encoding='utf-8-sig'))
L = json.loads(open(S + '/pbix/Report/Layout', encoding='utf-16-le').read())
D = json.load(open(S + '/data.json', encoding='utf-8'))
CL = json.load(open(S + '/closure.json'))
REFS = json.load(open(S + '/refs.json'))
tabsById = {t['ID']: t for t in ld('tables')}
colsAll = ld('columns'); colById = {c['ID']: c for c in colsAll}
rels = ld('rels'); deps = ld('deps')
NA = '<span class="na">Not available in the provided source material.</span>'
DT = {1: 'Automatic', 2: 'Text', 6: 'Whole number', 8: 'Decimal', 9: 'Date/time', 10: 'Fixed decimal', 11: 'True/false', 17: 'Binary'}
CK = {1: 'Source column', 2: 'Calculated column', 3: 'Row number', 4: 'Calculated table column'}

# ------------------------------------------------------------------ report pages
secs = sorted(L['sections'], key=lambda s: s.get('ordinal', 0))
PAGES = []
for s in secs:
    c = json.loads(s.get('config', '{}'))
    PAGES.append(dict(name=s['displayName'], id=s['name'], hidden=c.get('visibility') == 1, n=len(s['visualContainers'])))
sec = [s for s in secs if s['displayName'] == 'Forecast'][0]
VC = {json.loads(v['config'])['name']: v for v in sec['visualContainers']}
def vcfg(n): return json.loads(VC[n]['config'])
pcfg = json.loads(sec['config'])

# ------------------------------------------------------------------ visuals (IDs, labels, purposes written for this document)
V = [
 ('V01', ['400bcfdbed8145597511'], 'Page title', 'Text box', 'Page heading "Portfolio Outlook".', 'visible'),
 ('V02', ['67bdf96580e5a038d045'], 'Page subtitle', 'Text box', 'One-line description of the page: where premium, claims and loss ratio are heading next year.', 'visible'),
 ('V03', ['a5ff5fbfd3e928857ee4', 'b38be932205bbb63c280', '22084de783f231cb328d', 'bc913fd38fd683b4cdb8', '83080d4834b537c01a52', 'c9802781c9e9347fafb6', '31bae3ffb0df00f3ffc9'], 'Page navigation bar', 'Group of 6 buttons (page navigation)', 'Moves between the main report pages. The active page (Forecast) is shown in red.', 'visible'),
 ('V04', ['d4e692f10bc3e45602c0'], 'Filter button', 'Button (bookmark)', 'Opens the hidden filter panel (V16-V21) by applying the bookmark "open filter forecast".', 'visible'),
 ('V05', ['9d33d7d64399e4a5309b'], 'Report years label', 'Card (new)', 'Shows the current (latest complete) year and the year being predicted, so every figure on the page can be read against those years.', 'visible'),
 ('V06', ['eecdc562ea9d6dade997'], 'Expected loss ratio card', 'Card (new) with reference labels', 'Headline expected loss ratio for the forecast window, its P10-P90 range, last year\'s loss ratio for the same months and the change in points.', 'visible'),
 ('V07', ['151580c82869396bd613'], 'Expected premium card', 'Card (new) with reference labels', 'Expected premium for the forecast window, its range, last year\'s premium for the same months and the % change.', 'visible'),
 ('V08', ['3da747e3bb50a5bc3994'], 'Expected claims cost card', 'Card (new) with reference labels', 'Expected claims cost (large claims at their average level), its range, last year\'s claims for the same months and the % change.', 'visible'),
 ('V09', ['d25c8a439b8f56498e2e'], '"See Details" button', 'Button (page navigation)', 'Opens the hidden page "Claims drivers" to explain the claims figure.', 'visible'),
 ('V10', ['8f3ecb4b5dd97ad8895d'], 'Large-claims note', 'Card (new)', 'Warns that last year is shown with large claims spread over several years and gives last year as it actually happened.', 'visible'),
 ('V11', ['1b700c4640838541e00d'], 'Actual and Forecast chart', 'Line chart', 'Monthly actuals (black line) and the 12-month forecast (dashed line) with the model\'s P10-P90 band, the target line and value labels, in the view picked in V12.', 'visible'),
 ('V12', ['6b20b2b4e23aecf5cdb8'], 'Chart view selector', 'Slicer (button slicer / advanced slicer)', 'Switches V11 between Claims, Loss Ratio and Premium. Saved selection: Loss Ratio.', 'visible'),
 ('V13', ['41e2a3c4013e983d7a19'], 'Control panel button', 'Button (bookmark)', 'Opens the hidden plan-input panel (V22-V26) by applying the bookmark "control line chart". Tooltip: "Control Panel".', 'visible'),
 ('V14', ['3bb2f684f174dcba64b7'], '"Show how the model sees it" button', 'Button (page navigation)', 'Opens the hidden page "model result " (model validation).', 'visible'),
 ('V15', ['5931f1c8905d11a91222'], 'Management alerts panel', 'Deneb custom visual (Vega)', 'Lists segments (zone, class, policy type) whose combined ratio is or is expected to be above target, ordered Critical first, with the risk text, recommended action and confidence.', 'visible'),
 ('V16', ['e7476cbd0b25c070bb3c'], 'Forecast window slicer', 'Slicer (dropdown, single select)', 'Picks the forecast window (3 months, 6 months, Full year). Saved selection: Full year.', 'filter'),
 ('V17', ['bbd77cd042946511dc37'], 'Zone slicer', 'Slicer (dropdown)', 'Filters the page by zone.', 'filter'),
 ('V18', ['ac7955a6a6d600c70247'], 'Class slicer', 'Slicer (dropdown)', 'Filters the page by class of business (this is the selection the forecast measures read).', 'filter'),
 ('V19', ['01c486b5048101856dc0'], 'Policy type slicer', 'Slicer (dropdown)', 'Filters the page by policy type (product).', 'filter'),
 ('V20', ['446d858271ea02a60ce0'], '"Clear Filter" button', 'Button (bookmark)', 'Applies the bookmark "clear filter forcast", which resets the Zone, Class and Policy type slicers (data only; not the Forecast window).', 'filter'),
 ('V21', ['10ff97ed99d655cc30a3'], 'Close filter panel (X)', 'Button (bookmark)', 'Applies the bookmark "close filter forecast" to hide the filter panel again.', 'filter'),
 ('V22', ['a85ff89017a7379ac704'], 'Plan description text', 'Card (new)', 'Explains the model\'s own premium growth for the forecast year and invites the user to move the sliders.', 'control'),
 ('V23', ['170936140e760073cce9'], 'Plan summary label', 'Card (new)', 'States the selected plan inputs, or "Model forecast (no plan inputs)".', 'control'),
 ('V24', ['fc6f1a5290ab2d59e1a1'], 'New business growth slicer', 'Slicer (single value, strict single select)', 'Plan input: new business growth from -30% to +30% (title "Annual Growth Rate", hidden).', 'control'),
 ('V25', ['00cd5ca843ad1de2ed38'], 'Plan price change slicer', 'Slicer (single value, strict single select)', 'Plan input: average price change; values come from the optimizer\'s tested price changes.', 'control'),
 ('V26', ['34f7cf010695a546de78'], 'Close control panel (X)', 'Button (bookmark)', 'Applies the bookmark "close line chart" to hide the control panel.', 'control'),
]
VID = {}  # layout name -> V id
for vid, names, *_ in V:
    for n in names: VID[n] = vid
DECOR = {'4d10e2f2e08da4557702': 'Control panel background shape', 'f289d57a3a27b0c3d0b5': 'Filter panel background shape',
         '03143c2f097131e5b5d1': 'Group "Group 1" (filter panel slicers)', 'e37ff68e8686d5de18e3': 'Group "filter " (hidden by default)',
         '9051b5d71bc914bd4475': 'Group "control panle" (hidden by default)'}
assert set(VC) == set(VID) | set(DECOR), set(VC) ^ (set(VID) | set(DECOR))

def absrect(n):
    v = VC[n]; c = json.loads(v['config']); x, y = v['x'], v['y']; p = c.get('parentGroupName')
    while p:
        pv = VC[p]; x += pv['x']; y += pv['y']; p = json.loads(pv['config']).get('parentGroupName')
    return x, y, v['width'], v['height']

def proj(n):
    sv = vcfg(n).get('singleVisual', {})
    return {k: [p['queryRef'] for p in vv] for k, vv in sv.get('projections', {}).items()}

def fmt_filter(f):
    e = f.get('expression', {}).get('Column', {}); tbl = e.get('Expression', {}).get('SourceRef', {}).get('Entity'); col = e.get('Property')
    if 'filter' not in f: return f"{tbl}[{col}]: filter card present, no condition set"
    out = []
    for w in f['filter'].get('Where', []):
        cnd = w['Condition']; neg = False
        if 'Not' in cnd: neg = True; cnd = cnd['Not']['Expression']
        if 'In' in cnd:
            vals = [v[0]['Literal']['Value'] for v in cnd['In']['Values']]
            out.append(f"{tbl}[{col}] {'is not' if neg else 'is'} {' or '.join(vals)}")
    return '; '.join(out) or json.dumps(f['filter'])[:200]

def vfilters(names):
    res = []
    for n in names:
        fl = json.loads(VC[n].get('filters') or '[]')
        res += [fmt_filter(f) for f in fl]
    return res

def default_sel(n):
    ob = vcfg(n).get('singleVisual', {}).get('objects', {}); g = ob.get('general', [{}])[0].get('properties', {})
    if 'filter' in g:
        w = g['filter']['filter']['Where'][0]['Condition']['In']['Values']
        return ', '.join(x[0]['Literal']['Value'] for x in w)
    return None

# measures and columns per visual (incl. formatting / reference-label bindings)
vm = collections.OrderedDict(); vc = {}
for vid, names, *_ in V:
    ms, cs = [], []
    for n in names:
        for k, e, p, w in REFS.get(n, []):
            if k == 'Measure' and p not in ms: ms.append(p)
            if k == 'Column' and w != 'filters' and (e, p) not in cs and e not in ('d', 'f', 'c'): cs.append((e, p))
    vm[vid] = ms; vc[vid] = cs
DIRECT = [m for ms in vm.values() for m in ms]
DIRECT = list(dict.fromkeys(DIRECT))

# dependency graph
G = collections.defaultdict(list)
for d in deps:
    if d['OBJECT_TYPE'] == 'MEASURE':
        key = (d['REFERENCED_OBJECT_TYPE'], d['REFERENCED_TABLE'], d['REFERENCED_OBJECT'])
        if key not in G[d['OBJECT']]: G[d['OBJECT']].append(key)
def mchildren(m): return [o for t, tb, o in G[m] if t == 'MEASURE']
def mcols(m): return [(tb, o, t) for t, tb, o in G[m] if t in ('COLUMN', 'CALC_COLUMN')]
def mtables(m): return [tb or o for t, tb, o in G[m] if t in ('TABLE', 'CALC_TABLE')]
USEDBY = collections.defaultdict(set)
for m in CL['closure']:
    for ch in mchildren(m): USEDBY[ch].add(m)
def closure(m, seen=None):
    seen = set() if seen is None else seen
    if m in seen: return seen
    seen.add(m)
    for ch in mchildren(m): closure(ch, seen)
    return seen
VIS_OF = collections.defaultdict(set)   # measure -> visuals (direct or indirect)
VIS_DIRECT = collections.defaultdict(set)
for vid, ms in vm.items():
    for m in ms:
        VIS_DIRECT[m].add(vid)
        for x in closure(m): VIS_OF[x].add(vid)
# measure IDs: direct first in visual order, then supporting alphabetical
order = DIRECT + sorted(set(CL['closure']) - set(DIRECT), key=str.lower)
assert set(order) == set(CL['closure'])
MID = {m: f'M{i+1:02d}' for i, m in enumerate(order)}
MEAS = D['measures']
missing_expl = [m for m in order if m not in E]
assert not missing_expl, missing_expl

def tables_of_visual(vid):
    t = set(e for e, p in vc[vid])
    for m in vm[vid]:
        for x in closure(m):
            for tb, o, k in mcols(x): t.add(tb)
            for tb in mtables(x): t.add(tb)
    return sorted(t, key=str.lower)
def leafcols_of_visual(vid):
    cs = set((e, p, 'COLUMN') for e, p in vc[vid])
    for m in vm[vid]:
        for x in closure(m): cs |= set(mcols(x))
    return sorted(cs, key=lambda z: (z[0].lower(), z[1].lower()))

# ------------------------------------------------------------------ sources
STEP = {
 'fact_forecast_seasonal.csv': 'step 07 (07_forecast_seasonal.py)', 'fact_forecast_total_miss.csv': 'step 07 (07_forecast_seasonal.py)',
 'fact_forecast_motor_class.csv': 'step 07 (per query comment)', 'fact_line_forecast.csv': 'step 22 (per query comment)',
 'fact_alert_basis.csv': 'step 11 (11_build_alerts.py)', 'fact_line_alert_basis.csv': 'step 25 (per query comment)',
 'fact_earned_premium.csv': 'step 01 (01_prepare_real.py)', 'fact_segment_performance_by_year.csv': 'step 05 (05_segment_performance_by_year.py)',
 'fact_line_segment_performance_by_year.csv': None, 'fact_claims_large.csv': 'steps 14 / 21 (per query comment)', 'fact_line_claims_large.csv': 'steps 14 / 21 (per query comment)',
 'fact_lever_allocation.csv': 'step 06 (06_lever_allocation.py)', 'fact_optimal_scenarios.csv': 'step 09 (09_profit_optimizer.py)',
 'fact_scenario_results.csv': 'step 09 (09_profit_optimizer.py); updated by step 27', 'fact_line_pricing.csv': 'step 21 (21_lines_pricing.py)',
 'dim_report_window.csv': 'step 12 (12_report_window.py)', 'dim_scenario.csv': 'step 27 (27_scenarios.py)', 'dim_scenario_segment.csv': 'step 27 (27_scenarios.py)',
 'dim_metric.csv': 'step 08 (08_forecast_kpi_cards.py)', 'dim_zone.csv': 'step 01 (01_prepare_real.py)', 'dim_product.csv': 'step 01 (01_prepare_real.py)',
 'dim_business_class.csv': 'step 01 (01_prepare_real.py)', 'fact_model_performance.csv': 'step 04 (04_backtest.py)'}
B = chr(92)
def files_of(t):
    q = D['parts'].get(t, {}).get('q') or ''
    return list(dict.fromkeys(f.split(B)[-1] for f in re.findall('"(0[0-9]_[A-Za-z]+' + B + B + '[A-Za-z0-9_.]+[.]csv)"', q)))
def kind_of(t):
    p = D['parts'].get(t)
    if not p: return '?'
    if p['type'] == 2: return 'Calculated table (DAX)'
    if t == 'Chart View': return 'Entered data (Power Query, embedded rows)'
    return 'Import (Power Query, CSV)'
PAGE_TABLES = sorted(set(CL['tables']) | {e for v in vc.values() for e, p in v} | {'dim_metric', 'fact_model_performance'}, key=str.lower)
PAGE_TABLES = [t for t in PAGE_TABLES if t in D['parts']]
def refreshed(t):
    r = D['parts'][t]['refreshed']; ms = int(re.search(r'\d+', r).group())
    return (datetime.datetime(1970, 1, 1) + datetime.timedelta(milliseconds=ms) + datetime.timedelta(hours=3)).strftime('%d %b %Y %H:%M')
def ttype(t):
    if t.startswith('fact_'): return 'fact'
    if t.startswith('dim_'): return 'dim'
    return 'other'

# columns used on the page (source + calculated) with usage
COLUSE = collections.defaultdict(lambda: {'m': set(), 'v': set()})
for m in CL['closure']:
    for tb, o, k in mcols(m): COLUSE[(tb, o)]['m'].add(m)
for vid in vm:
    for e, p in vc[vid]: COLUSE[(e, p)]['v'].add(vid)
    for e, p in [(e, p) for (e, p, k) in leafcols_of_visual(vid)]: COLUSE[(e, p)]['v'].add(vid)
# visual-level filter columns
for vid, names, *_ in V:
    for n in names:
        for f in json.loads(VC[n].get('filters') or '[]'):
            e = f['expression']['Column']; COLUSE[(e['Expression']['SourceRef']['Entity'], e['Property'])]['v'].add(vid)
COLMETA = {}
for t, cs in D['columns'].items():
    for c in cs: COLMETA[(t, c['name'].lower())] = c
def colmeta(t, c): return COLMETA.get((t, c.lower()))

# ------------------------------------------------------------------ DAX highlighting
FUNCS = set()
TOK = re.compile(r'(?P<cmt>//[^\n]*|--[^\n]*)|(?P<str>"(?:[^"]|"")*")|(?P<tcol>\'[^\']+\'\[[^\]]+\]|[A-Za-z_][A-Za-z0-9_]*\[[^\]]+\])|(?P<mref>\[[^\]]+\])|(?P<tref>\'[^\']+\')|(?P<fn>[A-Z][A-Z0-9\.]*(?=\s*\())|(?P<kw>\b(?:VAR|RETURN|TRUE|FALSE|IN|NOT|EVALUATE)\b)|(?P<num>\b\d+(?:\.\d+)?(?:E\d+)?\b)')
def hl(code):
    out = []; pos = 0
    for mt in TOK.finditer(code):
        out.append(esc(code[pos:mt.start()])); k = mt.lastgroup; txt = esc(mt.group())
        out.append(f'<span class="d-{k}">{txt}</span>'); pos = mt.end()
        if k == 'fn': FUNCS.add(mt.group())
    out.append(esc(code[pos:]))
    return ''.join(out)
FILTERFN = ['CALCULATE', 'CALCULATETABLE', 'FILTER', 'ALL', 'ALLSELECTED', 'REMOVEFILTERS', 'KEEPFILTERS', 'TREATAS', 'VALUES', 'DISTINCT', 'SELECTEDVALUE', 'HASONEVALUE', 'ISFILTERED', 'ISINSCOPE', 'EXCEPT', 'SUMX', 'MAXX', 'MINX', 'PERCENTILEX.INC']
def filterctx(expr):
    found = [f for f in FILTERFN if re.search(r'(?<![A-Z.])' + re.escape(f) + r'\s*\(', expr)]
    rm = sorted(set(re.findall(r'REMOVEFILTERS\s*\(\s*([^()]*?)\s*\)', expr)))
    return found, rm

# ------------------------------------------------------------------ HTML helpers
def table(head, rows, cls='', widths=None):
    cg = ''.join(f'<col style="width:{w}">' for w in widths) if widths else ''
    th = ''.join(f'<th>{h}</th>' for h in head)
    tr = ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in r) + '</tr>' for r in rows)
    return f'<table class="tbl {cls}"><colgroup>{cg}</colgroup><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'
def blk(inner, cls='', attrs=''): return f'<div class="blk {cls}" {attrs}>{inner}</div>'
def h2(t, sub=''): return blk(f'<h2>{t}</h2>' + (f'<p class="lead">{sub}</p>' if sub else ''), 'hblk')
def vtag(v): return f'<span class="vtag">{v}</span>'
def mtag(m): return f'<a class="mtag" href="#m-{MID[m]}">{MID[m]}</a>'
def mname(m): return f'<a class="mlink" href="#m-{MID[m]}">{esc(m)}</a>'
def code(t): return f'<code>{esc(t)}</code>'
def colref(t, c): return f'<code>{esc(t)}[{esc(c)}]</code>'
def kpis(items): return blk('<div class="kpis">' + ''.join(f'<div class="kpi"><div class="kl">{esc(a)}</div><div class="kv">{b}</div><div class="ks">{c}</div></div>' for a, b, c in items) + '</div>')
def note(t, kind='info'): return blk(f'<div class="note {kind}">{t}</div>')

SECTIONS = []   # (key, pageName, view, title, [blocks])
def section(key, page, view, title, blocks): SECTIONS.append(dict(key=key, page=page, view=view, title=title, blocks=blocks))

# ================================================================== COVER + CONTENTS


toc_rows = ''.join(f'<div class="toc-row lvl{lv}" data-target="{tg}"><a href="#{tg}">{t}</a><span class="dots"></span><span class="pg" data-pg="{tg}"></span></div>' for lv, t, tg in [
 (0, 'Report page index', 's-index'), (0, 'Forecast · Data sources', 's-f-ds'), (1, 'A. Source overview', 's-f-ds'), (1, 'B. Source table inventory', 's-f-ds-b'),
 (1, 'C. Data lineage', 's-f-ds-c'), (1, 'D. Visual-to-source mapping', 's-f-ds-d'), (1, 'E. Transformations', 's-f-ds-e'),
 (0, 'Forecast · Measures &amp; relationships', 's-f-mr'), (1, 'A. Report screenshot with visual markers', 's-f-mr'), (1, 'B. Visual inventory', 's-f-mr-b'),
 (1, 'C. Visual details', 's-f-mr-c'), (1, 'D. Measure mapping', 's-f-mr-d'), (1, 'E. Data model relationships', 's-f-mr-e'),
 (0, 'Forecast · DAX formulas', 's-f-dx'), (1, 'A. Measure inventory', 's-f-dx'), (1, 'E. Calculation dependencies', 's-f-dx-e'), (1, 'B-D. Measure cards (formula, explanation)', 's-f-dx-b'),
 (0, 'Glossary and notes', 's-gloss')])
idx_rows = [[f'{i+1}', ('<b>' if p['name'] == 'Forecast' else '') + esc(p['name']) + ('</b>' if p['name'] == 'Forecast' else ''), 'Hidden' if p['hidden'] else 'Visible', str(p['n']),
             '<span class="ok">Documented in this version</span>' if p['name'] == 'Forecast' else '<span class="na">Planned (after format approval)</span>'] for i, p in enumerate(PAGES)]
section('toc', None, None, 'Contents', [h2('Table of contents'), blk(f'<div class="toc">{toc_rows}</div>', 'toc-blk')])
section('index', None, None, 'Report page index', [h2('Report page index', 'All pages of the report in their original order and names (trailing spaces in some names are original). Visual containers include shapes, groups and buttons.'),
    blk(table(['#', 'Report page', 'Page visibility', 'Visual containers', 'Status'], idx_rows, widths=['6%', '34%', '16%', '16%', '28%']), 'tblk', 'data-split="table"')])

# ================================================================== VIEW 1: DATA SOURCES
src_rows = []
for t in PAGE_TABLES:
    fs = files_of(t)
    src_rows.append([code(t), {'fact': 'Fact', 'dim': 'Dimension'}.get(ttype(t), 'Helper / parameter'), kind_of(t),
                     '<br>'.join(code(f) for f in fs) or ('DAX expression' if D['parts'][t]['type'] == 2 else 'Rows embedded in the query'),
                     '<br>'.join(esc(STEP.get(f) or 'not verified') for f in fs) or '—', refreshed(t)])
ds = [h2('A. Source overview', 'Where the information on the Forecast page comes from.', ),
 kpis([('Source system', 'CSV files', 'written by the project\'s Python pipeline (run_all.py); with <code>--source oracle</code> it reads the Oracle warehouse (docs/DATA_WORKFLOW.md)'),
       ('Folder', 'DataFolder', '<code>\\\\JO03MW704\\C$\\Users\\rbarqawi\\Projects\\Predictive-Analytics-Forecasting\\data\\real\\</code>'),
       ('Connection', 'Import', 'Folder.Contents through the shared function <code>DataFile</code> (one data source on Report Server)'),
       ('Last refresh', refreshed('fact_forecast_seasonal'), 'partition refresh time in the model (UTC+3)'),
       ('Database', 'none', 'No database connection in the model: the files are the source. Warehouse schema not available in the provided source material.')]),
 blk('<h3>Shared query objects</h3>' + table(['Object', 'Kind', 'Role'], [
    [code('DataFolder'), 'Text parameter (required)', 'Root folder of the CSV files (value above).'],
    [code('DataFile'), 'Function (file as text) as binary', 'Splits the relative path, walks <code>Folder.Contents(DataFolder)</code> level by level and returns the file\'s binary content; raises an error "Not found under DataFolder" when the file is missing.']], widths=['18%', '26%', '56%'])),
 blk('<h3>Source tables used by this page</h3>' + table(['Model table', 'Role', 'Storage / kind', 'Source file(s)', 'Written by pipeline', 'Refreshed'], src_rows, 'small', ['17%', '9%', '16%', '24%', '22%', '12%']), 'tblk', 'data-split="table"'),
 note('<b>Role</b> follows the model\'s own table-name prefixes (fact_ / dim_); tables without a prefix are parameter or helper tables. <b>Written by pipeline</b> comes from the repository code or the comments inside the Power Query; "not verified" means neither states it. The table <code>measures table</code> (DAX: <code>Row("Column", BLANK())</code>) only holds measures.'),
]
section('f-ds', 'Forecast', 'ds', 'Data sources', ds)

# B. inventory
inv = []
for (t, c), u in sorted(COLUSE.items(), key=lambda z: (z[0][0].lower(), z[0][1].lower())):
    if t not in D['columns'] and t != 'measures table':
        continue
    cm = colmeta(t, c)
    typ = DT.get(cm['type'], str(cm['type'])) if cm else '?'
    kind = CK.get(cm['kind'], '?') if cm else '?'
    desc = esc(cm['desc']) if cm and cm.get('desc') else NA
    used = ' '.join(vtag(v) for v in sorted(u['v'])) + (' ' if u['v'] and u['m'] else '') + ' '.join(mtag(m) for m in sorted(u['m'], key=lambda m: MID[m]))
    inv.append([colref(t, cm['name'] if cm else c), f'{typ}<br><span class="sub">{kind}</span>', desc, used])
ds_b = [h2('B. Source table inventory', f'All {len(inv)} columns the Forecast page reads: through a visual field, a visual filter or any measure in its dependency chain. Business descriptions are the model\'s own column descriptions; where the model has none the cell says so. V = visual, M = measure ID (see DAX view).'),
        blk(table(['Table[Column]', 'Data type / kind', 'Business description (model)', 'Used in'], inv, 'small', ['27%', '13%', '37%', '23%']), 'tblk', 'data-split="table"')]
section('s-f-ds-b', 'Forecast', 'ds', 'Data sources', ds_b)

# C. lineage SVG
def short(t, n=16): return t if len(t) <= n else t[:n-1].rstrip() + '…'
def lineage_svg():
    vis = [v for v in vm if vm[v] or vc[v]]
    tbls = sorted({t for v in vis for t in tables_of_visual(v)} - {'measures table'}, key=lambda t: (ttype(t) != 'fact', t.lower()))
    files = []
    for t in tbls:
        for f in files_of(t):
            if f not in files: files.append(f)
    W, H = 1010, 545; colx = [8, 150, 400, 655, 880]
    def ys(n, top=44, bot=540): step = (bot - top) / max(n, 1); return [top + step * i + step / 2 for i in range(n)]
    fy = dict(zip(files, ys(len(files)))); ty = dict(zip(tbls, ys(len(tbls)))); vy = dict(zip(vis, ys(len(vis))))
    out = [f'<svg viewBox="0 0 {W} {H}" class="lineage" xmlns="http://www.w3.org/2000/svg">',
           '<defs><marker id="ar" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#9AA8B6"/></marker></defs>']
    for x, lab in zip(colx, ['SOURCE SYSTEM', 'SOURCE FILE (CSV)', 'MODEL TABLE', 'MEASURES (count)', 'REPORT VISUAL']):
        out.append(f'<text x="{x}" y="24" class="lh">{lab}</text>')
    # source system box
    out.append(f'<rect x="{colx[0]}" y="232" width="118" height="120" rx="6" class="bx src"/><text x="{colx[0]+59}" y="267" class="bt c">Oracle warehouse</text><text x="{colx[0]+59}" y="283" class="bs c">via Python pipeline</text><text x="{colx[0]+59}" y="299" class="bs c">run_all.py</text><text x="{colx[0]+59}" y="322" class="bs c">→ data\\real\\</text>')
    for f in files:
        y = fy[f]; out.append(f'<path d="M{colx[0]+118},292 C{colx[1]-30},292 {colx[1]-30},{y} {colx[1]},{y}" class="ln" marker-end="url(#ar)"/>')
        out.append(f'<rect x="{colx[1]}" y="{y-9}" width="205" height="18" rx="3" class="bx file"/><text x="{colx[1]+5}" y="{y+4}" class="bs">{esc(f)}</text>')
    for t in tbls:
        y = ty[t]; cls = {'fact': 'fact', 'dim': 'dim'}.get(ttype(t), 'oth')
        if D['parts'][t]['type'] == 2 or not files_of(t):
            out.append(f'<text x="{colx[2]-4}" y="{y+4}" class="bs r">{"DAX" if D["parts"][t]["type"]==2 else "rows in query"}</text>')
        for f in files_of(t):
            out.append(f'<path d="M{colx[1]+205},{fy[f]} C{colx[2]-40},{fy[f]} {colx[2]-40},{y} {colx[2]},{y}" class="ln" marker-end="url(#ar)"/>')
        out.append(f'<rect x="{colx[2]}" y="{y-9}" width="200" height="18" rx="3" class="bx {cls}"/><text x="{colx[2]+5}" y="{y+4}" class="bs">{esc(t)}</text>')
    for v in vis:
        y = vy[v]; nm = len({x for m in vm[v] for x in closure(m)})
        out.append(f'<rect x="{colx[3]}" y="{y-9}" width="150" height="18" rx="3" class="bx meas"/><text x="{colx[3]+5}" y="{y+4}" class="bs">{(str(len(vm[v])) + " direct · " + str(nm) + " in chain") if vm[v] else "columns only (slicer)"}</text>')
        out.append(f'<path d="M{colx[3]+150},{y} L{colx[4]},{y}" class="ln" marker-end="url(#ar)"/>')
        out.append(f'<rect x="{colx[4]}" y="{y-9}" width="122" height="18" rx="3" class="bx vis"/><text x="{colx[4]+5}" y="{y+4}" class="bs"><tspan class="bt">{v}</tspan> {esc(short([x for x in V if x[0]==v][0][2]))}</text>')
        for t in tables_of_visual(v):
            if t in ty: out.append(f'<path d="M{colx[2]+200},{ty[t]} C{colx[3]-30},{ty[t]} {colx[3]-30},{y} {colx[3]},{y}" class="ln2"/>')
    out.append('</svg>')
    return ''.join(out)
legend = '<div class="legend"><span class="lg src"></span>Source system <span class="lg file"></span>CSV file <span class="lg fact"></span>Fact table <span class="lg dim"></span>Dimension table <span class="lg oth"></span>Helper / parameter table <span class="lg meas"></span>Measures <span class="lg vis"></span>Visual</div>'
ds_c = [h2('C. Data lineage', 'Source system → source file → model table → measures → report visual. Lines from a model table to a visual mean at least one column of that table is read by the visual or by a measure in its dependency chain (from INFO.CALCDEPENDENCY). Visuals without data (text, buttons) are left out.'),
        blk(lineage_svg() + legend, 'svgblk')]
# chains for main KPIs
def chain_rows():
    rows = []
    for v, m in [('V06', 'FC Loss Ratio'), ('V07', 'FC Total Premium'), ('V08', 'FC Total Claims'), ('V11', 'Chart Forecast'), ('V15', 'Alert Severity'), ('V05', 'Report Years Label')]:
        leaves = sorted({(tb, o) for x in closure(m) for tb, o, k in mcols(x)})
        fs = sorted({f for tb, o in leaves for f in files_of(tb)})
        rows.append([f'{vtag(v)}', ', '.join(code(f) for f in fs) or '—', '<br>'.join(colref(t, c) for t, c in leaves), mname(m) + f' <span class="sub">+{len(closure(m))-1} measures in chain</span>'])
    return rows
ds_c.append(blk('<h3>Lineage of the headline value of each data visual</h3>' + table(['Visual', 'Source file(s)', 'Source / calculated columns (leaf level)', 'Headline measure'], chain_rows(), 'small', ['8%', '27%', '43%', '22%']), 'tblk', 'data-split="table"'))
section('s-f-ds-c', 'Forecast', 'ds', 'Data sources', ds_c)

# D. visual to source
vs_rows = []
for vid, names, nm, typ, purpose, state in V:
    tb = tables_of_visual(vid)
    if not tb:
        vs_rows.append([vtag(vid), esc(nm), '<span class="sub">No data fields (text, shape or button)</span>', '—']); continue
    lc = leafcols_of_visual(vid)
    bytab = collections.OrderedDict()
    for t, c, k in lc: bytab.setdefault(t, []).append(c + ('*' if k == 'CALC_COLUMN' else ''))
    vs_rows.append([vtag(vid), esc(nm), '<br>'.join(code(t) for t in tb if t != 'measures table'),
                    '<br>'.join(f'<b>{esc(t)}</b>: ' + ', '.join(esc(c) for c in cs) for t, cs in bytab.items())])
ds_d = [h2('D. Visual-to-source mapping', 'Every visual on the page and the tables / columns its values come from, including columns reached through measures. * = calculated column. Visuals V16-V26 sit in panels that are hidden until opened by a button.'),
        blk(table(['Visual', 'Visual name', 'Source tables', 'Source columns'], vs_rows, 'small', ['7%', '20%', '23%', '50%']), 'tblk', 'data-split="table"')]
section('s-f-ds-d', 'Forecast', 'ds', 'Data sources', ds_d)

# E. transformations
STDTXT = {'Types': 'Type list (column name → data type)', 'Source': 'Csv.Document(DataFile(…)) — read the CSV (comma, UTF-8)', '#"Promoted Headers"': 'Promote first row to headers',
          '#"By Name"': 'Table.SelectColumns by name, MissingField.Error (a missing column stops the refresh)', '#"Changed Type"': 'Table.TransformColumnTypes with culture en-US'}
tr_rows = []
for t in PAGE_TABLES:
    p = D['parts'][t]; q = p['q'] or ''
    if p['type'] == 2:
        tr_rows.append([code(t), 'DAX calculated table', f'<pre class="mini">{hl(q.strip())}</pre>']); continue
    steps = re.findall(r'^\s{4}(#"[^"]+"|\w+)\s*=\s*(.*)$', q, re.M)
    items = []
    for nmx, rhs in steps:
        if nmx in STDTXT and t != 'fact_alert_basis' and not (t in ('fact_forecast_seasonal', 'fact_segment_performance') and nmx == '#"Changed Type"'):
            items.append(f'<li><code>{esc(nmx)}</code> {esc(STDTXT[nmx])}</li>')
        else:
            fn = re.findall(r'([A-Z][A-Za-z]+\.[A-Za-z]+)\s*\(', rhs)
            items.append(f'<li><code>{esc(nmx)}</code> {esc(", ".join(dict.fromkeys(fn)) or rhs.strip()[:90])}</li>')
    tr_rows.append([code(t), {'Chart View': 'Entered data'}.get(t, 'Power Query (M)'), '<ol class="steps">' + ''.join(items) + '</ol>'])
calc_rows = []
for t in PAGE_TABLES:
    for c in D['columns'].get(t, []):
        if c['kind'] == 2 and ((t, c['name']) in COLUSE or (t, c['name'].upper()) in COLUSE or t in ('fact_forecast_seasonal', 'dim_policy_year', 'fact_model_performance', 'dim_metric')):
            calc_rows.append([colref(t, c['name']), DT.get(c['type'], '?'), f'<pre class="mini">{hl(c["expr"].strip())}</pre>'])
ds_e = [h2('E. Transformations', 'Power Query steps of each table the page uses, by step name as written in the query, and the DAX calculated columns on those tables. Step names are original; the description lists the M functions the step calls.'),
        blk(table(['Table', 'Kind', 'Applied steps (in order)'], tr_rows, 'small', ['20%', '14%', '66%']), 'tblk', 'data-split="table"'),
        note('<b>Notable steps.</b> <code>fact_forecast_seasonal</code> combines three files (motor portfolio, other lines, motor classes), keeps months from <code>dim_report_window[FIRST_YEAR]</code> on (<code>#"Report Years"</code>), and adds <code>HORIZON_ORDER</code> (3M=1, 6M=2, 12M=3, else 0). <code>fact_segment_performance</code> combines motor and other-line files, keeps policy years FIRST_YEAR…CURRENT_YEAR, and left-joins large-claim columns (null → 0). <code>dim_zone_summary</code> is built from <code>dim_zone.csv</code>, removes duplicate REGION rows and always adds an "Unspecified" zone. <code>Chart View</code> holds the rows Claims, Premium, Loss Ratio (decoded from the embedded data).'),
        blk('<h3>Calculated columns (DAX) on these tables</h3>' + table(['Column', 'Type', 'DAX expression'], calc_rows, 'small', ['26%', '10%', '64%']), 'tblk', 'data-split="table"')]
section('s-f-ds-e', 'Forecast', 'ds', 'Data sources', ds_e)

# ================================================================== VIEW 2: MEASURES & RELATIONSHIPS
marks = []
for vid, names, nm, typ, purpose, state in V:
    if state != 'visible': continue
    x, y, w, h = absrect(names[0])
    marks.append(f'<div class="vbox" style="left:{x/19.2:.3f}%;top:{y/10.8:.3f}%;width:{w/19.2:.3f}%;height:{h/10.8:.3f}%"></div><div class="vmark" style="left:{x/19.2:.3f}%;top:{y/10.8:.3f}%">{vid[1:]}</div>')
shot = f'''<div class="shot"><img src="forecast_page.png"/>{"".join(marks)}</div>'''
legend_v = ''.join(f'<div><b>{vid[1:]}</b> {esc(nm)}</div>' for vid, names, nm, typ, purpose, state in V if state == 'visible')
mr_a = [h2('A. Report screenshot with visual markers', 'Actual screenshot of the Forecast page in Power BI Desktop (saved state, 6 Dec 2026). Numbered markers sit on the top-left corner of each visual; outlines show the visual\'s box from the report layout.'),
        blk(f'<div class="shotwrap">{shot}<div class="shotlegend"><div class="slh">Visual markers</div>{legend_v}<div class="sln">The small "Forecast" label under the chart is a Power BI Desktop page-tab tooltip, not part of the report.</div></div></div>'),
        ]
hid_rows = []
for vid, names, nm, typ, purpose, state in V:
    if state == 'visible': continue
    x, y, w, h = absrect(names[0])
    hid_rows.append([vtag(vid), esc(nm), esc(typ), 'Filter panel (group "filter ")' if state == 'filter' else 'Control panel (group "control panle")', f'x {x:.0f}, y {y:.0f}, {w:.0f}×{h:.0f}'])
mr_a.append(blk('<h3>Visuals in hidden panels (not in the screenshot)</h3>' + table(['Visual', 'Name', 'Type', 'Panel', 'Position on 1920×1080 canvas'], hid_rows, 'small', ['8%', '27%', '25%', '24%', '16%']), 'tblk', 'data-split="table"'))
mr_a.append(note('Both panels are saved hidden (<code>isHidden</code> on the group). Screenshot of the opened panels: Not available in the provided source material. They open with V04 (filter) and V13 (control panel); capturing them needs those buttons clicked in Desktop, which changes the report\'s saved state.', 'warn'))
section('f-mr', 'Forecast', 'mr', 'Measures & relationships', mr_a)

inv_rows = []
for vid, names, nm, typ, purpose, state in V:
    inv_rows.append([vtag(vid), esc(nm), esc(typ), esc(purpose), ' '.join(mtag(m) for m in vm[vid]) or '<span class="sub">none</span>'])
mr_b = [h2('B. Visual inventory', f'{len(V)} documented visuals (V01-V{len(V):02d}). Not numbered: 2 background shapes and 3 groups that only hold other visuals, plus the page background image. Measure IDs link to their DAX cards.'),
        blk(table(['Visual ID', 'Visual name', 'Visual type', 'Purpose', 'Measures used'], inv_rows, 'small', ['8%', '18%', '17%', '39%', '18%']), 'tblk', 'data-split="table"')]
section('s-f-mr-b', 'Forecast', 'mr', 'Measures & relationships', mr_b)

# C. details
ROLE = {'Data': 'Value', 'Tooltips': 'Tooltips', 'Values': 'Field', 'Category': 'X-axis', 'Y': 'Y-axis (series)', 'dataset': 'Dataset (Deneb values)'}
def bindings(n):
    out = []
    for k, e, p, w in REFS.get(n, []):
        pass
    return out
INTER = collections.defaultdict(list)
for r in pcfg.get('relationships', []):
    INTER[VID.get(r['source'], r['source'])].append((VID.get(r['target'], r['target']), r['type']))
ITXT = {1: 'Filter', 2: 'Highlight', 3: 'None'}
EXTRA = {
 'V06': [('Reference label 1', 'Loss Ratio Range ("Forecasting range")'), ('Reference label 2', 'Loss Ratio Last Year ("LR Last Year")'), ('Reference label 3', 'Loss Ratio vs Last Year pts ("vs Last Year"); also sets its font colour')],
 'V07': [('Reference label 1', 'Premium Range'), ('Reference label 2', 'Premium Last Year'), ('Reference label 3', 'Premium vs Last Year % (also font colour)')],
 'V08': [('Reference label 1', 'Claims Cost Range'), ('Reference label 2', 'Claims Cost Last Year'), ('Reference label 3', 'Claims Cost vs Last Year % (also font colour)')],
 'V11': [('Error bars (upper bound)', 'Chart Forecast'), ('Error bars (lower bound)', 'Chart Target'), ('Subtitle (field value)', 'Chart Title'),
         ('Series styling', 'Chart Actual solid line; Chart Forecast dashed with area; Chart CI Upper / Lower area only (band); Chart Target dashed; Chart Label markers + data labels only; Chart Gap data labels only')],
}
NOTES = {
 'V06': 'The visual filter on <code>dim_metric[METRIC]</code> has no effect on the values: <code>dim_metric</code> has no relationships and no measure on this page reads it.',
 'V07': 'Same note as V06 for the <code>dim_metric</code> filter.', 'V08': 'Same note as V06 for the <code>dim_metric</code> filter.',
 'V12': 'Writes to the disconnected table <code>Chart View</code>; the chart measures read it with <code>SELECTEDVALUE(\'Chart View\'[Metric], "Claims")</code>. The filter card on <code>dim_metric[DISPLAY_NAME]</code> has no condition.',
 'V16': 'Slicer list excludes FORECAST_HORIZON = ACTUAL. The second visual filter (on <code>fact_model_performance</code>, a table with no relationships) is kept from an earlier design. Interaction to V11 is None, and the chart measures remove horizon filters anyway, so the window changes the cards only.',
 'V17': '<code>fact_forecast_seasonal</code> has no relationship to <code>dim_zone_summary</code>, so the forecast cards and lines do not change with zone. Zone reaches V15 (alerts) and the measures reading related fact tables (target line via Expense Ratio, Plan Volume Factor).',
 'V18': 'The forecast measures read this selection through <code>[Forecast Segment In Scope]</code> (VALUES / ISFILTERED on <code>dim_business_class</code>).',
 'V19': 'Same as V17: no path to <code>fact_forecast_seasonal</code>; affects V15 and the related-fact measures. Visual filter hides Individual Medical and Group Medical.',
 'V15': 'Vega spec stored inside the visual (Deneb 2.0.1.0, provider Vega). Rows with a blank Alert Severity are not drawn.',
}
det = [h2('C. Visual details', 'Fields by well, visual-level filters, saved selections and interactions for every visual. Report-level filters: none. Page-level filters: none.')]
for vid, names, nm, typ, purpose, state in V:
    rows = []
    for n in names:
        for role, refs in proj(n).items():
            rows.append([ROLE.get(role, role), ', '.join(esc(r) for r in refs)])
    for a, b in EXTRA.get(vid, []): rows.append([a, esc(b)])
    fl = vfilters(names); ds_ = default_sel(names[0])
    if ds_: rows.append(['Saved selection', esc(ds_)])
    rows.append(['Visual-level filters', '<br>'.join(esc(f) for f in fl) or 'none'])
    it = INTER.get(vid, [])
    if it: rows.append(['Edited interactions (to)', ', '.join(f'{t} {ITXT.get(k, k)}' for t, k in it)])
    nav = []
    for n in names:
        vl = vcfg(n).get('singleVisual', {}).get('vcObjects', {}).get('visualLink')
        if vl:
            pr = vl[0]['properties']; ty = pr['type']['expr']['Literal']['Value'].strip("'")
            if ty == 'Bookmark':
                bid = pr['bookmark']['expr']['Literal']['Value'].strip("'"); bn = [b['displayName'] for b in json.loads(L['config'])['bookmarks'] if b['name'] == bid]
                nav.append(f'Bookmark "{esc(bn[0] if bn else bid)}"')
            else:
                sid = pr['navigationSection']['expr']['Literal']['Value'].strip("'"); pn = [p['name'] for p in PAGES if p['id'] == sid]
                nav.append(f'Page "{esc(pn[0] if pn else sid)}"')
    if nav: rows.append(['Action', '<br>'.join(nav) if len(nav) < 3 else ' · '.join(nav)])
    vis = {'visible': 'Visible', 'filter': 'Hidden in the saved state; shown by V04', 'control': 'Hidden in the saved state; shown by V13'}[state]
    rows.append(['Default visibility', vis])
    nt = NOTES.get(vid)
    body = f'''<div class="vcard"><div class="vch">{vtag(vid)}<span class="vcn">{esc(nm)}</span><span class="vct">{esc(typ)}</span><span class="vcid">layout id {esc(names[0])}</span></div>
<p class="vcp">{esc(purpose)}</p>{table(['Property', 'Value'], rows, 'kv', ['22%', '78%'])}{f'<div class="note info sm">{nt}</div>' if nt else ''}</div>'''
    det.append(blk(body))
det.append(note('<b>Interaction codes</b> are read from the page\'s saved interaction list (1 = Filter, 3 = None). Pairs not listed use Power BI\'s default.'))
section('s-f-mr-c', 'Forecast', 'mr', 'Measures & relationships', det)

mm_rows = []
for m in DIRECT:
    tb = sorted({tb for x in closure(m) for tb, o, k in mcols(x)} | {tb for x in closure(m) for tb in mtables(x)}, key=str.lower)
    reuse = len(VIS_DIRECT[m]) > 1
    mm_rows.append([mtag(m) + ' ' + mname(m) + (' <span class="pill">reused</span>' if reuse else ''), esc(MEAS[m]['desc'] or E[m][1]) + ('' if MEAS[m]['desc'] else ' <span class="sub">(author note; model has no description)</span>'),
                    ' '.join(vtag(v) for v in sorted(VIS_DIRECT[m])), ', '.join(code(t) for t in tb)])
mr_d = [h2('D. Measure mapping', f'The {len(DIRECT)} measures placed directly on visuals (fields, reference labels, tooltips, error bars, subtitle). The other {len(order)-len(DIRECT)} measures are only reached through these; the DAX view lists all {len(order)}. Descriptions are the model\'s own measure descriptions. "Source tables" includes tables reached through the dependency chain.'),
        blk(table(['Measure', 'Description', 'Used in visuals', 'Source tables'], mm_rows, 'small', ['22%', '45%', '9%', '24%']), 'tblk', 'data-split="table"')]
section('s-f-mr-d', 'Forecast', 'mr', 'Measures & relationships', mr_d)

# E. relationships
REL_TABLES = set(CL['tables']) | {'dim_zone_summary', 'dim_product', 'dim_business_class'}
rel_rows = []; rel_used = []
for r in rels:
    ft = tabsById[r['FromTableID']]['Name']; tt = tabsById[r['ToTableID']]['Name']
    fc = colById[r['FromColumnID']]; tc = colById[r['ToColumnID']]
    rel = dict(ft=ft, fc=fc.get('ExplicitName') or fc.get('InferredName'), tt=tt, tc=tc.get('ExplicitName') or tc.get('InferredName'),
               card={(2, 1): '*:1', (1, 2): '1:*', (1, 1): '1:1', (2, 2): '*:*'}[(r['FromCardinality'], r['ToCardinality'])],
               cf={1: 'Single', 2: 'Both'}.get(r['CrossFilteringBehavior'], str(r['CrossFilteringBehavior'])), active=r['IsActive'])
    rel['page'] = ft in REL_TABLES and tt in REL_TABLES
    rel_used.append(rel)
for r in sorted(rel_used, key=lambda r: (not r['page'], r['tt'], r['ft'])):
    rel_rows.append([('<b>' if r['page'] else '') + esc(r['ft']) + ('</b>' if r['page'] else ''), esc(r['fc']), esc(r['tt']), esc(r['tc']), r['card'], r['cf'], 'Active' if r['active'] else 'Inactive',
                     '<span class="ok">Yes</span>' if r['page'] else '<span class="sub">No</span>'])
def rel_svg():
    dims = ['dim_zone_summary', 'dim_business_class', 'dim_product', 'dim_policy_year', 'dim_case', 'dim_scenario']
    facts = ['fact_alert_basis', 'fact_segment_performance', 'fact_earned_premium', 'fact_lever_allocation', 'fact_optimal_scenarios', 'fact_scenario_results', 'fact_line_pricing', 'dim_scenario_segment']
    W, H = 1010, 420; dx = {d: 20 + i * 165 for i, d in enumerate(dims)}; fx = {f: 8 + i * 125 for i, f in enumerate(facts)}
    o = [f'<svg viewBox="0 0 {W} {H}" class="rel" xmlns="http://www.w3.org/2000/svg"><defs><marker id="ar2" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#2878B5"/></marker></defs>']
    o.append('<text x="10" y="18" class="lh">DIMENSION TABLES (one side)</text><text x="10" y="374" class="lh">FACT / DETAIL TABLES (many side) · line colour = dimension</text>')
    used = [r for r in rel_used if r['page'] and r['tt'] in dx and r['ft'] in fx]
    PAL = dict(zip(dims, ['#2878B5', '#16A6A1', '#C2185B', '#E2A400', '#6A4FB3', '#5D7A8C']))
    for d in dims: o.append(f'<marker id="a-{d}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="{PAL[d]}"/></marker>')
    for r in used:
        x1 = dx[r['tt']] + 75; y1 = 88; x2 = fx[r['ft']] + 58 + (dims.index(r['tt']) - 2.5) * 7; y2 = 318
        o.append(f'<path d="M{x1},{y1} C{x1},{(y1+y2)/2} {x2},{(y1+y2)/2} {x2},{y2-2}" class="rl" style="stroke:{PAL[r["tt"]]}" marker-end="url(#a-{r["tt"]})"/>')
    for d in dims:
        o.append(f'<rect x="{dx[d]}" y="34" width="150" height="54" rx="6" class="bx dim"/><text x="{dx[d]+75}" y="56" class="bt c">{esc(d)}</text>')
        keys = sorted({r['tc'] for r in used if r['tt'] == d}); o.append(f'<text x="{dx[d]+75}" y="74" class="bs c">key: {esc(", ".join(keys))}</text><text x="{dx[d]+142}" y="102" class="card">1</text>')
    for f in facts:
        cls = 'fact' if f.startswith('fact_') else 'dim'
        o.append(f'<rect x="{fx[f]}" y="318" width="117" height="40" rx="6" class="bx {cls}"/><text x="{fx[f]+58}" y="336" class="bt c sm">{esc(f.replace("fact_", "fact_"))}</text><text x="{fx[f]+58}" y="350" class="bs c">{sum(1 for r in used if r["ft"]==f)} relationship(s)</text><text x="{fx[f]+6}" y="313" class="card">*</text>')
    o.append('<text x="10" y="396" class="bs">Arrow = filter direction (dimension → fact, single). All relationships shown are many-to-one (*:1), single direction, active.</text>')
    o.append('<text x="10" y="413" class="bs">Disconnected tables read by this page (no relationships): fact_forecast_seasonal, fact_forecast_total_miss, dim_report_window, Chart View, Plan New Business Growth, Plan Price Change, SL Case, dim_metric, fact_model_performance, measures table.</text></svg>')
    return ''.join(o)
mr_e = [h2('E. Data model relationships', 'From the model metadata (INFO.RELATIONSHIPS). The diagram shows the relationships among tables this page reads; the table lists every relationship in the model and marks those relevant to the page.'),
        blk(rel_svg(), 'svgblk'),
        note('<b>Key point for this page.</b> The main forecast table <code>fact_forecast_seasonal</code> has <b>no</b> relationships. The forecast measures apply the class selection themselves (<code>[Forecast Segment In Scope]</code> inside <code>FILTER(ALL(fact_forecast_seasonal[SEGMENT_ID]), …)</code>) and read last-year months with <code>TREATAS</code>. Fact / dimension roles are taken from the model\'s table-name prefixes; the model has no bridge table in this area. <code>dim_scenario_segment</code> is a detail table on the many side of <code>dim_scenario</code>.', 'warn'),
        blk(table(['From table (many)', 'From column', 'To table (one)', 'To column', 'Cardinality', 'Cross-filter', 'Status', 'Relevant to page'], rel_rows, 'small', ['20%', '14%', '17%', '13%', '9%', '9%', '8%', '10%']), 'tblk', 'data-split="table"')]
section('s-f-mr-e', 'Forecast', 'mr', 'Measures & relationships', mr_e)

# ================================================================== VIEW 3: DAX
mi_rows = []
for m in order:
    vv = sorted(VIS_OF[m]); d = sorted(VIS_DIRECT[m])
    used = ' '.join(vtag(v) for v in d) + (f' <span class="sub">via chain: {" ".join(v for v in vv if v not in d)}</span>' if set(vv) - set(d) else '')
    mi_rows.append([f'<a class="mtag" href="#m-{MID[m]}">{MID[m]}</a>', mname(m) + ('' if MEAS[m]['table'] == 'measures table' else f' <span class="sub">({esc(MEAS[m]["table"])})</span>'), esc(E[m][1]), used])
dx_a = [h2('A. Measure inventory', f'All {len(order)} measures the Forecast page evaluates: M01-M{len(DIRECT):02d} sit directly on visuals; M{len(DIRECT)+1:02d}-M{len(order):02d} are reached through them. All live in <code>measures table</code> unless noted. "via chain" = the visual uses the measure through another measure.'),
        blk(table(['ID', 'Measure name', 'Business purpose', 'Used in'], mi_rows, 'small', ['6%', '24%', '50%', '20%']), 'tblk', 'data-split="table"')]
section('f-dx', 'Forecast', 'dax', 'DAX formulas', dx_a)

# E. dependency trees
TREE_SEEN = {}
def tree_rows(root_vis, m):
    rows = []; seen = set()
    def walk(x, depth, last_flags):
        prefix = ''.join('<span class="tl">' + ('&nbsp;&nbsp;' if lf else '│&nbsp;') + '</span>' for lf in last_flags[:-1]) + ('<span class="tl">' + ('└─' if last_flags and last_flags[-1] else '├─') + '</span>' if last_flags else '')
        rep = x in seen; rep2 = (not rep) and x in TREE_SEEN and (mchildren(x) or mcols(x))
        note_ = ' <span class=sub>↺ expanded above</span>' if rep and (mchildren(x) or mcols(x)) else (f' <span class=sub>↺ expanded in the {TREE_SEEN[x]} tree</span>' if rep2 else '')
        rows.append(f'<div class="tr">{prefix}<span class="tm">{mtag(x)} {esc(x)}</span>{note_}</div>')
        if rep or rep2: return
        seen.add(x); TREE_SEEN.setdefault(x, root_vis + ' / ' + m)
        bytab = collections.OrderedDict()
        for tb, o, k in mcols(x): bytab.setdefault(tb, []).append(o + ('*' if k == 'CALC_COLUMN' else ''))
        kids = [('m', k) for k in mchildren(x)] + [('c', (tb, ', '.join('[' + c + ']' for c in cs), 'G')) for tb, cs in bytab.items()]
        for i, (kind, k) in enumerate(kids):
            lf = last_flags + [i == len(kids) - 1]
            if kind == 'm': walk(k, depth + 1, lf)
            else:
                pre = ''.join('<span class="tl">' + ('&nbsp;&nbsp;' if f else '│&nbsp;') + '</span>' for f in lf[:-1]) + '<span class="tl">' + ('└─' if lf[-1] else '├─') + '</span>'
                rows.append(f'<div class="tr">{pre}<span class="tc"><b>{esc(k[0])}</b> {esc(k[1])}</span></div>')
    walk(m, 0, [])
    return rows
dx_e = [h2('E. Calculation dependencies', 'Actual dependency structure from INFO.CALCDEPENDENCY, read top-down: report visual → measure → measures it calls → table columns (grey). Columns are grouped per table (* = DAX calculated column, including columns of calculated tables). A measure expanded earlier is marked ↺ and not repeated. Read bottom-up for Base column → base measure → dependent measure → KPI → visual.')]
for v, m in [('V06', 'FC Loss Ratio'), ('V07', 'Premium vs Last Year %'), ('V08', 'Claims Cost Range'), ('V11', 'Chart Forecast'), ('V11', 'Chart Title'), ('V15', 'Alert Sort'), ('V15', 'Alert Issue')]:
    rows = tree_rows(v, m)
    dx_e.append(blk(f'<div class="treeh">{vtag(v)} {esc([x for x in V if x[0]==v][0][2])} <span class="sub">→</span> {mname(m)}</div>' + ''.join(rows), 'tree', 'data-split="rows"'))
dx_e.append(note('Trees are shown for one headline measure per visual group; every other measure\'s direct dependencies are on its card (fields 5 and 6).'))
section('s-f-dx-e', 'Forecast', 'dax', 'DAX formulas', dx_e)

# B-D cards
cards = [h2('B-D. Measure documentation cards', 'One card per measure in ID order: definition, exact DAX (as stored in the model, original line breaks and indentation kept, long lines wrap), explanation, references, filter context and the visuals that use it.')]
for m in order:
    mm = MEAS[m]; tech, biz, cond = E[m]
    fns, rm = filterctx(mm['expr'])
    cols_ = mcols(m); ch = mchildren(m); ub = sorted(USEDBY[m], key=lambda x: MID[x]); tbs = mtables(m)
    head = f'''<div class="mc" id="m-{MID[m]}"><div class="mch"><span class="mid">{MID[m]}</span><span class="mn">{esc(m)}</span><span class="mmeta">table <b>{esc(mm["table"])}</b> · format <b>{esc(mm["fmt"] or "none")}</b>{" · hidden" if mm["hidden"] else ""}{" · folder " + esc(mm["folder"]) if mm["folder"] else ""}</span></div>
<div class="mrow"><div class="ml">1-2 · Definition (model description)</div><div class="mv">{esc(mm["desc"]) if mm["desc"] else NA}</div></div>
<div class="ml">3 · Exact DAX formula</div><pre class="dax">{hl(mm["expr"].strip(chr(10)))}</pre></div>'''
    filt = ', '.join(code(f) for f in fns) or 'none (no filter or iterator functions)'
    if rm: filt += '<br><span class="sub">REMOVEFILTERS on:</span> ' + '; '.join(esc(x) for x in rm)
    body = f'''<div class="mc mc2" data-for="{MID[m]} {esc(m)}"><div class="contname">{MID[m]} {esc(m)} (continued)</div><div class="mgrid">
<div><div class="ml">4 · Calculation explanation (technical)</div><div class="mv">{esc(tech)}</div>
<div class="ml">Business interpretation</div><div class="mv">{esc(biz)}</div>
<div class="ml">8 · Conditions / exceptions</div><div class="mv">{esc(cond)}</div></div>
<div><div class="ml">5 · Referenced tables and columns</div><div class="mv">{"<br>".join(colref(tb, o) + (" <i class=sub>calc col</i>" if k == "CALC_COLUMN" else "") for tb, o, k in cols_) or ""}{"<br>".join("table " + code(t) for t in tbs)}{"" if cols_ or tbs else "none directly"}</div>
<div class="ml">6 · Dependent measures</div><div class="mv"><span class="sub">Calls:</span> {", ".join(mtag(x) + " " + esc(x) for x in ch) or "none"}<br><span class="sub">Called by:</span> {", ".join(mtag(x) + " " + esc(x) for x in ub) or "none (top level)"}</div>
<div class="ml">7 · Filter context (functions in the formula)</div><div class="mv">{filt}</div>
<div class="ml">9 · Visuals using this measure</div><div class="mv">{"Directly: " + " ".join(vtag(v) for v in sorted(VIS_DIRECT[m])) if VIS_DIRECT[m] else ""}{"<br>" if VIS_DIRECT[m] and set(VIS_OF[m]) - set(VIS_DIRECT[m]) else ""}{"Through other measures: " + " ".join(vtag(v) for v in sorted(set(VIS_OF[m]) - set(VIS_DIRECT[m]))) if set(VIS_OF[m]) - set(VIS_DIRECT[m]) else ""}</div></div></div></div>'''
    cards.append(blk(head, 'mhead', f'data-split="pre" data-keep-next="1"'))
    cards.append(blk(body, 'mbody'))
section('s-f-dx-b', 'Forecast', 'dax', 'DAX formulas', cards)

# ================================================================== GLOSSARY
gl = [('Measure', 'A DAX calculation evaluated in the current filter context; has no stored values.'), ('Calculated column', 'A DAX column computed row by row at refresh and stored in the table.'),
      ('Source column', 'A column loaded from the source file by Power Query.'), ('Filter context', 'The set of filters (slicers, visual, page, report, and DAX modifiers) a measure is evaluated under.'),
      ('CALCULATE / CALCULATETABLE', 'Evaluate an expression or table with changed filters.'), ('REMOVEFILTERS / ALL', 'Remove filters from a table or columns.'),
      ('KEEPFILTERS', 'Add a filter without overriding the existing one (intersection).'), ('TREATAS', 'Applies the values of a table as filters on unrelated columns: a virtual relationship.'),
      ('SELECTEDVALUE', 'Returns the single value in context, or a default when there is none or several.'), ('Disconnected table', 'A table with no relationships; read by measures (e.g. slicer parameter tables).'),
      ('P10 / P90', 'The 10th / 90th percentile: the bottom and top of the forecasting range.'), ('Loss ratio', 'Claims ÷ premium.'), ('Combined ratio', '(Claims + commission + admin) ÷ premium.'),
      ('Large claims spread', 'Large claims replaced by their average level over several years (LARGE_SPREAD), so one big claim does not dominate a year.'),
      ('Credibility (CRED_Z)', 'Weight 0-1 given to a segment\'s own experience versus its class average.'), ('Bookmark', 'Saved report state; here used by buttons to show or hide the panels.'),
      ('Deneb', 'Custom visual that renders a Vega / Vega-Lite specification over the visual\'s fields.'), ('Import', 'Storage mode in which data is copied into the model at refresh.'),
      ('*:1, 1:*, 1:1, *:*', 'Relationship cardinality: many-to-one, one-to-many, one-to-one, many-to-many.'), ('Single / Both', 'Cross-filter direction of a relationship.')]
qa = ['Visual coverage: all 37 visual containers on the page are accounted for: 26 numbered visuals + 2 background shapes + 3 groups + 6 navigation buttons grouped as V03.',
      f'Measure coverage: {len(order)} measures = closure of the {len(DIRECT)} measures bound to visuals (fields, reference labels, tooltips, error bars, subtitle), from INFO.CALCDEPENDENCY.',
      'DAX formulas are copied from the live model (INFO.MEASURES) without changes. The open Desktop model may contain changes not yet saved to the .pbix; the layout comes from the saved file (14:53).',
      'Relationships, cardinality and cross-filter direction are from INFO.RELATIONSHIPS; none were inferred from column names.',
      'Not available: column business descriptions where the model has none; screenshots of the two hidden panels; the Oracle tables behind each CSV (not stated in the model).']
section('gloss', None, None, 'Glossary and notes', [h2('Glossary'), blk(table(['Term', 'Meaning'], [[f'<b>{esc(a)}</b>', esc(b)] for a, b in gl], 'small', ['24%', '76%']), 'tblk', 'data-split="table"'),
        blk('<h3>Traceability and QA notes</h3><ul class="qa">' + ''.join(f'<li>{esc(x)}</li>' for x in qa) + '</ul>')])

cover = [blk(f'''<div class="cover">
<div class="cv-k">Power BI report · technical documentation</div>
<h1>DSS prediction</h1>
<div class="cv-s">Page-by-page breakdown: data sources, measures &amp; relationships, DAX formulas</div>
<div class="cv-stats">{''.join(f'<div><b>{n}</b><span>{t}</span></div>' for n, t in [(len(V), 'visuals documented'), (len(DIRECT), 'measures on visuals'), (len(order), 'measures in all chains'), (len(inv), 'source columns read'), (len(PAGE_TABLES), 'model tables'), (sum(1 for r in rel_used if r['page']), 'relevant relationships')])}</div>
<div class="cv-grid">
 <div><span>Scope of this version</span><b>Report page 1: Forecast</b><i>Test edition. The other {sum(1 for p in PAGES)-1} pages follow the same structure once the format is approved.</i></div>
 <div><span>Report file</span><b>DSS prediction.pbix</b><i>Desktop copy of Report Server item "/clean model", saved 6 Dec 2026 14:53</i></div>
 <div><span>Model metadata</span><b>Live model in Power BI Desktop</b><i>Read on 6 Dec 2026 through INFO.* DMV functions: {len(ld("tables"))} tables, {len(ld("measures"))} measures, {len(rels)} relationships</i></div>
 <div><span>Version</span><b>v0.1 · 6 Dec 2026</b><i>Prepared with Claude Code from the report layout and model metadata</i></div>
</div></div>''')]
SECTIONS.insert(0, dict(key='cover', page=None, view=None, title='Cover', blocks=cover))
# ------------------------------------------------------------------ write HTML
side = ''.join(f'<div class="sp{" act" if p["name"]=="Forecast" else ""}{" dim" if p["name"]!="Forecast" else ""}">' + (f'<a href="#s-f-ds">' if p['name'] == 'Forecast' else '<span>') + f'<i>{i+1}</i>{esc(p["name"])}' + ('</a>' if p['name'] == 'Forecast' else '</span>') + ('<em>hidden</em>' if p['hidden'] else '') + '</div>' for i, p in enumerate(PAGES))
sections_html = ''.join(f'<section data-key="{s["key"]}" data-page="{esc(s["page"] or "")}" data-view="{s["view"] or ""}" data-title="{esc(s["title"])}">' + ''.join(s['blocks']) + '</section>' for s in SECTIONS)
tpl = open(S + '/template.html', encoding='utf-8').read()
out = tpl.replace('/*SIDEBAR*/', side).replace('<!--SECTIONS-->', sections_html)
open(S + '/doc/index.html', 'w', encoding='utf-8').write(out)
print('ok', len(order), 'measures', len(V), 'visuals', len(inv), 'columns', 'funcs', len(FUNCS))
