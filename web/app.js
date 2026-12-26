'use strict';
const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.hash.slice(1));
const token = params.get('token') || '';
const windowId=params.get('window')||'main';
let clientId;
try{clientId=sessionStorage.getItem('mirror.clientId');if(!clientId){clientId=crypto.randomUUID();sessionStorage.setItem('mirror.clientId',clientId);}}catch(_){clientId=crypto.randomUUID();}
const canvas = $('screen'), context = canvas.getContext('2d', {alpha:false});
let activeSerial = null, presentedAt = 0;
let shownFrame = {}, geometryVersion = 0, pendingSnapshot = null;
let session = null, aborter = null, decoder = null, pointer = null, rendered = 0;
setInterval(() => { const id=session;if(id)api('/heartbeat',{session:id,timing:window.diagnostics?.timing()}).then(result=>{if(session===id)window.keyActions?.sync(result);}).catch(error=>{if(session===id)status(ui(error.message));}); },5000);
let controlQueue = Promise.resolve();
let lastControlError=null;
let activeTouch=null, gestureGeneration=0;
const status = message => { $('status').textContent = message; };
async function api(path, body, options={}) {
  if(body)body={client_id:clientId,owner_revision:window.diagnostics?.revision ?? 0,client_sent_ms:Date.now(),...body};
  const response = await fetch(path, {...options,method:body ? 'POST':'GET', headers:{'X-Mirror-Token':token,'X-Mirror-Window':windowId,'Content-Type':'application/json'}, ...(body ? {body:JSON.stringify(body)} : {})});
  const value = await response.json();
  if(value.operation)window.diagnostics?.operation(value.operation);
  if (!response.ok) {if(response.status===403)window.diagnostics?.refresh();throw new Error(ui(value.error || response.statusText));}
  return value;
}
addEventListener('languagechange-ui',()=>{
  if(!picking)displayDevices(knownDevices,$('devices').value,false);
});
let deviceRevision = 0;
let picking=false,chosen='',knownDevices=[],occupied=[];
function updateOccupied(next){
  if(next.length===occupied.length&&next.every((s,i)=>s===occupied[i]))return;
  occupied=next;
  if(!aborter&&!picking)displayDevices(knownDevices,$('devices').value,false);
}
function displayDevices(devices,selected,fresh=true){
  if(fresh){
    ++deviceRevision;
    knownDevices=devices;
    occupied=devices.filter(d=>d.busy).map(d=>d.serial);
  }
  const selector=$('devices');
  const options=devices.map(device=>{
    const busy=occupied.includes(device.serial);
    const label=device.model===device.serial?device.serial:device.model+' · '+device.serial;
    const option=new Option(label+' ('+(busy?ui('其他窗口使用中'):device.state)+')',device.serial);
    option.disabled=busy||device.state!=='device';
    return option;
  });
  selector.replaceChildren(new Option(ui('选择设备'),''),...options);
  selector.value=options.some(o=>!o.disabled&&o.value===selected)?selected:'';
  window.setupUI?.device();
  if(!devices.length)status(ui('未发现设备，请检查 ADB 连接'));
}
async function pickDevice(serial){
  if(picking||aborter)throw Error(ui('请等待当前连接结束'));
  const selector=$('devices');
  picking=selector.disabled=true;
  ++deviceRevision;
  try{
    await api('/devices/select',{serial});
    chosen=serial;
    selector.value=serial;
    window.setupUI?.device();
  }catch(error){
    selector.value=chosen;
    throw error;
  }finally{
    picking=selector.disabled=false;
    $('start').disabled=!selector.value||!window.diagnostics?.canControl();
    window.dispatchEvent(new Event('device-state'));
  }
}
$('devices').addEventListener('change',async()=>{
  try{await pickDevice($('devices').value);}
  catch(error){status(ui(error.message));await refresh();}
});
async function refresh() {
  const revision = ++deviceRevision;
  try {
    const devices = await api('/devices');
    if(revision!==deviceRevision||picking)return;
    const initial=!knownDevices.length;
    const preferred=activeSerial||chosen||(initial?params.get('serial'):'');
    displayDevices(devices,preferred);
    if(!aborter&&chosen&&!$('devices').value)await pickDevice('');
    if(initial&&!aborter&&window.diagnostics?.canControl()){
      const serial=preferred||((windowId==='main'&&params.get('autostart')==='1')?devices.find(d=>d.state==='device'&&!d.busy)?.serial:'');
      if(serial&&devices.some(d=>d.serial===serial&&d.state==='device'&&!d.busy))await pickDevice(serial);
    }
  } catch (error) { if (revision === deviceRevision) status(ui(error.message)); }
}
function control(event) {
  if(window.diagnostics && !window.diagnostics.canControl() && event.type!=='release-keys'){lastControlError=ui('当前仅可观看，请先明确接管控制权');status(lastControlError);return Promise.resolve(false);}
  if (!session) {lastControlError=ui('请先启动投屏');return Promise.resolve(false);}
  const id = session;
  const access={...(window.diagnostics?.context() || {}),client_enqueued_ms:Date.now()};
  if(event.type==='touch') activeTouch=[0,2].includes(event.action) ? {...event} : null;
  const operation=controlQueue.then(()=>session===id ? api('/control', {...event, session:id, ...access}) : false)
    .then(result=>{if(session!==id || (window.diagnostics && access.owner_revision!==window.diagnostics.revision))return false;if(result){lastControlError=null;window.keyActions?.sync(result);if(event.type==='touch')window.studio?.touch(event);}return result;}).catch(error=>{lastControlError=error.message;status(ui(error.message));return false;});
  controlQueue=operation;
  return operation;
}
async function releaseAllInputs() {
  if(!session)return false;
  const releaseSession=session;
  window.keyActions?.cancel();
  window.keyActions?.clearKeyboard?.();
  gestureGeneration++; pointer=null;
  const touch=activeTouch; activeTouch=null;
  if(touch) await control({...touch,action:3});
  const released=await control({type:'release-keys'});
  if(session===releaseSession)window.keyActions?.released(released, lastControlError);
  return Boolean(released);
}


function avcCodec(config) {
  for (let i=0; i+7<config.length; i++) {
    let start = -1;
    if (config[i]===0 && config[i+1]===0 && config[i+2]===1) start=i+3;
    if (config[i]===0 && config[i+1]===0 && config[i+2]===0 && config[i+3]===1) start=i+4;
    if (start>=0 && (config[start]&31)===7)
      return 'avc1.'+Array.from(config.slice(start+1,start+4), n=>n.toString(16).padStart(2,'0')).join('');
  }
  throw new Error(ui('视频缺少 H.264 SPS 配置'));
}
async function start() {
  if (aborter||picking) return;
  if(window.diagnostics && !window.diagnostics.canControl()){status(ui('请先明确接管控制权'));return;}
  if (!window.VideoDecoder) { status(ui('当前环境不支持视频解码，请更新系统或浏览器')); return; }
  const serial = $('devices').value;
  if (!serial) { status(ui('请先连接设备')); return; }
  const currentAborter = new AbortController(); aborter = currentAborter; activeSerial=serial;
  window.diagnostics?.resetFrames();
  $('start').disabled=true; $('stop').disabled=false; $('devices').disabled=true; rendered=0;
  status(ui('正在连接设备…'));
  try {
    const response = await fetch('/stream?'+new URLSearchParams({serial,token,client_id:clientId,owner_revision:window.diagnostics?.revision ?? 0}), {signal:currentAborter.signal,headers:{'X-Mirror-Window':windowId}});
    if (!response.ok) throw new Error((await response.json()).error);
    session = response.headers.get('X-Mirror-Session');
    if(!session)throw Error(ui('服务未返回投屏会话'));
    const reader = new StreamReader(response.body.getReader());
    const length = (await reader.header(4)).getUint32(0);
    const metadata = JSON.parse(new TextDecoder().decode(await reader.read(length)));
    status(ui('已连接 · ')+metadata.name+' · scrcpy '+metadata.version); $('empty').hidden=true;
    const frameTimes=new Map();
    let streamFrame=0;
    shownFrame={}; geometryVersion=0; presentedAt=0;
    decoder = new VideoDecoder({output:frame=>{
      try {
        if (currentAborter.signal.aborted) return;
        if (canvas.width!==frame.displayWidth || canvas.height!==frame.displayHeight) {
          canvas.width=frame.displayWidth; canvas.height=frame.displayHeight;
          geometryVersion++;
          if (rendered) api('/snapshot/resize',{session,geometry_version:geometryVersion},
              {signal:currentAborter.signal}).catch(error=>console.warn(ui('画面尺寸'),error.message));
        }
        context.drawImage(frame,0,0,canvas.width,canvas.height); rendered++;
        const timing=frameTimes.get(frame.timestamp);
        presentedAt = timing?.bridge_ms || 0;
        shownFrame = {stream_frame:timing?.stream_frame,pts_us:frame.timestamp,
                      received_ms:timing?.received_ms,displayed_ms:Date.now(),geometry_version:geometryVersion};
        if (rendered===1) {
          window.setupUI?.title(metadata.name&&metadata.name!==serial?metadata.name+' · '+serial:serial);
          $('open-ocr').disabled=false;
          if (session) {
            const pixels=sharedPixels(currentAborter.signal);
            serveOcr(session, currentAborter.signal,pixels);
            serveScreenshots(session, currentAborter.signal,pixels);
            serveObservations(session, currentAborter.signal);
          }
        }
        window.diagnostics?.displayed(frame.timestamp,frameTimes.get(frame.timestamp));frameTimes.delete(frame.timestamp);
        pendingSnapshot?.();
        window.studio?.frame();
        $('stats').textContent=`${canvas.width} × ${canvas.height} · ${ui("已显示")} ${rendered} ${ui("帧")} · ${serial}`;
      } finally { frame.close(); }
    },error:error=>{ status(ui('解码失败：')+error.message); currentAborter.abort(); }});
    let config=null, needKey=true;
    while (!currentAborter.signal.aborted) {
      const header = await reader.header(20);
      const bridgeTime=Number(header.getBigUint64(12));
      const flags = header.getBigUint64(0), size=header.getUint32(8);
      if (size>16*1024*1024) throw new Error(ui('视频包大小异常'));
      let data = await reader.read(size);
      if (flags & (1n<<63n)) {
        config=data.slice(); needKey=true;
        if (decoder.state==='configured') decoder.reset();
        decoder.configure({codec:avcCodec(config), optimizeForLatency:true});
        continue;
      }
      const received=Date.now();
      streamFrame++;
      const key=Boolean(flags & (1n<<62n));
      if (needKey && !key) continue;
      if (key && config) { const combined=new Uint8Array(config.length+data.length); combined.set(config); combined.set(data,config.length); data=combined; needKey=false; }
      while (decoder.decodeQueueSize>3 && !currentAborter.signal.aborted) await new Promise(resolve=>setTimeout(resolve,5));
      if (currentAborter.signal.aborted) break;
      const pts=Number(flags & ((1n<<62n)-1n));
      frameTimes.set(pts,{bridge_ms:bridgeTime,received_ms:received,stream_frame:streamFrame});
      if(frameTimes.size>120)frameTimes.delete(frameTimes.keys().next().value);
      window.diagnostics?.received(pts,bridgeTime);
      decoder.decode(new EncodedVideoChunk({type:key?'key':'delta',timestamp:pts,data}));
    }
  } catch(error) { if (error.name!=='AbortError') status(ui(error.message)); }
  finally {
    currentAborter.abort();
    window.setupUI?.title();
    await releaseAllInputs();
    if (session) { try { await api('/stop',{session}); } catch (error) { if(error.name!=='AbortError')console.warn(ui('停止投屏'),error.message); } }
    window.studio?.reset();
    if(!session&&chosen){
      try{await api('/devices/select',{serial:''});}catch(_){}
    }
    chosen='';$('devices').value='';
    session=null; pointer=null; activeSerial=null;window.setupUI?.device();
    canvas.width=canvas.height=1;
    $('empty').hidden=false;$('stats').textContent='';
    $('open-ocr').disabled=true;
    $('ocr-panel').close();
    $('ocr-view').removeAttribute('src');
    window.keyActions?.disconnected();
    if (decoder && decoder.state!=='closed') decoder.close(); decoder=null;
    shownFrame={};pendingSnapshot=null;presentedAt=0;rendered=0;
    aborter=null; void refresh(); $('start').disabled=true; $('stop').disabled=true; $('devices').disabled=false;
  }
}
async function stop() {
  if (aborter) {window.setupUI?.title();aborter.abort();}
  else if(chosen&&!picking) {
    try{await pickDevice('');}catch(e){status(e.message);return;}
  }
  status(ui('已停止'));
}
function touch(event, action) {
  const rect=canvas.getBoundingClientRect();
  control({type:'touch',action,x:Math.floor((event.clientX-rect.left)*canvas.width/rect.width),y:Math.floor((event.clientY-rect.top)*canvas.height/rect.height),width:canvas.width,height:canvas.height});
}
canvas.addEventListener('pointerdown',event=>{
  if (!session || pointer!==null || event.button!==0) return;
  event.preventDefault(); canvas.focus(); pointer=event.pointerId; canvas.setPointerCapture(pointer); touch(event,0);
});
canvas.addEventListener('pointermove',event=>{ if (pointer===event.pointerId) touch(event,2); });
for (const name of ['pointerup','pointercancel','lostpointercapture']) canvas.addEventListener(name,event=>{
  if (pointer!==event.pointerId) return;
  touch(event,name==='pointerup'?1:3); pointer=null;
});
canvas.addEventListener('contextmenu',event=>event.preventDefault());
$('start').onclick=start; $('stop').onclick=stop; $('refresh').onclick=refresh;
$('capture').onclick=()=>{ if (!rendered) return; const a=document.createElement('a'); a.download=`android-${Date.now()}.png`; a.href=canvas.toDataURL('image/png'); a.click(); };
window.addEventListener('blur',()=>{releaseAllInputs();});
document.addEventListener('visibilitychange',()=>{if(document.hidden)releaseAllInputs();});
window.addEventListener('pagehide',event=>{
  window.keyActions?.cancel();
  if(event.persisted)return;
  fetch('/page-close',{method:'POST',headers:{'X-Mirror-Token':token,'X-Mirror-Window':windowId,'Content-Type':'application/json'},
    body:JSON.stringify({session,client_id:clientId,owner_revision:window.diagnostics?.revision ?? 0}),
    keepalive:true}).catch(()=>{});
});
window.addEventListener('load',async()=>{await window.diagnostics?.ready;await refresh();if(params.get('autostart')==='1' && window.diagnostics?.canControl()){
    if(params.get('serial') && $('devices').value !== params.get('serial')) status(ui('指定设备未连接'));
    else start();
  }});

$('tap').onclick=()=>{ const x=Number($('x').value),y=Number($('y').value); for (const action of [0,1]) control({type:'touch',action,x,y,width:canvas.width,height:canvas.height}); };
$('swipe').onclick=async()=>{
  if (!session) return;
  const x=Number($('x').value),y=Number($('y').value),endX=Number($('endX').value),endY=Number($('endY').value);
  const id=session, generation=++gestureGeneration;
  await control({type:'touch',action:0,x,y,width:canvas.width,height:canvas.height});
  for(let i=1;i<=15 && session===id && generation===gestureGeneration;i++){
    await new Promise(resolve=>setTimeout(resolve,20));
    if(session!==id || generation!==gestureGeneration)break;
    if(!await control({type:'touch',action:i===15?1:2,x:x+(endX-x)*i/15,y:y+(endY-y)*i/15,width:canvas.width,height:canvas.height}))break;
  }
};
$('long-touch').onclick=async()=>{
  const duration=Number($('touch-duration').value);
  if(!Number.isInteger(duration) || duration<300 || duration>10000){status(ui('长按时间须为 300～10000 ms'));return;}
  if(!session)return;
  const generation=++gestureGeneration, id=session;
  const event={type:'touch',x:Number($('x').value),y:Number($('y').value),width:canvas.width,height:canvas.height};
  if(!await control({...event,action:0}))return;
  await new Promise(resolve=>setTimeout(resolve,duration));
  if(session===id && generation===gestureGeneration)await control({...event,action:1});
};

// Keep the snapshot separate from the touch-enabled live canvas.
const ocrPanel = $('ocr-panel'), ocrView = $('ocr-view');
$('open-ocr').onclick = () => {
  if (!session || !rendered || pointer !== null) return;
  ocrPanel.showModal();
  if (!ocrView.hasAttribute('src')) ocrView.src = '/ocr/index.html';
  else ocrView.contentWindow.captureMirrorFrame?.();
};
$('close-ocr').onclick = () => ocrPanel.close();
ocrPanel.onclose = () => ocrView.contentWindow?.clearMirrorFrame?.();

// Encode only on demand, independently of OCR. All pixels and metadata come
// from the same synchronous draw, even when the video is playing.
function snapshot({box, engine, expires}, source=canvas) {
  if (Date.now() >= expires) return {expired:true};
  const {width,height} = source;
  const [x,y,w,h] = box || [0,0,width,height];
  if (!rendered || x+w>width || y+h>height) throw Error(ui('截图区域超出投屏范围 ')+width+' × '+height);
  const scale = engine==='preview' ? Math.min(1,960/Math.max(w,h)) : 1;
  let output = source;
  if (box || scale<1) {
    output = document.createElement('canvas');
    output.width = Math.max(1,Math.round(w*scale));
    output.height = Math.max(1,Math.round(h*scale));
    const ctx = output.getContext('2d',{alpha:false});
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(source,x,y,w,h,0,0,output.width,output.height);
  }
  const url = engine==='png' ? output.toDataURL('image/png')
    : output.toDataURL('image/jpeg',engine==='detail'?0.94:0.8);
  if (url.length > 16*1024*1024) throw Error(ui('截图超过 12 MiB，请缩小区域或使用预览'));
  if (source!==canvas) return {width,height,image_width:output.width,image_height:output.height,data:url.split(',')[1]};
  return {data:url.split(',')[1],width,height,image_width:output.width,image_height:output.height,
          frame:rendered,captured:presentedAt,...shownFrame};
}

// Only slow waits need to check whether all callers left their shared job.
function watchWait(job,channel,streamId,signal,onCancel){
  let done=false,timer;
  async function check(){
    if(done||signal.aborted)return;
    try {
      const reply=await api('/frame/active',{session:streamId,channel,id:job.id},{signal});
      if(!done&&!reply.active){onCancel();return;}
    } catch(e){if(signal.aborted)return;}
    if(!done)timer=setTimeout(check,250);
  }
  timer=setTimeout(check,250);
  return ()=>{done=true;clearTimeout(timer);};
}

// Wake on actual draws, including when a stream resumes after a static scene.
function waitForSnapshot(job, signal) {
  return new Promise(resolve=>{
    const finish = value=>{
      stopWatching();
      if (pendingSnapshot===check) pendingSnapshot=null;
      clearTimeout(timer);
      signal.removeEventListener('abort',expire);
      resolve(value);
    };
    const expire = ()=>finish({expired:true});
    const check = ()=>{
      if (signal.aborted || Date.now()>=job.expires) return expire();
      if ((job.after && presentedAt<=job.after) || rendered<=job.after_frame) return;
      try { finish(snapshot(job)); } catch (error) { finish({error:error.message}); }
    };
    const timer=setTimeout(expire,Math.max(0,job.expires-Date.now()));
    signal.addEventListener('abort',expire,{once:true});
    const stopWatching=watchWait(job,'snapshot',session,signal,expire);
    pendingSnapshot=check;
    check();
  });
}

// An isolated, read-only decoder. No pixels or coordinates enter the main canvas.
function secondaryReader(id,streamId,signal) {
  const target=document.createElement('canvas'), ctx=target.getContext('2d',{alpha:false});
  const stop=new AbortController(), stamps=new Map();
  let resolve,reject;
  const first=new Promise((ok,fail)=>{resolve=ok;reject=fail;});
  const state={id,target,first,number:0,received:0,failed:false,stop:()=>stop.abort()};
  const fail=error=>{state.failed=true;reject(error);stop.abort();};
  const decoder=new VideoDecoder({output:f=>{
    try {
      if(!stamps.has(f.timestamp))return; // Ignore the replay used to restore decoder references.
      if(target.width!==f.displayWidth||target.height!==f.displayHeight) {
        target.width=f.displayWidth;target.height=f.displayHeight;
      }
      ctx.drawImage(f,0,0);
      state.received=stamps.get(f.timestamp);
      stamps.delete(f.timestamp);
      state.number++;resolve();
    } finally {f.close();}
  },error:fail});
  signal.addEventListener('abort',state.stop,{once:true});
  (async()=>{
    const response=await fetch('/secondary-stream?'+new URLSearchParams({session:streamId,id}),
      {signal:stop.signal,headers:{'X-Mirror-Token':token,'X-Mirror-Window':windowId}});
    if(!response.ok) throw Error(ui('副屏连接失败'));
    const reader=new StreamReader(response.body.getReader());
    let config,needKey=true;
    while(!stop.signal.aborted) {
      const header=await reader.header(20);
      const flags=header.getBigUint64(0), size=header.getUint32(8);
      if(size>12*1024*1024) throw Error(ui('副屏视频包过大'));
      let data=await reader.read(size);
      if(flags & (1n<<63n)) {
        config=data.slice();needKey=true;stamps.clear();
        if(decoder.state==='configured') decoder.reset();
        decoder.configure({codec:avcCodec(config),optimizeForLatency:true});
        continue;
      }
      const key=Boolean(flags & (1n<<62n));
      if(!config || (!key && needKey)) continue;
      if(key) {
        const joined=new Uint8Array(config.length+data.length);
        joined.set(config);joined.set(data,config.length);data=joined;needKey=false;
      }
      const pts=Number(flags & ((1n<<62n)-1n));
      stamps.set(pts,Number(header.getBigUint64(12)));
      if(stamps.size>120) stamps.delete(stamps.keys().next().value);
      while(decoder.decodeQueueSize>3 && !stop.signal.aborted) await new Promise(r=>setTimeout(r,5));
      if(stop.signal.aborted)break;
      const chunk=new EncodedVideoChunk({type:key?'key':'delta',timestamp:pts,data});
      decoder.decode(chunk);
      if(key && !state.number){
        // A static display may send just one keyframe. Flush forces presentation.
        // WebCodecs needs a new keyframe after flush, so restore the reference.
        await decoder.flush();
        if(!stop.signal.aborted)decoder.decode(chunk);
      }
    }
  })().catch(fail).finally(()=>{
    signal.removeEventListener('abort',state.stop);
    if(decoder.state!=='closed') decoder.close();
    state.failed=true;
  });
  return state;
}

async function pngSnapshot(job) {
  const bytes=Uint8Array.from(atob(job.external.data),c=>c.charCodeAt(0));
  const image=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
  const target=document.createElement('canvas');
  try {
    target.width=image.width;target.height=image.height;
    target.getContext('2d',{alpha:false}).drawImage(image,0,0);
    return snapshot(job,target);
  } finally {image.close();}
}

// The bridge only issues the next job once the previous one is completed
// or abandoned. Keep polling so cancellation does not block the next sample.
async function serveObservations(streamId,signal){
  const observe=observer(signal);
  let current;
  async function run(job){
    let result;
    let cancelled=false;
    const stopWatching=watchWait(job,'observe',streamId,signal,()=>{cancelled=true;});
    try {result=await observe(job,()=>cancelled||current!==job.id);}
    catch(e){result={error:e.message};}
    finally {stopWatching();}
    if(current===job.id && !signal.aborted)
      await api('/observe/result',{session:streamId,id:job.id,...result},{signal});
  }
  while(!signal.aborted && session===streamId){
    try {
      const job=await api('/observe/next',{session:streamId},{signal});
      if(job.id){
        current=job.id;
        run(job).catch(e=>{if(!signal.aborted)console.warn(e.message);});
      }
    } catch(e){
      if(signal.aborted)return;
      await new Promise(r=>setTimeout(r,500));
    }
  }
}

function pixelReader(signal){
  let worker;
  signal.addEventListener('abort',()=>worker?.terminate(),{once:true});
  return async job=>{
    const options=job.external;
    const version=geometryVersion;
    const payload={options,id:job.id,version,expires:job.expires};
    const transfer=[];
    let png;
    if(!options.frame_id){
      const {width,height}=canvas;
      const data=context.getImageData(0,0,width,height).data;
      payload.live={data,width,height,frame:rendered,captured:presentedAt,...shownFrame};
      transfer.push(data.buffer);
      // No await before the optional PNG: both come from the same draw.
      if(options.include_png)png=snapshot({engine:'png',expires:job.expires});
    }
    for(const option of options.conditions||[options]){
      if(!option.png_base64)continue;
      const bytes=Uint8Array.from(atob(option.png_base64),c=>c.charCodeAt(0));
      const bitmap=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
      try {
        const {width,height}=bitmap,tmp=document.createElement('canvas');
        if(width>512||height>512)throw Error(ui('模板过大'));
        tmp.width=width;tmp.height=height;
        const ctx=tmp.getContext('2d');
        ctx.drawImage(bitmap,0,0);
        option.template={width,height,data:ctx.getImageData(0,0,width,height).data};
        transfer.push(option.template.data.buffer);
        if(option===options)payload.template=option.template;
        delete option.png_base64;
      } finally {bitmap.close();}
    }
    if(signal.aborted||version!==geometryVersion)throw Error(ui('投屏已切换'));
    worker??=new Worker('/vision.js');
    const result=await new Promise((resolve,reject)=>{
      function finish(value,error){
        clearTimeout(timer);
        signal.removeEventListener('abort',abort);
        if(error){worker.terminate();worker=null;reject(Error(error));}
        else resolve(value);
      }
      const abort=()=>finish(null,ui('投屏已停止'));
      const timer=setTimeout(()=>finish(null,ui('像素处理超时，请重新取帧')),Math.max(1,job.expires-Date.now()));
      signal.addEventListener('abort',abort,{once:true});
      worker.onmessage=e=>finish(e.data);
      worker.onerror=()=>finish(null,ui('像素处理线程异常'));
      worker.postMessage(payload,transfer);
    });
    if(version!==geometryVersion)throw Error(ui('画面尺寸已变化'));
    if(png)result.data=png.data;
    return result;
  };
}

// Share the same worker and stored references. Both samplers copy the draw
// before yielding. A fallback that moves to a later draw must not be combined.
function sharedPixels(signal){
  const read=pixelReader(signal);
  let idle=Promise.resolve();
  return (job,recognize)=>{
    const task=idle.then(async()=>{
      if(signal.aborted||Date.now()>=job.expires)return {expired:true};
      if(!recognize)return read(job);
      const [pixel,ocr]=await Promise.allSettled([read(job),recognize(job)]);
      if(pixel.status==='rejected')throw pixel.reason;
      if(ocr.status==='rejected')throw ocr.reason;
      if(pixel.value.error || ocr.value.expired)return pixel.value.error?pixel.value:ocr.value;
      if(pixel.value.frame!==ocr.value.frame || pixel.value.geometry_version!==ocr.value.geometry_version)
        throw Error(ui('OCR 和像素帧不一致，请重新验证'));
      return {...ocr.value,result:pixel.value.result};
    });
    idle=task.then(()=>{},()=>{});
    return task;
  };
}

async function serveScreenshots(streamId, signal, pixels) {
  let aux;

  async function fromSecondary(job) {
    if (job.external.codec==='png') return pngSnapshot(job);
    if (aux?.id!==job.external.id) {
      aux?.stop();
      aux=secondaryReader(job.external.id,streamId,signal);
    }
    let timer;
    try {
      await Promise.race([aux.first,new Promise((_,reject)=>{
        timer=setTimeout(()=>reject(Error(ui('副屏首帧超时'))),Math.max(0,job.expires-Date.now()));
      })]);
      if(aux.failed)throw Error(ui('副屏连接已断开'));
      if(job.external.pair){
        // Sample both canvases without yielding to either decoder.
        const sampled=Date.now(),tmp=document.createElement('canvas');
        tmp.width=64;tmp.height=36;
        const c=tmp.getContext('2d',{alpha:false,willReadFrequently:true});
        const read=source=>{c.drawImage(source,0,0,64,36);return c.getImageData(0,0,64,36).data;};
        const a=read(canvas),b=read(aux.target);
        let sum=0;
        for(let i=0;i<a.length;i+=4)for(let j=0;j<3;j++)sum+=Math.abs(a[i+j]-b[i+j]);
        return {sampled,main_ms:presentedAt,main_frame:rendered,secondary_frame:aux.number,
          secondary_ms:aux.received,mean_rgb_delta:sum/(64*36*3),geometry_version:geometryVersion};
      }
      if(job.external.warm)return {secondary_frame:aux.number};
      return {...snapshot(job,aux.target),secondary_frame:aux.number,secondary_ms:aux.received};
    } finally {clearTimeout(timer);}
  }
  const active = () => !signal.aborted && session===streamId;
  // Only one worker, secondary decoder and main draw waiter per session.
  // A replacement may arrive before a cancelled task has unwound. Retain
  // just the newest replacement, never overlap work within the same lane.
  const lanes={
    screenshots:{read:job=>waitForSnapshot(job,signal)},
    secondary:{read:fromSecondary},
    timeline:{read:job=>window.studio.read(job.external)},
    pixels:{read:pixels}
  };
  async function drain(lane){
    if(lane.busy)return;
    lane.busy=true;
    try {
      while(active() && lane.next){
        const job=lane.next;
        lane.next=null;
        let result;
        try {result=Date.now()>=job.expires?{expired:true}:await lane.read(job);}
        catch(error){result={error:error.message};}
        if(!active() || lane.next)continue;
        try {await api('/snapshot/result',{session:streamId,id:job.id,...result},{signal});}
        catch(error){if(active())console.warn(ui('返回画面结果'),error.message);}
      }
    } finally {lane.busy=false;}
  }
  while(active()){
    try {
      const job=await api('/snapshot/next',{session:streamId},{signal});
      if(!job.id || !active())continue;
      const lane=lanes[job.lane || (job.engine==='vision_pixels'?'pixels':job.external?'secondary':'screenshots')];
      lane.next=job;
      void drain(lane);
    } catch(error){
      if(!active())return;
      console.warn(ui('读取画面任务'),error.message);
      await new Promise(resolve=>setTimeout(resolve,500));
    }
  }
}

// Only OCR requests reach the recognition engines.
async function serveOcr(streamId, signal, pixels) {
  let worker;
  const cache=new TextCache();
  const active = () => !signal.aborted && session === streamId;
  const native = window.webkit?.messageHandlers?.screenOCR;
  async function recognize(job) {
    const {box, expires, after, engine}=job;
    const remaining = () => expires - Date.now();
    if(after && presentedAt<=after){
      let cancelled=false;
      const stopWatching=watchWait(job,'ocr',streamId,signal,()=>{cancelled=true;});
      try {
        while(!cancelled && presentedAt<=after && active() && remaining()>0)
          await new Promise(resolve=>setTimeout(resolve,12));
        if(cancelled)return {expired:true};
      } finally {stopWatching();}
    }
    if (!active() || remaining() <= 0) return {expired:true};
    const captured = presentedAt, timing = shownFrame;
    const start = performance.now();
    const {width, height} = canvas, frame = rendered;
    if (box && (box[0]+box[2] > width || box[1]+box[3] > height))
      throw Error(ui('单行区域超出投屏范围 ')+width+' × '+height);
    const read=(...rect)=>context.getImageData(...rect);
    if(engine==='guard'){
      const key=['auto',width,height,0,0,width,height].join('/');
      const old=cache.entries.find(e=>e.key===key && e.frame===job.external.frame);
      return {unchanged:geometryVersion===job.external.version && sameTarget(old,box,width,read)};
    }
    const entry=cache.lookup(job,width,height,frame,read);
    function markBlank(result){
      if(result.lines && !result.lines.length && !box && result.frame===frame){
        // H.264 decoding may leave a small pedestal in an otherwise black frame.
        result.black_frame=entry.pixels.every(v=>(v&0xe0e0e0)===0);
      }
      return result;
    }
    if(entry.lines) return markBlank({...timing,width,height,frame,captured,engine:entry.engine,lines:entry.lines,
                             cached:true,recognition_ms:0});
    const result=markBlank(await infer());
    if(result.lines && result.frame===frame && (!native || box || engine==='wasm' || result.engine==='vision'))cache.store(entry,result);
    return result;
    async function infer(){
      if (native && !box && engine !== 'wasm') {
        const previous=engine==='incremental' && cache.entries.find(e=>e.key===entry.key);
        const band=changedBand(previous,entry.pixels,width,height);
        const [,offset,,rows]=band||[0,0,width,height];
        let input=canvas;
        if(band){
          input=document.createElement('canvas');
          input.width=width;input.height=rows;
          input.getContext('2d').drawImage(canvas,0,offset,width,rows,0,0,width,rows);
        }
        const jpeg = input.toDataURL('image/jpeg',0.94).split(',')[1];
        let timer;
        const cancel = () => native.postMessage('cancel').catch(()=>{});
        signal.addEventListener('abort',cancel,{once:true});
        try {
          const results = await Promise.race([
            native.postMessage(jpeg),
            new Promise(resolve => {timer=setTimeout(()=>resolve(null),Math.max(0,remaining()));})
          ]);
          if (!results) { cancel(); return {expired:true}; }
          const lines = results.map(({rect,text,score}) => {
            const [x,y,w,h]=rect;
            const left=Math.max(0,Math.floor(x*width)), top=offset+Math.max(0,Math.floor(y*rows));
            return {text,score,box:[left,top,Math.min(width,Math.ceil((x+w)*width))-left,
              Math.min(rows,Math.ceil((y+h)*rows))+offset-top]};
          });
          if(band){
            for(const line of previous.lines){
              const [,y,,h]=line.box;
              if(y+h<=offset || y>=offset+rows)lines.push(line);
            }
            lines.sort((a,b)=>a.box[1]-b.box[1] || a.box[0]-b.box[0]);
          }
          return {...timing,width,height,frame,captured,engine:'vision',lines,incremental:!!band,ocr_region:band,recognition_ms:Math.round(performance.now()-start)};
        } catch (error) {
          if (!active() || remaining() <= 0) return {expired:true};
          console.warn('Vision unavailable, using WASM',error);
          return recognize({box,expires,after,engine:'wasm'});
        } finally {
          clearTimeout(timer);
          signal.removeEventListener('abort',cancel);
        }
      }
      worker ??= new Worker('/ocr/worker.js');
      const image = await createImageBitmap(canvas);
      if (!active()) { image.close(); throw Error(ui('投屏已结束')); }
      const data = await new Promise((resolve, reject) => {
        const abort = () => finish(null, ui('投屏已停止'));
        const timer = setTimeout(() => finish({expired:true}), Math.max(0,remaining()));
        function finish(value, error) {
          clearTimeout(timer);
          signal.removeEventListener('abort', abort);
          if (error) reject(Error(error));
          else resolve(value);
        }
        signal.addEventListener('abort', abort, {once:true});
        worker.onmessage = e => finish(e.data, e.data.error);
        worker.onerror = e => finish(null, e.message || ui('OCR 模型加载失败'));
        worker.postMessage({image, box}, [image]);
      });
      if (data.expired) { worker.terminate(); worker=null; return data; }
      return {...timing,width,height,frame,captured,engine:'wasm',recognition_ms:Math.round(performance.now()-start),lines:data.lines};
    }
  }
  try {
    if (!(await api('/ocr/setup', null, {signal})).enabled) return;
    while (active()) {
      const job = await api('/ocr/next', {session:streamId}, {signal});
      if (!job.id || !active()) continue;
      let result;
      try {
        result = job.external?.op==='mirror_wait_visual' ? await pixels(job,recognize) : await recognize(job);
      } catch (error) {
        worker?.terminate();
        worker = null;
        result = {error:error.message};
      }
      if (active()) await api('/ocr/result', {session:streamId, id:job.id, ...result}, {signal});
    }
  } catch (error) {
    if (active()) {
      console.warn('OCR', error.message);
      setTimeout(() => { if (active()) serveOcr(streamId, signal); }, 1000);
    }
  } finally {
    worker?.terminate();
  }
}

function setupAnalysis(){
  const buttons=['focus-boxes','pair-read','case-run','response-read'].map($);
  const notice=$('analysis-status'),report=$('analysis-report'),save=$('analysis-save');
  async function run(tool,read){
    const current=session;
    buttons.forEach(b=>b.disabled=true);
    save.disabled=true;
    report.textContent='';
    notice.textContent=ui('分析中…');
    try{
      if(!current)throw Error(ui('请先启动投屏'));
      const args=read();
      if(tool==='mirror_run_case')notice.textContent=ui('执行中 · ')+(args.title||args.steps?.[0]?.label||ui('未命名用例'));
      const value=await window.diagnostics.requestTest(tool,args);
      if(tool==='mirror_run_case')window.diagnostics.refresh();
      notice.textContent=tool==='mirror_run_case'?
        value.title+' · '+(value.passed?ui('通过'):ui('未通过'))+' · '+value.succeeded+'/'+value.total+' · '+value.elapsed_ms+' ms':
        tool==='mirror_response'?(value.matched?ui('操作到收帧 ')+value.operation_to_bridge_ms+ui(' ms · 到显示 ')+value.operation_to_display_ms+' ms':ui('等待超时')):
        tool==='mirror_visual_focus'?ui('找到 ')+value.count+ui(' 个候选框'):
          ui('副屏收帧时间 − 主屏收帧时间  ')+value.secondary_minus_main_ms+' ms';
      report.textContent=JSON.stringify(value,null,2);
      save.disabled=false;
    }catch(e){notice.textContent=e.message;}
    finally{buttons.forEach(b=>b.disabled=false);}
  }
  buttons[0].onclick=()=>run('mirror_visual_focus',()=>({color:$('highlight').value,tolerance:$('highlight-tol').valueAsNumber}));
  buttons[1].onclick=()=>run('mirror_sync_displays',()=>({display_id:$('pair-id').valueAsNumber}));
  buttons[2].onclick=()=>run('mirror_run_case',()=>JSON.parse($('case-plan').value));
  buttons[3].onclick=()=>run('mirror_response',()=>{
    const step=JSON.parse($('case-plan').value).steps?.[0],op=$('response-id').value.trim();
    if(!step||!op)throw Error(ui('请填写操作编号和第一步条件'));
    const {label,...options}=step;
    return {...options,after_operation:op};
  });
  $('case-copy').onclick=async()=>{
    try{await navigator.clipboard.writeText($('case-plan').value);notice.textContent=ui('用例已复制');}
    catch{ $('case-plan').select();notice.textContent=ui('已选中用例，请复制'); }
  };
  save.onclick=async()=>{
    let safe;
    try{safe=await api('/reports/safe',{report:JSON.parse(report.textContent)});}
    catch(e){notice.textContent=e.message;return;}
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([JSON.stringify(safe,null,2)],{type:'application/json'}));
    a.download='android-copilot-report-'+Date.now()+'.json';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  };
}
setupAnalysis();
