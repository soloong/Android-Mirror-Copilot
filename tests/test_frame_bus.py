from concurrent.futures import ThreadPoolExecutor
import time
import unittest

from frame_bus import SnapshotBus
import parallel


class FrameBusTests(unittest.TestCase):
    def setUp(self):
        self.bus = SnapshotBus(lambda: 8)
        self.pool = ThreadPoolExecutor(6)
        self.addCleanup(self.pool.shutdown)
        self.addCleanup(self.bus.close)

    def submit(self, lane, **options):
        return self.pool.submit(self.bus.lanes[lane].read, None, time.monotonic()+3, **options)

    def test_out_of_order_and_lane_fifo(self):
        main = self.submit('screenshots', after_frame=5)
        first = self.bus.poll()
        color = self.submit('pixels', external={'op':'color'})
        second = self.bus.poll()
        focus = self.submit('pixels', external={'op':'focus'})
        aux = self.submit('secondary', external={'codec':'stream'})
        third = self.bus.poll()
        self.assertEqual([j['lane'] for j in (first,second,third)],['screenshots','pixels','secondary'])
        self.assertFalse(self.bus.complete(dict(id='unrelated')))
        self.assertTrue(self.bus.complete(dict(id=third['id'],source='aux')))
        self.assertEqual(aux.result(1)['source'],'aux')
        self.assertFalse(focus.done() or main.done())
        self.assertTrue(self.bus.complete(dict(id=second['id'])))
        self.assertEqual(color.result(1)['id'],second['id'])
        last = self.bus.poll()
        self.assertEqual(last['external']['op'],'focus')
        self.assertFalse(self.bus.complete(dict(id=second['id'])))
        for job in (last,first):
            self.assertTrue(self.bus.complete(dict(id=job['id'])))
        self.assertEqual(main.result(1)['id'],first['id'])
        self.assertEqual(focus.result(1)['id'],last['id'])
        self.assertFalse(any(q['pending'] for q in self.bus.stats().values()))

    def test_cancel_and_close(self):
        key='c3'*16
        def run():
            with parallel.request(None,dict(_task=key,_budget=2)):
                return self.bus.lanes['pixels'].read(None,time.monotonic()+2)
        old=self.pool.submit(run)
        stale=self.bus.poll()
        parallel.cancel(key)
        with self.assertRaisesRegex(ValueError,'已取消'):
            old.result(1)
        pending=[self.submit(lane) for lane in self.bus.lanes]
        self.assertEqual(len({self.bus.poll()['lane'] for _ in pending}),4)
        self.assertFalse(self.bus.complete(dict(id=stale['id'])))
        poll=self.pool.submit(self.bus.poll)
        self.bus.close()
        self.assertEqual(poll.result(1),{})
        for task in pending:
            with self.assertRaisesRegex(ValueError,'投屏已停止'):
                task.result(1)
