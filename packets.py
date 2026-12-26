"""Reusable wire buffer. Consume each packet before asking for the next."""
import ctypes
import mmap
from pathlib import Path
import struct
import sys
from diagnostics import epoch_ms


def native_reader():
    if sys.platform != 'darwin':
        return None
    lib=Path(__file__).with_name('packet.dylib')
    if not lib.exists():
        return None
    fn=ctypes.CDLL(str(lib)).copilot_packet
    fn.argtypes=[ctypes.c_int,ctypes.c_void_p,ctypes.c_uint32]
    fn.restype=ctypes.c_int
    return fn


NATIVE=native_reader()


def fill(sock, view):
    while view:
        n=sock.recv_into(view)
        if not n:
            raise ConnectionError('设备视频连接已关闭')
        view=view[n:]


def packets(video,limit,reader=NATIVE):
    if not 0<limit<=16*1024*1024:
        raise ValueError('无效视频包上限')
    # Keep the descriptor alive until recv returns. Session.shutdown wakes it.
    with video.dup() as sock:
        # Reserve the packet limit but commit only pages actually received.
        buf=mmap.mmap(-1,20+limit)
        view=memoryview(buf)
        ptr=ctypes.c_char.from_buffer(buf)
        while True:
            if reader:
                end=reader(sock.fileno(),ctypes.byref(ptr),len(buf))
                if end==-1:
                    raise ConnectionError('设备视频连接已关闭')
                if end<21:
                    raise ValueError('无效视频包长度')
            else:
                fill(sock,view[:12])
                size=struct.unpack_from('>I',buf,8)[0]
                if not 0<size<=limit:
                    raise ValueError('无效视频包长度')
                end=20+size
                fill(sock,view[20:end])
            received=epoch_ms()
            struct.pack_into('>Q',buf,12,received)
            yield view[:end],received
