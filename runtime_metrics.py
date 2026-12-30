"""Parse bounded, read-only Android snapshots. Never reset device counters."""
from collections import Counter
import re
import time


def commands(package):
    # package has already passed diagnostics.package_name. Keep one ADB round trip.
    blocks = {
        'pid': f'p=$(pidof {package} | cut -d" " -f1); echo "$p"',
        'process': 'if [ -n "$p" ]; then grep -E "^(Threads|VmRSS):" /proc/$p/status; fi',
        'ticks': 'if [ -n "$p" ]; then cat /proc/$p/stat; getconf CLK_TCK; cut -d" " -f1 /proc/uptime; fi',
        'states': 'if [ -n "$p" ]; then ps -T -p "$p" -o TID,S | head -512; fi',
        'memory': 'if [ -n "$p" ]; then dumpsys meminfo "$p" | grep TOTAL; fi',
        'cpu': 'if [ -n "$p" ]; then dumpsys cpuinfo | grep -F " $p/" | head -1; fi',
        'activity': 'dumpsys activity activities | grep -E "mResumedActivity|topResumedActivity" | head -8',
        'window': 'dumpsys window | grep "mCurrentFocus=Window" | head -8',
        'services': f'dumpsys activity services {package} | grep -F "ServiceRecord{{" | head -40',
        'events': 'logcat -b events -v epoch -t 300 -s am_crash:I am_anr:I | tail -40',
        'gfx': 'if [ -n "$p" ]; then dumpsys gfxinfo "$p" framestats | head -c 262144; fi',
        'end': f'pidof {package} | cut -d" " -f1',
    }
    return '\n'.join(f'echo __mc_{key}__; {cmd}' for key, cmd in blocks.items())


def number(pattern, text, cast=int):
    hit = re.search(pattern, text)
    return cast(hit[1]) if hit else None


def graphics(text):
    # The first block is the process summary. Later blocks are per-window.
    result = dict(frames=number(r'Total frames rendered:\s*(\d+)', text),
                  jank=number(r'Janky frames:\s*(\d+)', text),
                  since_ns=number(r'Stats since:\s*(\d+)', text))
    durations = []
    fields = {}
    for line in text.splitlines():
        if line.startswith('Flags,'):
            fields = {name: i for i, name in enumerate(line.split(','))}
        elif line.startswith('0,') and fields:
            row = line.split(',')
            try:
                duration = int(row[fields['FrameCompleted']]) - int(row[fields['IntendedVsync']])
            except (KeyError, IndexError, ValueError):
                continue
            if 0 < duration < 60_000_000_000:
                durations.append(duration)
    if durations:
        durations.sort()
        result['recent_p95_ms'] = round(durations[(95*len(durations)-1)//100]/1e6, 2)
    return result


def parse(text, package, previous=None):
    parts = re.split(r'(?m)^__mc_([a-z]+)__\r?\n', text)
    data = dict(zip(parts[1::2], parts[2::2]))
    if 'end' not in data:
        raise ValueError('Incomplete ADB snapshot')
    pid = number(r'(?m)^(\d+)$', data['pid'])
    changed = pid != number(r'(?m)^(\d+)$', data['end'])
    pkg = re.escape(package)
    activity = re.search(r'\s('+pkg+r'/[\w.$]+)', data['activity'])
    services = sorted(set(re.findall(r'\s'+pkg+r'/([\w.$]+)', data['services'])))
    # Keep event identifiers only. Never include exception messages or log lines.
    events = re.findall(r'(?m)^\s*(\d+\.\d+)\s+[^\n]*?\b(am_crash|am_anr)\s*:\s*\[\d+,\d+,'
                        + pkg + r'(?::[\w.]+)?,', data['events'])
    sample = dict(at_ms=int(time.time()*1000), pid=pid, changed_during_sample=changed,
                  resumed=activity[1] if activity else None, services=services,
                  focused=bool(re.search(r'\s'+pkg+r'(?=[/}\s])', data['window'])) if data['window'].strip() else None,
                  recent_events=[dict(device_epoch=t, event=e) for t,e in events])
    if not pid or changed:
        return sample
    sample.update(pss_kb=number(r'\bTOTAL(?: PSS)?\s*:?\s+(\d+)', data['memory']),
                  rss_kb=number(r'VmRSS:\s*(\d+)', data['process']),
                  threads=number(r'Threads:\s*(\d+)', data['process']),
                  cpu_pct=number(r'([\d.]+)%\s+'+str(pid)+r'/', data['cpu'], float),
                  **graphics(data['gfx']))
    states = re.findall(r'(?m)^\s*(\d+)\s+([A-Z])', data.get('states',''))
    sample['thread_states'] = dict(Counter(state for _,state in states))
    sample['main_state'] = dict(states).get(str(pid))
    # /proc/PID/stat fields 14,15,22. The comm field may contain spaces or ')'.
    sample['cpu_source'] = 'dumpsys' if sample['cpu_pct'] is not None else None
    ticks = data.get('ticks','').splitlines()
    if len(ticks)==3:
        try:
            fields = ticks[0].rsplit(')',1)[1].split()
            sample.update(cpu_ticks=int(fields[11])+int(fields[12]), start_ticks=int(fields[19]),
                          hz=int(ticks[1]), uptime=float(ticks[2]))
        except (IndexError,ValueError):
            pass
    if previous and previous.get('pid')==pid and previous.get('start_ticks')!=sample.get('start_ticks'):
        return sample
    if previous and sample.get('hz',0)>0 and previous.get('pid')==pid and previous.get('hz')==sample['hz']:
        elapsed = sample['uptime']-previous['uptime']
        delta = sample['cpu_ticks']-previous['cpu_ticks']
        if elapsed>0 and delta>=0:
            sample.update(cpu_pct=round(100*delta/(elapsed*sample['hz']),2),cpu_source='process_ticks')
    if not previous or previous.get('pid') != pid or previous.get('since_ns') != sample['since_ns']:
        return sample
    if any(row.get(k) is None for row in (previous, sample) for k in ('frames','jank','since_ns')):
        return sample
    count = sample['frames'] - previous['frames']
    jank = sample['jank'] - previous['jank']
    elapsed = sample['at_ms'] - previous['at_ms']
    if elapsed > 0 and 0 <= jank <= count:
        sample.update(frame_delta=count, jank_delta=jank, fps=round(1000*count/elapsed, 2),
                      jank_pct=round(100*jank/count, 2) if count else None)
    return sample
