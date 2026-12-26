"""Self-contained, metadata-only HTML report. No external files or scripts."""
import json
from html import escape

CSS = r"""
* { box-sizing: border-box; }
:root { color-scheme: dark; --background: #0a1119; --panel: #0f1923; --panel2: #0b1520; --line: #344d59; --text: #edf4f5; --muted: #bbcbd1; --blue: #a4d6e0; --accent: #a4d6e0; --green:#77dabb; --amber: #e8bc83; --red:#ff9eac; --mono:ui-monospace, SFMono-Regular, Consolas, monospace; }
body { margin:0; color:var(--text); background:var(--background); font:14px/1.5 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }
.top { min-height:70px; border-bottom:1px solid var(--line); padding:0 clamp(16px,5vw,68px); display:flex; align-items:center; justify-content:space-between; gap:16px; background:#0b111c; }
.brand { display:flex; align-items:center; gap:12px; font-size:17px; font-weight:750; letter-spacing:-.3px; white-space:nowrap; }
.logo { width:32px; height:32px; background:#162b43; border:1px solid #335d8f; border-radius:8px; display:grid; place-items:center; color:var(--blue); font-size:17px; }
.badge { display:inline-flex; align-items:center; gap:7px; color:var(--green); border:1px solid #2e584e; background:#122820; border-radius:4px; padding:5px 9px; font:10px/1.5 var(--mono); letter-spacing:.55px; white-space:nowrap; }
.dot { width:6px; height:6px; background:currentColor; border-radius:50%; display:inline-block; flex:none; }
main { width:min(1220px,100%); margin:auto; padding:42px 28px 46px; }
.kicker { font:11px/1.5 var(--mono); letter-spacing:1.9px; color:var(--blue); text-transform:uppercase; display:flex; align-items:center; gap:10px; }
.kicker:before { content:""; width:24px; height:1px; background:var(--accent); }
h1 { margin:10px 0 7px; font-size:clamp(34px,4.2vw,53px); font-weight:690; letter-spacing:-2px; line-height:1.06; }
.subtitle { max-width:790px; margin:0; color:var(--muted); font-size:15px; line-height:1.6; }
.stats { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; margin:28px 0 19px; }
.stat { min-height:105px; border:1px solid var(--line); background:var(--panel); padding:18px 17px; border-radius:9px; }
.stat-label { color:var(--muted); font-size:12px; display:flex; align-items:center; gap:7px; }
.stat-value { font-size:33px; font-weight:660; letter-spacing:-1.6px; line-height:1.16; margin:8px 0 0; font-variant-numeric:tabular-nums; white-space:nowrap; }
.stat-value small { font-size:13px; font-weight:500; color:var(--muted); letter-spacing:0; }
.status { display:flex; align-items:flex-start; gap:14px; padding:17px 18px; border:1px solid var(--line); border-left:3px solid var(--accent); background:#111d2e; border-radius:7px; margin-bottom:25px; }
.status-symbol { width:26px; height:26px; background:#1b324c; color:var(--blue); border-radius:50%; display:grid; place-items:center; font-weight:700; flex:none; }
.status h2 { font-size:13px; margin:0 0 4px; font-weight:700; }
.status p { margin:0; color:var(--muted); font-size:12.5px; }
.card { border:1px solid var(--line); border-radius:9px; background:var(--panel2); overflow:hidden; }
.card-head { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px 18px; padding:15px 19px; border-bottom:1px solid var(--line); }
.card-head h2 { font-size:17px; letter-spacing:-.3px; margin:0; }
.card-head p { font:11px/1.5 var(--mono); color:var(--muted); margin:0; }
.filterbar { display:flex; flex-wrap:wrap; align-items:center; gap:7px; padding:12px 19px; border-bottom:1px solid var(--line); }
.filterbar .filter-caption { margin-right:4px; color:var(--muted); font:11px/1.5 var(--mono); letter-spacing:.6px; text-transform:uppercase; }
.filter { position:absolute; opacity:0; width:1px; height:1px; overflow:hidden; }
.filterbar label { cursor:pointer; padding:5px 11px; border:1px solid transparent; border-radius:5px; color:var(--muted); font-size:12px; }
.filter:focus-visible ~ .filterbar label { outline-offset:3px; }
#all:checked ~ .filterbar label[for="all"], #f1:checked ~ .filterbar label[for="f1"], #f2:checked ~ .filterbar label[for="f2"], #f3:checked ~ .filterbar label[for="f3"] { color:var(--blue); background:#162a42; border-color:#305278; }
#all:focus-visible ~ .filterbar label[for="all"], #f1:focus-visible ~ .filterbar label[for="f1"], #f2:focus-visible ~ .filterbar label[for="f2"], #f3:focus-visible ~ .filterbar label[for="f3"] { outline:2px solid #b2d8ff; }
#f1:checked ~ .list .row:not(.f1), #f2:checked ~ .list .row:not(.f2), #f3:checked ~ .list .row:not(.f3) { display:none; }
.empty-filter { display:none; padding:17px 19px; color:var(--muted); }
#f1:checked ~ .list:not(:has(.row.f1)) .empty-filter, #f2:checked ~ .list:not(:has(.row.f2)) .empty-filter, #f3:checked ~ .list:not(:has(.row.f3)) .empty-filter { display:block; }
.tablehead,.row { display:grid; grid-template-columns:var(--cols); align-items:center; gap:12px; padding:12px 19px; }
.tablehead { color:var(--muted); border-bottom:1px solid var(--line); font:10px/1.5 var(--mono); text-transform:uppercase; letter-spacing:.6px; }
.row { min-height:61px; border-bottom:1px solid #202b3c; }
.row:last-child { border-bottom:none; }
.row:hover { background:#151f2e; }
.cell-title { color:var(--text); font-weight:620; overflow-wrap:anywhere; }
.cell-sub { color:var(--muted); font:11px/1.4 var(--mono); overflow-wrap:anywhere; margin-top:3px; }
.cell { min-width:0; overflow-wrap:anywhere; }
.chip { align-self:center; justify-self:start; display:inline-flex; align-items:center; gap:5px; border-radius:4px; padding:4px 8px; font:10px/1.3 var(--mono); text-transform:uppercase; letter-spacing:.35px; white-space:nowrap; border:1px solid; }
.good { color:var(--green); } .warn { color:var(--amber); } .danger { color:var(--red); } .info { color:var(--blue); } .muted { color:var(--muted); }
.chip.good { background:#142923; border-color:#285c4d; } .chip.warn { background:#352b1e; border-color:#5a4729; } .chip.danger { background:#351f2a; border-color:#633546; } .chip.info { background:#15283e; border-color:#315476; }
.foot { color:var(--muted); margin-top:17px; padding:0 2px; font-size:11.5px; display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px 20px; }
.foot strong { color:var(--blue); letter-spacing:.3px; font-weight:650; }
@media (max-width:680px) { .top{padding:0 14px;min-height:60px;} main{padding:24px 12px 24px;} h1{letter-spacing:-1.2px;} .subtitle{font-size:13px;} .stats{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;margin:20px 0 14px;} .stat{min-height:91px;padding:12px;} .stat-value{font-size:28px;} .status{gap:10px;padding:12px;margin-bottom:16px;} .tablehead{display:none;} .card-head,.filterbar{padding:12px;} .row{grid-template-columns:1fr 1fr;padding:12px;gap:8px 12px;} .row strong,.cell-title,.cell-sub{font-size:13px;} .row .identity{grid-column:span 2;} .row .secondary{font-size:11px;} .row .chip{align-self:start;} .row .mobile-label:before{content:attr(data-label) ": "; color:var(--muted); font:10px/1.2 var(--mono); text-transform:uppercase;} .badge{font-size:9px;} }
@media print { :root{color-scheme:light;--text: #edf4f5;--muted: #bbcbd1;--line: #344d59;--panel: #0f1923;--panel2:white;--background:white;--blue: #a4d6e0;} .top{background:white;} .filterbar,.filter{display:none;} .row{display:grid!important;break-inside:avoid;} .status{background:#e8f0fa;} }


/* ONCILLA / Night Lab */
@media screen {
  html { isolation: isolate; background: #0a1119; }
  body { background: transparent; }
  header.top, header:not(.hero), .top {
    background: rgba(9, 17, 26, .91);
    border-color: #344d59;
  }
  h1 { color: #edf4f5; font-weight: 780; letter-spacing: -.045em; }
  .eyebrow, .kicker { color: #a4d6e0; }
  :focus-visible { outline: 2px solid #d5faff; outline-offset: 3px; }
}

@media screen {
  html { background: linear-gradient(135deg, #0a1119 30%, #112530) fixed; }
}
"""


def e(value):
    return escape(str(value), quote=True)


def stat(label, value, tone=""):
    return f'<div class="stat"><div class="stat-label"><span class="dot {tone}"></span>{e(label)}</div><div class="stat-value {tone}">{e(value)}</div></div>'


def document(name, symbol, content):
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{e(name)} | Local report</title><style>{CSS}</style></head><body>
<header class="top"><div class="brand"><span class="logo" aria-hidden="true">{symbol}</span>{e(name)}</div>
<span class="badge"><span class="dot"></span> OFFLINE REPORT</span></header>
<main>{content}</main></body></html>\n'''


def html_report(result):
    """Render only the public, bounded change records; do not query or open any DB."""
    summary = result['summary']
    counts = [summary['breaking'], summary['review'], summary['info']]
    rows = []
    levels = {'breaking': ('danger', 'f1'), 'review': ('warn', 'f2'), 'info': ('info', 'f3')}
    for item in result['changes']:
        tone, group = levels[item['level']]
        # Control characters and bidi controls are made visible, so identifiers cannot
        # obscure neighboring labels or fake multi-line report entries.
        def identifier(value):
            return json.dumps(value, ensure_ascii=True)[1:-1]
        obj = identifier(item['object'])
        member = identifier(item['member']) if 'member' in item else '—'
        field = identifier(item['field']) if 'field' in item else '—'
        code = item['code'].replace('_', ' ')
        rows.append(
            f'<div role="row" class="row {group}">'
            f'<div role="cell" class="cell identity"><div class="cell-title">{e(obj)}</div>'
            f'<div class="cell-sub">{e(code)}</div></div>'
            f'<div role="cell" class="chip {tone}"><span class="dot"></span>{e(item["level"])}</div>'
            f'<div role="cell" class="cell mobile-label secondary" data-label="Member">{e(member)}</div>'
            f'<div role="cell" class="cell mobile-label secondary muted" data-label="Field">{e(field)}</div></div>'
        )
    empty = '<div class="row"><div class="cell identity">No differences found.</div></div>' if not rows else ''
    stats = (stat('Total changes', sum(counts)) + stat('Potential breakage', counts[0], 'danger') +
             stat('Needs review', counts[1], 'warn') + stat('Informational', counts[2], 'info'))
    status = {'breaking': 'Potential compatibility breakage detected', 'review': 'Changes need review',
              'info': 'Informational changes detected', 'same': 'No differences found'}[result['result']]
    body = f'''<div class="kicker">Read-only comparison / SQLite schema metadata</div>
<h1>Schema change report</h1><p class="subtitle">See which database structures changed between the two supplied snapshots. Review impact without reading user records or generating migration SQL.</p>
<section class="stats" aria-label="Change summary">{stats}</section>
<section class="status" aria-label="Result"><span class="status-symbol" aria-hidden="true">i</span><div><h2>{status}</h2><p>{e(result['scope'])}</p></div></section>
<section class="card" style="--cols: minmax(0,2fr) minmax(0,1.05fr) minmax(0,1fr) minmax(0,1fr)"><div class="card-head"><h2>Detected changes</h2><p>RESULT: {e(result['result'].upper())}</p></div>
<input class="filter" type="radio" name="filter" id="all" checked><input class="filter" type="radio" name="filter" id="f1"><input class="filter" type="radio" name="filter" id="f2"><input class="filter" type="radio" name="filter" id="f3">
<div class="filterbar" role="group" aria-label="Filter by severity"><span class="filter-caption">Show</span><label for="all">All {sum(counts)}</label><label for="f1">Breaking {counts[0]}</label><label for="f2">Review {counts[1]}</label><label for="f3">Info {counts[2]}</label></div>
<div role="table" aria-label="Schema changes" class="list"><div role="row" class="tablehead"><span role="columnheader">Object / change</span><span role="columnheader">Severity</span><span role="columnheader">Member</span><span role="columnheader">Field</span></div>{''.join(rows)}{empty}<p class="empty-filter">No changes match this filter.</p></div></section>
<footer class="foot"><span>No row values, raw SQL or absolute database paths · object names can still be sensitive</span><strong>ONCILLA / SCHEMADELTA</strong></footer>'''
    return document('SchemaDelta', '▥', body).encode('ascii', 'xmlcharrefreplace').decode('ascii')
