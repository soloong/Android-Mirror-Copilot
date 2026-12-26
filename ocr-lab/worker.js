importScripts('assets/ort.wasm.min.js');
ort.env.wasm.numThreads = 1;
ort.env.wasm.wasmPaths = new URL('assets/', self.location.href).href;
const now = () => performance.now();
const canvas = new OffscreenCanvas(1, 1);
const ctx = canvas.getContext('2d', {willReadFrequently: true});
let detector, reader, keys;

async function init() {
  const options = {executionProviders: ['wasm']};
  detector = await ort.InferenceSession.create('assets/det.onnx', options);
  reader = await ort.InferenceSession.create('assets/rec.onnx', options);
  const response = await fetch('assets/keys.txt');
  if (!response.ok) throw Error('Missing OCR dictionary');
  keys = ['', ...(await response.text()).trimEnd().split(/\r?\n/), ' '];
}

async function infer(session, image, box, w, h) {
  canvas.width = w;
  canvas.height = h;
  ctx.drawImage(image, ...box, 0, 0, w, h);
  const pixels = ctx.getImageData(0, 0, w, h).data;
  const n = w * h;
  const data = new Float32Array(n * 3);
  for (let c = 0; c < 3; c++) {
    const mean = session === detector ? [0.485, 0.456, 0.406][c] : 0.5;
    const std = session === detector ? [0.229, 0.224, 0.225][c] : 0.5;
    for (let i = 0; i < n; i++) {
      data[c*n+i] = (pixels[4*i+2-c] / 255 - mean) / std;
    }
  }
  const input = new ort.Tensor('float32', data, [1, 3, h, w]);
  const result = await session.run({[session.inputNames[0]]: input});
  return result[session.outputNames[0]];
}

// Approximate horizontal line boxes from connected regions in the DB probability map.
async function detect(image, limit) {
  const {width, height} = image;
  const scale = Math.min(1, limit / Math.max(width, height));
  const align = size => Math.max(32, Math.round(size * scale / 32) * 32);
  const w = align(width), h = align(height);
  const {data, dims} = await infer(detector, image, [0, 0, width, height], w, h);
  if (dims[2] !== h || dims[3] !== w) throw Error('Unexpected detection map');
  const stack = new Int32Array(data.length);
  const boxes = [];
  for (let i = 0; i < data.length; i++) {
    if (data[i] < 0.3) continue;
    let left = w, right = 0, top = h, bottom = 0, count = 0, sum = 0;
    function visit(p) {
      if (data[p] >= 0.3) {
        sum += data[p];
        data[p] = 0;
        stack[count++] = p;
      }
    }
    visit(i);
    for (let j = 0; j < count; j++) {
      const p = stack[j], x = p % w, y = Math.floor(p / w);
      left = Math.min(left, x);
      right = Math.max(right, x);
      top = Math.min(top, y);
      bottom = Math.max(bottom, y);
      if (x) visit(p-1);
      if (x+1 < w) visit(p+1);
      if (y) visit(p-w);
      if (y+1 < h) visit(p+w);
    }
    const a = right-left+1, b = bottom-top+1;
    if (a < 4 || b < 3 || sum/count < 0.55) continue;
    const margin = 0.8*a*b/(a+b);
    const x = Math.max(0, Math.floor((left-margin)*width/w));
    const y = Math.max(0, Math.floor((top-margin)*height/h));
    boxes.push([x, y, Math.min(width, Math.ceil((right+1+margin)*width/w))-x,
      Math.min(height, Math.ceil((bottom+1+margin)*height/h))-y]);
  }
  return boxes;
}

async function read(image, box) {
  const width = Math.min(1280, Math.max(16, Math.ceil(48*box[2]/box[3])));
  const {data, dims} = await infer(reader, image, box, width, 48);
  const classes = dims[2];
  if (classes !== keys.length) throw Error('OCR dictionary size mismatch: '+classes+' / '+keys.length);
  let text = '', sum = 0, count = 0, previous = 0;
  for (let i = 0; i < data.length; i += classes) {
    let best = 0;
    for (let j = 1; j < classes; j++) if (data[i+j] > data[i+best]) best = j;
    if (best && best !== previous) {
      text += keys[best];
      sum += data[i+best];
      count++;
    }
    previous = best;
  }
  return {text, score: count ? sum/count : 0, box};
}

self.onmessage = async ({data: {image, limit = 960, box}}) => {
  try {
    const start = now();
    if (!reader) await init();
    const ready = now();
    const boxes = box ? [box] : await detect(image, limit);
    const detected = now();
    const lines = [];
    for (const rect of boxes) lines.push(await read(image, rect));
    self.postMessage({initMs: ready-start, detectMs: detected-ready, totalMs: now()-ready, lines});
  } catch (error) {
    self.postMessage({error: String(error)});
  } finally {
    image.close();
  }
};
