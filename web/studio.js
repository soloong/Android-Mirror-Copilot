'use strict';
function navigationPlan(input){
  const keys={上:19,下:20,左:21,右:22,确定:23,确认:23,返回:4,菜单:82};
  const parts=input.trim().replace(/[。！]$/,'').split(/后等待|并等待|，等待/);
  const text=parts[1]?.trim();
  if(parts.length>2 || (parts.length===2&&!text) || input.length>200)throw Error('请检查等待文字');
  const steps=[];
  for(const word of parts[0].split(/(?:[，,、。\s]|然后|接着|再)+/)){
    const m=/^(?:按|向|往)?(上|下|左|右|确定|确认|返回|菜单)(?:键|移动)?(?:([一二两三四五六七八1-8])次)?$/.exec(word);
    if(!m)throw Error('无法解析「'+word+'」，请按示例输入');
    const count=m[2]?(Number(m[2])||' 一二三四五六七八'.indexOf(m[2].replace('两','二'))):1;
    if(count+steps.length>8)throw Error('最多连续 8 步');
    for(let i=0;i<count;i++)steps.push({key:keys[m[1]],condition:'change'});
  }
  if(text)Object.assign(steps[steps.length-1],{condition:'text',text});
  return steps;
}
if(typeof module!=='undefined')module.exports={navigationPlan};
else (()=>{
  const layer=document.createElement('canvas'), pen=layer.getContext('2d');
  layer.id='watch-layer';layer.hidden=true;$('viewport').append(layer);
  const sample=document.createElement('canvas'), grid=sample.getContext('2d',{willReadFrequently:true});
  const history=$('watch-history'), preview=$('watch-preview'), note=$('watch-state');
  let enabled=false,version,previous,last,started,drag,focus,marks=[],points=[],route=[],captures=[],seen=new Set();
  function align(){
    if(!enabled)return;
    Object.assign(layer.style,{width:canvas.offsetWidth+'px',height:canvas.offsetHeight+'px',
      left:canvas.offsetLeft+'px',top:canvas.offsetTop+'px'});
  }
  const resize=new ResizeObserver(align);
  resize.observe(canvas);resize.observe($('viewport'));
  function draw(){
    if(!enabled)return;
    const scale=Math.max(1,canvas.width/500);
    pen.clearRect(0,0,canvas.width,canvas.height);
    pen.lineWidth=scale;
    pen.strokeStyle='#ffc147';
    for(const box of marks)pen.strokeRect(...box);
    if(drag)pen.strokeRect(...drag);
    pen.strokeStyle='#52ffb8';
    if(focus)pen.strokeRect(...focus);
    for(const [path,color] of [[route,'#52ffb8'],[points,'#ff588f']]){
      pen.fillStyle=pen.strokeStyle=color;
      path.forEach(({x,y,action},i)=>{
        pen.beginPath();
        if(i&&action!==0){pen.moveTo(path[i-1].x,path[i-1].y);pen.lineTo(x,y);pen.stroke();}
        pen.beginPath();pen.arc(x,y,scale*1.6,0,Math.PI*2);pen.fill();
      });
    }
  }
  function touch({x,y,width,height,action},time=Date.now()){
    if(!enabled||version!==geometryVersion||width!==canvas.width||height!==canvas.height)return;
    x=Math.max(0,Math.min(width-1,Math.trunc(x)));
    y=Math.max(0,Math.min(height-1,Math.trunc(y)));
    points.push({x,y,action,time});points=points.slice(-128);draw();
  }
  function operation(r){
    if(!enabled||r.kind!=='touch'||r.session!==session||r.status!=='sent'||r.detail?.source!=='mcp'||
       r.received_ms<started||seen.has(r.id))return;
    seen.add(r.id);if(seen.size>1500)seen.delete(seen.values().next().value);
    const d=r.detail;
    touch({...d,action:0},r.received_ms);
    touch({...d,x:d.end_x??d.x,y:d.end_y??d.y,action:1},r.finished_ms);
  }
  function show(){
    const item=history.value?captures.find(c=>c.meta.capture_id===history.value):captures[0];
    preview.hidden=!item;
    preview.width=item?.image.width||1;preview.height=item?.image.height||1;
    if(item)preview.getContext('2d').drawImage(item.image,0,0);
  }
  history.onchange=show;
  function clear(){
    marks=[];points=[];route=[];focus=drag=null;started=Date.now();seen.clear();
    layer.classList.remove('marking');draw();
  }
  function watch(on){
    enabled=on;layer.hidden=!on;
    $('watch-toggle').textContent=on?ui('停止并清空'):ui('开始观察');
    $('watch-mark').disabled=$('watch-clear').disabled=!on;
    last=-Infinity;previous=null;version=geometryVersion;
    captures=[];history.length=1;show();clear();note.textContent='';
    if(!on){layer.width=layer.height=sample.width=sample.height=1;return;}
    const size=Math.min(1,1440/Math.max(canvas.width,canvas.height));
    layer.width=Math.ceil(canvas.width*size);layer.height=Math.ceil(canvas.height*size);
    pen.setTransform(layer.width/canvas.width,0,0,layer.height/canvas.height,0,0);align();
    const k=Math.min(1,240/Math.max(canvas.width,canvas.height));
    sample.width=Math.max(1,Math.round(canvas.width*k));sample.height=Math.max(1,Math.round(canvas.height*k));
    frame();
  }
  function frame(){
    if(!enabled)return;
    try{
      if(version!==geometryVersion)return watch(true);
      const now=performance.now();
      if(now-last<60)return;
      last=now;
      const {width:w,height:h}=sample, W=canvas.width,H=canvas.height;
      grid.drawImage(canvas,0,0,w,h);
      const current=grid.getImageData(0,0,w,h);
      const cells={data:current.data,cols:w,rows:h,box:[0,0,W,H]};
      const diff=previous?compareCells(previous,cells,[],24):{ratio:1,changed_box:null};
      previous=cells;
      const found=components(current,[0,0,w,h],{color:$('highlight').value,
        tolerance:Math.min(255,Math.max(0,Number($('highlight-tol').value))),min_size:4,limit:1});
      const box=found.unique?found.candidates[0].box.map((n,i)=>Math.round(n*(i%2?H/h:W/w))):null;
      const moved=String(box)!==String(focus);
      if(moved){
        focus=box;
        if(box){
          route.push({x:box[0]+(box[2]>>1),y:box[1]+(box[3]>>1),time:shownFrame.displayed_ms});
          route=route.slice(-32);
        }
        draw();
      }
      if(!moved&&diff.ratio<Math.min(100,Math.max(.01,Number($('watch-percent').value)||.4))/100)return;
      const meta={capture_id:crypto.randomUUID(),...shownFrame,width:W,height:H,...diff,focus_candidate:box};
      const thumb=captures.length===24?captures.pop().image:document.createElement('canvas'), ratio=Math.min(1,480/Math.max(W,H));
      thumb.width=Math.max(1,Math.round(W*ratio));thumb.height=Math.max(1,Math.round(H*ratio));
      thumb.getContext('2d').drawImage(canvas,0,0,thumb.width,thumb.height);
      captures.unshift({meta,image:thumb});
      history.add(new Option(new Date(meta.displayed_ms).toLocaleTimeString()+' · #'+rendered+' · '+(diff.ratio*100).toFixed(1)+'%',meta.capture_id),1);
      if(history.length>25)history.remove(25);
      note.textContent=captures.length+ui(' 张 · 绿色为高亮候选，粉色为工具触控');
      show();
    }catch(e){watch(false);note.textContent=e.message;}
  }
  function read({limit=8,capture_id}={}){
    if(!enabled)return {timeline:{enabled:false,captures:[]}};
    const item=capture_id&&captures.find(c=>c.meta.capture_id===capture_id);
    if(capture_id&&!item)throw Error(ui('该画面已过期'));
    return {timeline:{enabled,session,captures:(item?[item]:captures.slice(0,limit)).map(c=>c.meta),
      focus_candidates:route,touches:points,annotations:marks},data:item?.image.toDataURL('image/jpeg',.82).split(',')[1]};
  }
  $('watch-toggle').onclick=()=>{
    if(!session||!rendered){note.textContent=ui('请先启动投屏');return;}
    watch(!enabled);
  };
  $('watch-clear').onclick=clear;
  $('watch-mark').onclick=()=>{if(pointer===null)layer.classList.toggle('marking');};
  function locationOf(e){
    const r=layer.getBoundingClientRect();
    return [[e.clientX-r.left,r.width,canvas.width],[e.clientY-r.top,r.height,canvas.height]]
      .map(([n,size,max])=>Math.max(0,Math.min(max-1,Math.floor(n*max/size))));
  }
  layer.onpointerdown=e=>{
    if(!e.isPrimary)return;
    layer.setPointerCapture(e.pointerId);drag=[...locationOf(e),0,0];
  };
  layer.onpointermove=e=>{
    if(!drag||!e.isPrimary)return;
    const [x,y]=locationOf(e);drag[2]=x-drag[0];drag[3]=y-drag[1];draw();
  };
  layer.onpointerup=e=>{
    if(!drag||!e.isPrimary)return;
    layer.onpointermove(e);
    const [x,y,w,h]=drag;
    if(w&&h)marks.push([Math.min(x,x+w),Math.min(y,y+h),Math.abs(w),Math.abs(h)]);
    marks=marks.slice(-16);drag=null;layer.classList.remove('marking');draw();
  };
  layer.onpointercancel=()=>{drag=null;layer.classList.remove('marking');draw();};

  const input=$('plan-input'),output=$('plan-result'),run=$('plan-run'),listen=$('listen');
  let plan,busy=false,recognition;
  input.oninput=()=>{plan=null;run.disabled=true;output.textContent='';};
  $('plan-preview').onclick=()=>{
    input.oninput();
    try{
      const steps=navigationPlan(input.value);
      const labels={19:ui('上'),20:ui('下'),21:ui('左'),22:ui('右'),23:ui('确定'),4:ui('返回'),82:ui('菜单')};
      output.textContent=steps.map(s=>labels[s.key]+(s.text?ui(' · 等待「')+s.text+'」':'')).join(' → ');
      if(!session){output.textContent+='\n连接后请重新预览';return;}
      plan={steps,session,revision:window.diagnostics.revision,version:geometryVersion};run.disabled=busy;
    }catch(e){output.textContent=e.message;}
  };
  run.onclick=async()=>{
    if(!plan||busy)return;
    const p=plan;plan=null;run.disabled=true;
    if(session!==p.session||p.revision!==window.diagnostics.revision||geometryVersion!==p.version){
      output.textContent=ui('窗口、控制权或尺寸已变化，请重新预览');return;
    }
    busy=true;output.textContent=ui('执行中，切换到「仅观看」可终止后续步骤');
    try{
      const result=await window.diagnostics.requestTest('mirror_sequence',{steps:p.steps});
      output.textContent=result.completed?ui('全部验证通过'):ui('第 ')+result.stopped_at+ui(' 步停止 · ')+(result.error||ui('验证未通过'));
    }catch(e){output.textContent=e.message;}
    finally{busy=false;plan=null;run.disabled=true;}
  };
  const native=window.webkit?.messageHandlers?.environment;
  const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
  const speech=$('speech-note');
  speech.textContent=native?ui('使用系统离线普通话识别，最长 10 秒'):Speech?ui('浏览器语音服务可能联网，点击后开始识别'):ui('此浏览器不支持语音识别，可使用系统听写');
  listen.disabled=!native&&!Speech;
  function transcript(text,error){
    listen.disabled=false;
    if(error){speech.textContent=error;return;}
    input.value=text;input.oninput();speech.textContent=ui('已填入，请核对后预览');
  }
  listen.onclick=()=>{
    input.oninput();listen.disabled=true;speech.textContent=ui('正在听取普通话指令…');
    if(native){native.postMessage('voice');return;}
    try{
      recognition=new Speech();recognition.lang='zh-CN';recognition.continuous=false;
      recognition.onresult=e=>transcript(e.results[0][0].transcript);
      recognition.onerror=e=>transcript('',e.error);
      recognition.onend=()=>{if(listen.disabled)transcript('',ui('没有识别到指令'));};
      recognition.start();
    }catch(e){transcript('',e.message);}
  };
  function reset(){
    watch(false);input.oninput();recognition?.abort();
    if(native&&listen.disabled)native.postMessage('cancel-voice');
    window.realtime?.stop();
  }
  window.studio={frame,read,reset,touch,operation,transcript};
  window.addEventListener('pagehide',reset);
})();
