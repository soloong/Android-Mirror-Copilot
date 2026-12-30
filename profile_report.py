"""Offline HTML, no scripts, external requests or raw ADB output."""
import html
import json

METRICS = ('cpu_pct', 'pss_kb', 'rss_kb', 'threads', 'fps', 'jank_pct', 'recent_p95_ms')


def summary(rows):
    results = {}
    for key in METRICS:
        values = [row[key] for row in rows if row.get(key) is not None]
        if values:
            results[key] = dict(min=min(values), max=max(values), last=values[-1],
                                delta=round(values[-1]-values[0], 2), count=len(values))
    return results


def chart(rows, key, stats):
    low, high = stats['min'], stats['max']
    start = rows[0]['at_ms']
    span = max(1, rows[-1]['at_ms'] - start)
    points = []
    last = None
    for row in rows:
        value = row.get(key)
        if value is None:
            last = None
            continue
        x = round(6 + (row['at_ms']-start)*588/span, 1)
        y = round(94 - 88*(value-low)/(high-low), 1) if high != low else 50
        if last and row['pid'] == last[2] and row.get('start_ticks') == last[3]:
            points.append(f'<line x1="{last[0]}" y1="{last[1]}" x2="{x}" y2="{y}"/>')
        points.append(f'<circle cx="{x}" cy="{y}" r="3"/>')
        last = x, y, row['pid'], row.get('start_ticks')
    return (f'<section><b>{key}</b> · {low} – {high} · Δ {stats["delta"]}'
            '<svg viewBox="0 0 600 100" stroke="#14786a" stroke-width="2" fill="#14786a">'
            + ''.join(points) + '</svg></section>')


def table(headers, rows):
    head = ''.join(f'<th>{name}</th>' for name in headers)
    body = []
    for row in rows:
        cells = ''.join('<td>'+html.escape(str(v) if v is not None else '—')+'</td>' for v in row)
        body.append('<tr>'+cells+'</tr>')
    return f'<div><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def render(report):
    rows = report['samples']
    title = html.escape(report['package'])
    charts = ''.join(chart(rows, k, stats) for k, stats in report['summary'].items())
    trace = report.get('trace', {})
    labels = {'Running':'On CPU','R':'Runnable','R+':'Preempted','S':'Sleeping',
              'D':'Uninterruptible wait','I':'Idle'}
    states = [(s['pid'],labels.get(s['state'],s['state']),s['spans'],s['total_ms'],s['longest_ms'])
              for s in trace.get('main_thread',[])]
    timing = table(['PID','Main thread','Spans','Total (ms)','Longest (ms)'],states) if states else ''
    start = report.get('started_ms',0)
    alerts = {a['sample']: ', '.join(a['reasons']) for a in report['incidents']}
    timeline = [(s['at_ms']-start, s['pid'], s.get('resumed'), s.get('fps'), s.get('jank_delta'),
                 alerts.get(i,'')) for i,s in enumerate(rows,1)]
    for op in report.get('operations',[]):
        timeline.append((op['received_ms']-start,None,op['kind'],None,None,op['status']))
    timeline.sort(key=lambda row:row[0])
    events = table(['+ ms','PID','Activity / operation','FPS','Janky frames','Event'],timeline)
    replay = ''
    if 'regression' in report:
        run = report['regression']
        replay = '<h2>Regression · '+html.escape(run['verdict'])+'</h2>'
        replay += '<p>'+html.escape(run['title'])+' · '+str(run['completed_rounds'])+' / '+str(run['rounds'])+' · '+html.escape(run['next_action'])+'</p>'
        replay += '<p>'+html.escape(report.get('error',''))+'</p>'
        diff = report.get('comparison')
        if diff:
            replay += '<h3>'+html.escape(diff['before']['version_name'])+' → '+html.escape(diff['after']['version_name'])+' · '+html.escape(diff['verdict'])+'</h3>'
            replay += table(['Metric','Before','After','Delta','Limit'],[(k,v['before'],v['after'],v['delta'],v['limit']) for k,v in diff['changes'].items()])
    details = html.escape(json.dumps(report, indent=2, ensure_ascii=False))
    return f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Mirror Copilot · {title}</title>
<style>body{{font:16px system-ui;color:#182e42;background:#f1f5fa;margin:4% auto;width:92%;max-width:1080px}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:14px}}
section,pre,div{{padding:16px;background:white;border-radius:12px}}svg{{display:block;width:100%}}
div{{overflow:auto}}table{{width:100%;border-collapse:collapse;text-align:left;font-size:14px}}
td,th{{padding:10px;border-bottom:1px solid #e6eef2}}th{{color:#126759}}summary{{cursor:pointer;padding:20px 0}}
pre,h1{{white-space:pre-wrap;overflow-wrap:anywhere}}</style>
Mirror Copilot · {html.escape(report['state'])} · {len(rows)} samples · {len(alerts)} flagged intervals
<h1>{title}</h1>{replay}<main>{charts}</main>
<p>HWUI FPS includes idle time. Jank uses frame counter deltas. P95 covers recent frame history.
CPU uses process ticks when available (100% per core), otherwise Android's accounting window.
A dash means data was unavailable.</p>
<h2>Perfetto · {html.escape(trace.get('analysis','off'))}</h2>{timing}
<p>Only complete thread states in the captured buffer are counted. Sleeping can be normal.</p>
<h2>Timeline</h2>{events}
<details><summary>Raw measurements</summary><pre>{details}</pre></details>"""
