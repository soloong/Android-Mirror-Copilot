"""Offline lifecycle stress. Never connects to a device."""
import argparse
import gc
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import tracemalloc

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import device_lease
import server


def run(seconds):
    workers = threading.active_count()
    root = server.App('unused','unused')
    for _ in range(3):
        root.open_window()
    windows = list(root.windows.values())
    start = time.monotonic()
    tracemalloc.start()
    cycles = 0
    baseline = None
    try:
        while time.monotonic()-start < seconds or baseline is None:
            for index, app in enumerate(windows):
                serial = 'fixture-'+str(index)
                app.bind_device(serial,serial)
                session = app.session = server.Session(app,serial)
                diag = app.diagnostics
                owner = diag.ownership(dict(mode='test',client_id='fixture_1',owner_revision=diag.owner['revision']))
                app.grants.update(dict(client_id='fixture_1',owner_revision=owner['revision'],
                                       serial=serial,session=session.id,capability='shell',enabled=True))
                session.close()
                app.session = None
                app.release_selection()
                if app.lease.handles or app.grants.snapshot() or len(diag.records)>1500:
                    raise RuntimeError('Leaked session state')
            cycles += 1
            if cycles == 800:
                gc.collect()
                baseline = tracemalloc.get_traced_memory()[0]
        gc.collect()
        current,peak = tracemalloc.get_traced_memory()
    finally:
        for app in windows:
            app.shutdown()
        tracemalloc.stop()
    until = time.monotonic()+3
    while threading.active_count()>workers and time.monotonic()<until:
        time.sleep(.05)
    print(json.dumps(dict(seconds=round(time.monotonic()-start,2),sessions=cycles*4,
                          heap_growth=current-baseline,peak_bytes=peak,workers_left=threading.active_count()-workers)))
    if current-baseline>8*1024**2 or threading.active_count()>workers:
        raise SystemExit('Resource budget exceeded')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--seconds',type=int,default=10)
    with tempfile.TemporaryDirectory() as directory:
        device_lease.LOCK_DIR=Path(directory)
        run(parser.parse_args().seconds)
