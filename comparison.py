"""Compact, portable measurements. Never execute or render an imported report."""
import math
import statistics

# Tolerances are absolute KiB / counts / percentage points and relative fractions.
LIMITS = {'pss_kb':(8192,.10), 'rss_kb':(8192,.10), 'threads':(4,.15),
          'cpu_pct':(10,.25), 'jank_pct':(5,.20)}


def baseline(data):
    run = data['regression']
    rows = data['samples']
    metrics = {}
    for key in ('pss_kb','rss_kb','threads','cpu_pct'):
        values = [r[key] for r in rows if r.get(key) is not None and
                  (key!='cpu_pct' or r.get('cpu_source')=='process_ticks')]
        if len(values)>=3:
            metrics[key] = round(statistics.median(values),2)
    frames = sum(r.get('frame_delta',0) for r in rows)
    if frames>=30:
        metrics['jank_pct'] = round(100*sum(r.get('jank_delta',0) for r in rows)/frames,2)
    return dict(package=data['package'],case_id=run['case_id'],build=data.get('build',{}),
                state=data['state'], assertions=run['assertions'], metrics=metrics)


def validate(value):
    if not isinstance(value,dict) or set(value)!={'package','case_id','build','state','assertions','metrics'}:
        raise ValueError('Use the baseline field of a regression report')
    build = value['build']
    if not isinstance(build,dict) or set(build)!={'device','version_code','version_name'}:
        raise ValueError('Missing device or version')
    if any(not isinstance(s,str) or not 0<len(s)<=128 for s in [*build.values(),value['case_id']]):
        raise ValueError('Invalid build metadata')
    if (not isinstance(value['package'],str) or not 1<=len(value['package'])<=255 or
            value['state'] not in ('completed','failed') or type(value['assertions']) is not int):
        raise ValueError('A completed or failed run is required')
    metrics = value['metrics']
    if not isinstance(metrics,dict) or metrics.keys()-LIMITS.keys() or any(
            type(v) not in (int,float) or not 0<=v<1e12 or not math.isfinite(v) for v in metrics.values()):
        raise ValueError('Invalid baseline metrics')
    return value


def compare(base, current):
    validate(base)
    validate(current)
    if (current['package']!=base['package'] or current['case_id']!=base['case_id']
            or current['build']['device']!=base['build']['device']):
        raise ValueError('Package, case, rounds and device model / SDK must match')
    changes, regressions = {}, []
    if base['state']==current['state']=='completed':
        for key,(floor,ratio) in LIMITS.items():
            a,b = base['metrics'].get(key),current['metrics'].get(key)
            if a is None or b is None:
                continue
            threshold = max(floor,a*ratio)
            changes[key] = dict(before=a,after=b,delta=round(b-a,2),limit=round(threshold,2))
            if b-a>threshold:
                regressions.append(key)
    if current['state']=='failed':
        verdict = 'failed'
    elif regressions:
        verdict = 'regression'
    elif base['state']=='failed':
        verdict = 'recovered' if current['assertions'] else 'unverified'
    elif not changes:
        verdict = 'insufficient_data'
    else:
        verdict = 'within_limits'
    return dict(before=base['build'],after=current['build'],verdict=verdict,
                changes=changes,regressions=regressions,unavailable=sorted(set(LIMITS)-changes.keys()))


def series(values):
    if not isinstance(values,list) or not 2<=len(values)<=8:
        raise ValueError('Provide 2–8 baseline objects, reference first')
    return dict(comparisons=[compare(values[0],v) for v in values[1:]])


def finish(data, reference):
    run = data['regression']
    if data['state']!='completed':
        verdict = data['state']
    elif not run['assertions']:
        verdict = 'unverified'
    else:
        verdict = 'passed'
    current = baseline(data)
    data['baseline'] = current
    if reference and data['state'] in ('completed','failed') and current['build']:
        diff = compare(reference,current)
        data['comparison'] = diff
        if diff['verdict'] in ('regression','insufficient_data') and verdict=='passed':
            verdict = diff['verdict']
    run['verdict'] = verdict
    run['next_action'] = {
        'failed':'Inspect failing step and incidents. Restore start state before an approved rerun.',
        'regression':'Investigate flagged metrics and rerun the identical case after a fix.',
        'insufficient_data':'Collect a longer comparable run.',
        'unverified':'Add an explicit expected result to verify application behavior.',
        'passed':'Review any unavailable metrics before accepting the build.',
        'stopped':'Check sent count before resuming.'
    }.get(verdict,'Review the run.')
