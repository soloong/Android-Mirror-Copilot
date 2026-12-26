"""Lossless MP4 muxing for the existing scrcpy Annex B stream (no audio or B frames)."""
import os
from pathlib import Path
import re
import secrets
import struct
import threading
import time


def u32(*values):
    return struct.pack('>%dI' % len(values), *values)


def atom(kind, data):
    return u32(len(data) + 8) + kind.encode('ascii') + data


def nals(data):
    return [n for n in re.split(b'\\x00\\x00+\\x01', data) if n]


def movie(width, height, config, samples):
    # One continuous chunk. Presentation timestamps are in microseconds.
    sps, pps = config
    avcc = b'\x01' + sps[1:4] + b'\xff\xe1' + struct.pack('>H', len(sps)) + sps
    avcc += b'\x01' + struct.pack('>H', len(pps)) + pps
    desc = bytes(6) + b'\x00\x01' + bytes(16) + struct.pack('>HH', width, height)
    desc += u32(72 << 16, 72 << 16, 0) + b'\x00\x01' + bytes(32) + b'\x00\x18\xff\xff'
    desc = atom('avc1', desc + atom('avcC', avcc))
    times = [round((s[0] - samples[0][0]) / 1000) for s in samples]
    gaps = [max(1, b-a) for a,b in zip(times, times[1:])]
    gaps.append(33)
    duration = sum(gaps)
    matrix = u32(65536, 0, 0, 0, 65536, 0, 0, 0, 1 << 30)
    mvhd = atom('mvhd', u32(0,0,0,1000,duration,65536,1 << 24,0,0) + matrix + bytes(24) + u32(2))
    tkhd = atom('tkhd', u32(7,0,0,1,0,duration,0,0,0,0) + matrix + u32(width << 16, height << 16))
    mdhd = atom('mdhd', u32(0,0,0,1000,duration,0x55c40000))
    hdlr = atom('hdlr', bytes(8) + b'vide' + bytes(12) + b'Video\x00')
    dinf = atom('dinf', atom('dref', u32(0,1) + atom('url ', u32(1))))
    count = len(samples)
    keys = [i for i,s in enumerate(samples, 1) if s[2]]
    table = atom('stsd', u32(0,1) + desc)
    table += atom('stts', u32(0,count) + b''.join(u32(1,g) for g in gaps))
    table += atom('stss', u32(0,len(keys),*keys))
    table += atom('stsc', u32(0,1,1,count,1))
    table += atom('stsz', u32(0,0,count) + b''.join(u32(s[1]) for s in samples))
    table += atom('stco', u32(0,1,len(FTYP)+16))
    minf = atom('minf', atom('vmhd', u32(1,0,0)) + dinf + atom('stbl', table))
    return atom('moov', mvhd + atom('trak', tkhd + atom('mdia', mdhd + hdlr + minf)))


FTYP = atom('ftyp', b'isom' + u32(512) + b'isomiso2avc1mp41')


class Recorder:
    def __init__(self, folder=None):
        self.folder = folder or Path.home() / 'Movies' / 'Mirror Copilot for Android'
        self.lock = threading.RLock()
        self.config = {}
        self.size = None
        self.file = None
        self.samples = []
        self.finished_frames = 0
        self.path = None
        self.error = None
        self.source = None

    def status(self):
        with self.lock:
            return dict(active=self.file is not None, frames=len(self.samples) if self.file else self.finished_frames, source=self.source,
                        path=str(self.path) if self.path else None, error=self.error)

    def start(self, source):
        with self.lock:
            if self.file:
                raise ValueError('已有录屏任务')
            if not self.size:
                raise ValueError('请等待投屏建立')
            self.folder.mkdir(parents=True, exist_ok=True)
            name = time.strftime('Mirror-Copilot-for-Android-%Y%m%d-%H%M%S-') + secrets.token_hex(3)
            path = self.folder / (name + '.mp4')
            self.file = path.with_suffix('.part').open('xb')
            self.samples, self.error, self.source, self.path = [], None, source, path
            return self.status()

    def feed(self, flags, data):
        with self.lock:
            if flags & (1 << 63):
                for unit in nals(data):
                    kind = unit[0] & 31
                    if kind in (7,8):
                        if self.samples and self.file and self.config.get(kind) != unit:
                            self.stop()
                            self.error = '视频格式变化，已结束录屏'
                        self.config[kind] = unit
                return
            if not self.file:
                return
            key = bool(flags & (1 << 62))
            pts = flags & ((1 << 62)-1)
            if not self.samples and (not key or len(self.config) < 2):
                return
            if self.samples and pts < self.samples[-1][0]:
                self.stop()
                self.error = '视频时间戳回退，已结束录屏'
                return
            try:
                if not self.samples:
                    self.file.write(FTYP + u32(1) + b'mdat' + bytes(8))
                payload = b''.join(u32(len(unit)) + unit for unit in nals(data))
                self.file.write(payload)
                self.samples.append((pts, len(payload), key))
            except OSError as exc:
                self.stop()
                self.error = str(exc)

    def stop(self):
        with self.lock:
            if not self.file:
                return self.status()
            stream, self.file = self.file, None
            try:
                with stream:
                    if self.samples:
                        end = stream.tell()
                        stream.write(movie(*self.size, (self.config[7], self.config[8]), self.samples))
                        stream.seek(len(FTYP)+8)
                        stream.write(struct.pack('>Q', end-len(FTYP)))
                if self.samples:
                    os.replace(stream.name, self.path)
                else:
                    Path(stream.name).unlink(missing_ok=True)
                    self.path = None
                    self.error = '尚未收到关键帧，未生成文件'
            except (OSError, struct.error, KeyError) as exc:
                self.error = str(exc)
                self.path = None
            finally:
                self.finished_frames=len(self.samples)
                self.samples.clear()
            return self.status()
