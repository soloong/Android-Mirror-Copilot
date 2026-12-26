import socket
import struct
import unittest
from packets import packets,NATIVE


class PacketTests(unittest.TestCase):
    def test_frames_and_eof(self):
        for reader in ((NATIVE,None) if NATIVE else (None,)):
            left,right=socket.socketpair()
            with left,right:
                frames=[struct.pack('>QI',flag,4)+b'abcd' for flag in (2**63,2**62,124)]
                left.sendall(b''.join(frames)+b'abc')
                left.shutdown(socket.SHUT_WR)
                stream=packets(right,4,reader)
                for frame in frames:
                    data,received=next(stream)
                    self.assertEqual(bytes(data),frame[:12]+struct.pack('>Q',received)+frame[12:])
                with self.assertRaises(ConnectionError):
                    next(stream)

    def test_invalid_lengths(self):
        for reader in ((NATIVE,None) if NATIVE else (None,)):
            for size in (0,5,0xffffffff):
                left,right=socket.socketpair()
                with left,right:
                    left.sendall(struct.pack('>QI',8,size))
                    with self.assertRaises(ValueError):
                        next(packets(right,4,reader))
