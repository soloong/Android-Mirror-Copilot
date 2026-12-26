const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm'), fs=require('node:fs');
const env={performance,setTimeout,ui:s=>s};
const {TextCache,compareCells,observer,ViewHealth}=vm.runInNewContext(
  ['observe','diagnostics'].map(name=>fs.readFileSync('web/'+name+'.js','utf8')).join('\n')+
  '\n;({TextCache,compareCells,observer,ViewHealth})',env);
test('connection pending in own window, another window and failure',()=>{
  const stream={client_id:'a',serial:'X',phase:'等待设备握手'};
  const current=()=>ViewHealth.connection(stream,'a','X',null,new AbortController());
  assert.match(current(),/等待设备握手/);
  stream.connected=true;
  assert.match(current(),/正在连接/);
  stream.client_id='b';
  assert.match(current(),/另一窗口/);
  stream.connected=false;stream.error='读取视频参数失败';
  assert.match(ViewHealth.classify(100,99,0,0,stream),/读取视频参数失败/);
});
test('exact OCR cache rejects single pixel, engine and region changes',()=>{
  const cache=new TextCache(),job={engine:'auto',box:[1,0,1,1]};
  let pixel=1;
  const read=()=>({data:new Uint32Array([pixel])});
  const lookup=()=>cache.lookup(job,2,1,2,read);
  cache.store(cache.lookup(job,2,1,1,read),{lines:['ok'],engine:'wasm'});
  pixel=2;
  assert.equal(lookup().lines,undefined);
  pixel=1;
  assert.equal(lookup().lines[0],'ok');
  job.engine='wasm';
  assert.equal(lookup().lines,undefined);
  job.engine='auto';job.box[0]=0;
  assert.equal(lookup().lines,undefined);
});
test('grid change threshold, ignore, post-event frame and resize',async()=>{
  let data=new Uint8Array(8);
  const sample={box:[0,0,2,1],cols:2,rows:1,data};
  data=new Uint8Array(8);data[4]=24;
  assert.equal(compareCells(sample,{...sample,data},[],24).ratio,.5);
  assert.equal(compareCells(sample,{...sample,data},[[1,0,1,1]],24).ratio,0);
  assert.throws(()=>compareCells(sample,sample,[[0,0,2,1]],1));
  const ctx={drawImage(){},getImageData(){return {data:data.slice()}}};
  Object.assign(env,{document:{createElement:()=>({getContext:()=>ctx})},geometryVersion:1,
    canvas:{width:2,height:1},rendered:1,presentedAt:20,shownFrame:{}});
  const run=observer({aborted:false});
  const job={id:'ref',expires:Date.now()+1000,external:{condition:'baseline'}};
  assert.equal((await run(job)).baseline_id,'ref');
  data[4]=0;env.rendered++;
  job.external={condition:'compare',baseline_id:'ref'};
  assert.equal((await run(job)).matched,true);
  assert.equal((await run({...job,after:20,expires:Date.now()+80})).timed_out,true);
  env.geometryVersion++;
  await assert.rejects(run(job),/尺寸/);
});
test('incremental band contains whole old lines, broad changes require full inference',()=>{
  const {changedBand,sameTarget}=vm.runInNewContext('({changedBand,sameTarget})',env);
  const old={engine:'vision',pixels:new Uint32Array(2000),lines:[{box:[0,60,3,30]}]};
  const pixels=old.pixels.slice();
  pixels[410]=1;
  const band=changedBand(old,pixels,10,200);
  assert.ok(band[1]+band[3]>=90);
  pixels[1995]=2;
  assert.equal(changedBand(old,pixels,10,200),null);
  const read=()=>({data:new Uint32Array([0,1])});
  assert.equal(sameTarget(old,[3,4,2,1],10,read),false);
  old.pixels[44]=1;
  assert.equal(sameTarget(old,[3,4,2,1],10,read),true);
});
