"""Fetch pinned WASM and Chinese PP-OCRv4 assets for the local experiment."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile
import tarfile

assets = Path(__file__).resolve().parent / 'assets'
assets.mkdir(exist_ok=True)


def fetch(url, digest):
    with urlopen(url, timeout=90) as response:
        data = response.read()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f'Checksum mismatch for {url}')
    return data


runtime = fetch('https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.20.1.tgz',
                '0a38facf0672dfaaeaf352e8a9f44533732b60b4af93b9dd507fe7c2d2be437b')
with tarfile.open(fileobj=BytesIO(runtime)) as archive:
    for name in ('ort.wasm.min.js', 'ort-wasm-simd-threaded.mjs', 'ort-wasm-simd-threaded.wasm'):
        (assets / name).write_bytes(archive.extractfile('package/dist/' + name).read())

models = fetch('https://files.pythonhosted.org/packages/ba/12/'
               '1e5497183bdbe782dbb91bad1d0d2297dba4d2831b2652657f7517bfc6df/'
               'rapidocr_onnxruntime-1.4.4-py3-none-any.whl',
               '971d7d5f223a7a808662229df1ef69893809d8457d834e6373d3854bc1782cbf')
with ZipFile(BytesIO(models)) as archive:
    for kind in ('det', 'rec'):
        (assets / f'{kind}.onnx').write_bytes(archive.read(
            f'rapidocr_onnxruntime/models/ch_PP-OCRv4_{kind}_infer.onnx'))

(assets / 'keys.txt').write_bytes(fetch(
    'https://raw.githubusercontent.com/PaddlePaddle/PaddleOCR/release/2.7/ppocr/utils/ppocr_keys_v1.txt',
    '28b2362ad4ab2dc38769aa72feb535e3a9ddb3fd2a7585a05920e6393b1dc7f7'))
