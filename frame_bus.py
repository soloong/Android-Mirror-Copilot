"""Session-local frame requests. Images stay in the renderer until requested."""
import secrets
import threading
import time

import parallel


class FrameQueue:
    """Bounded FIFO. Only share equivalent samples from the same live stream."""
    def __init__(self, label="OCR", frame_number=None, condition=None):
        self.label = label
        self.condition = condition if condition is not None else threading.Condition()
        self.jobs = []
        self.closed = False
        self.frame_number = frame_number
        self.merged = 0

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify_all()

    def active(self, ident):
        with self.condition:
            return bool(not self.closed and self.jobs and self.jobs[0]['job']['id']==ident)

    def stats(self):
        with self.condition:
            return dict(pending=len(self.jobs), merged=self.merged)

    def _take(self):
        # Caller holds the queue condition. Never dispatch a second job in
        # this lane until the previous result arrives or its last waiter leaves.
        if self.closed or not self.jobs or self.jobs[0]['sent']:
            return None
        item = self.jobs[0]
        item['sent'] = True
        return item['job']

    def poll(self):
        with self.condition:
            job = self.condition.wait_for(lambda: self.closed or self._take(), 4)
            return job if isinstance(job, dict) else {}

    def complete(self, event):
        with self.condition:
            if self.closed or not self.jobs or event.get('id') != self.jobs[0]['job']['id']:
                return False
            self.jobs.pop(0)['result'] = event
            self.condition.notify_all()
            return True

    def read(self, box, deadline, after=0, engine="auto", after_frame=0, external=None):
        with self.condition:
            parallel.checkpoint()
            if self.closed:
                raise ValueError('投屏已停止')
            key = None
            if self.frame_number and external is None and not after and not after_frame:
                key = (self.frame_number(),engine,tuple(box or ()))
            item = next((j for j in self.jobs if key and key==j['key']
                         and j['deadline'] >= deadline-.05),None)
            if item:
                self.merged += 1
            else:
                if len(self.jobs)>=16:
                    raise ValueError(f'{self.label} 队列已满')
                job = dict(id=secrets.token_hex(12),box=box,after=after,after_frame=after_frame,
                           engine=engine,expires=int((time.time()+deadline-time.monotonic())*1000))
                if external is not None:
                    job['external'] = external
                item = dict(job=job,key=key,deadline=deadline,sent=False,waiters=0,result=None)
                self.jobs.append(item)
                self.condition.notify_all()
            item['waiters'] += 1
            try:
                while not self.closed and item['result'] is None:
                    parallel.checkpoint()
                    remaining = deadline-time.monotonic()
                    if remaining<=0:
                        break
                    self.condition.wait(min(.05,remaining))
                parallel.checkpoint()
                if self.closed:
                    raise ValueError('投屏已停止')
                event = item['result']
                if not event or event.get('expired'):
                    raise TimeoutError(f'投屏未及时返回 {self.label} 结果，请确认窗口可见且已显示画面')
                if event.get('error'):
                    raise ValueError(str(event['error']))
                return event.copy()
            finally:
                item['waiters'] -= 1
                if not item['waiters'] and item in self.jobs:
                    self.jobs.remove(item)
                    self.condition.notify_all()


class SnapshotBus:
    """Multiplex independent bounded FIFOs over one browser long poll."""
    def __init__(self, frame_number):
        self.condition = threading.Condition()
        self.lanes = {
            'screenshots': FrameQueue('截图', frame_number, self.condition),
            'pixels': FrameQueue('像素识别', condition=self.condition),
            'timeline': FrameQueue('变化历史', condition=self.condition),
            'secondary': FrameQueue('副屏', condition=self.condition),
        }
        self.order = tuple(self.lanes)
        self.cursor = 0
        self.closed = False

    def _take(self):
        if self.closed:
            return True
        for offset in range(len(self.order)):
            index = (self.cursor + offset) % len(self.order)
            name = self.order[index]
            job = self.lanes[name]._take()
            if job:
                self.cursor = (index + 1) % len(self.order)
                return dict(job, lane=name)
        return None

    def poll(self):
        with self.condition:
            job = self.condition.wait_for(self._take, 4)
            return job if isinstance(job, dict) else {}

    def complete(self, event):
        # A cancelled request cannot consume another lane's response.
        with self.condition:
            return any(queue.complete(event) for queue in self.lanes.values())

    def close(self):
        with self.condition:
            self.closed = True
            for queue in self.lanes.values():
                queue.close()

    def stats(self):
        with self.condition:
            return {name:queue.stats() for name,queue in self.lanes.items()}
