"""Same-user cross-process device exclusion. The OS releases locks on exit."""
from hashlib import sha256
import os
from pathlib import Path

LOCK_DIR = Path.home()/'.android-web-mirror'/'device-locks'


def lock_file(path, shared=False):
    stream = path.open('a+b')
    try:
        if os.name == 'nt':
            import msvcrt
            # One slot per known device. Unknown transports need all slots.
            for slot in range(64 if shared else 1):
                stream.seek(slot)
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1 if shared else 64)
                    break
                except OSError:
                    if not shared or slot == 63:
                        raise
        else:
            import fcntl
            mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
            fcntl.flock(stream, mode | fcntl.LOCK_NB)
        return stream
    except OSError as exc:
        stream.close()
        raise ValueError('其他实例正在使用该设备，或无法确认设备身份，请关闭原连接后重试') from exc


class DeviceLease:
    def __init__(self):
        self.handles = []
        self.key = None

    def acquire(self, serial, identity):
        key = (serial, identity)
        if key == self.key:
            return
        if self.key and not identity and not self.key[1]:
            # The exclusive gate already covers every unknown transport.
            self.key = key
            return
        if self.key and (not identity or not self.key[1]):
            raise ValueError('无法确认设备身份，请先在下拉框中释放原设备')
        LOCK_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.key and identity == self.key[1]:
            self.key = key
            return
        gate = lock_file(LOCK_DIR/'transport.lock', shared=bool(identity))
        try:
            digest = sha256((identity or serial).encode()).hexdigest()
            device = lock_file(LOCK_DIR/(digest+'.lock'))
        except Exception:
            gate.close()
            raise
        self.release()
        self.key = key
        self.handles = [gate, device]

    def release(self):
        for handle in reversed(self.handles):
            handle.close()
        self.handles.clear()
        self.key = None
