'use strict';
(()=>{
  const el=id=>$('ae-'+id), dialog=$('assertions'), image=el('image');
  const frozen=document.createElement('canvas'),ctx=frozen.getContext('2d',{willReadFrequently:true});
  const brush=image.getContext('2d'),status=text=>el('message').textContent=text;
  const names={ocr:'OCR',ui:ui('控件'),color:ui('颜色'),png:ui('模板'),reference:ui('变化')};
  const defaults={ocr:{ocr:''},ui:{ui:'',field:'resource-id',source:'activity_views'},
    color:{color:'#ffffff',tolerance:16,min_pixels:1},png:{png_base64:'',tolerance:16},reference:{reference_id:'',tolerance:8,min_pixels:1}};
  const newStep=()=>({label:'',mode:'all',timeout_ms:5000,conditions:[{ocr:''}]});
  let plan={steps:[newStep()]},s=0,i=0,selection=null,anchor=null,origin=null,geometry,report,evidence,busy=false;
  const step=()=>plan.steps[s],item=()=>step().conditions[i];
  function kind(c=item()){
    return 'ocr' in c?'ocr':'ui' in c?'ui':'color' in c?'color':'reference_id' in c?'reference':'png';
  }
  const request=(tool,args)=>window.diagnostics.requestTest(tool,args);
  const yes=v=>v?'yes':'no';
  function draw(){
    brush.drawImage(frozen,0,0);
    const box=anchor?selection:item().box;
    if(box && kind()!=='ui'){
      brush.lineWidth=Math.max(2,image.width/360);
      brush.strokeStyle='#46f0cc';
      brush.strokeRect(...box);
      el('area').textContent=box.join(' · ');
    }else el('area').textContent=kind()==='ui'?ui('整个控件树'):ui('全屏');
  }
  function capture(){
    if(!session||!rendered)throw Error(ui('可离线编辑 · 取样和验证请先启动投屏'));
    origin=session;geometry=geometryVersion;
    frozen.width=image.width=canvas.width;frozen.height=image.height=canvas.height;
    ctx.drawImage(canvas,0,0);
    el('device').textContent=activeSerial||ui('当前设备');
    el('size').textContent=image.width+' × '+image.height;
    anchor=selection=null;
    draw();
  }
  function options(node,items){
    node.replaceChildren(...items.map((text,n)=>new Option(text,n)));
  }
  function tabs(){
    options(el('steps'),plan.steps.map((t,n)=>(n+1)+' · '+(t.label||ui('未命名步骤'))));
    el('steps').value=s;
    el('list').replaceChildren(...step().conditions.map((c,n)=>{
      const b=document.createElement('button');
      b.textContent=(n+1)+' · '+names[kind(c)]+' · '+(c.absent?ui('不存在 '):'')+(c.ocr||c.ui||c.color||'');
      b.setAttribute('aria-pressed',String(i===n));
      b.onclick=()=>{i=n;render();};
      return b;
    }));
  }
  el('title').oninput=()=>{plan.title=el('title').value;};
  function render(){
    el('title').value=plan.title||'';
    const c=item(),t=step(),k=kind();
    tabs();
    for(const node of dialog.querySelectorAll('[data-kind]'))node.hidden=!node.dataset.kind.split(' ').includes(k);
    const vals={label:t.label||'',timeout:t.timeout_ms??3000,mode:t.mode||'all',type:k,
      absent:yes(c.absent),exact:yes(c.exact),query:c.ocr||c.ui||'',score:c.min_score??'',
      field:c.field||'resource-id',source:c.source||(['text','content-desc'].includes(c.field)?'uiautomator':'activity_views'),
      focus:c.focused??'',color:'#'+(c.color||'ffffff').replace('#',''),tol:c.tolerance??0,min:c.min_pixels??1,
      failure:plan.stop_on_failure===false?'continue':'stop'};
    for(const [id,v] of Object.entries(vals))el(id).value=v;
    el('source').disabled=['text','content-desc'].includes(c.field);
    el('delete').disabled=t.conditions.length===1;
    el('remove').disabled=plan.steps.length===1;
    el('add').disabled=t.conditions.length>=8;
    el('plus').disabled=plan.steps.length>=10;
    el('clear').hidden=k==='ui';el('crop').hidden=k!=='png';
    el('ref').textContent=c.reference_id?ui(' 已设置 · 仅本次投屏有效'):ui(' 仅在当前投屏有效');
    el('template').textContent=c.template_id?ui('存帧模板 · 仅本次投屏有效'):ui('尚未截取模板');
    if(c.png_base64){
      const thumb=new Image();
      thumb.alt=ui('已截取模板');thumb.src='data:image/png;base64,'+c.png_base64;
      el('template').replaceChildren(thumb);
    }
    el('tip').textContent={ocr:ui('拖动限定识别范围，按文字框中心判断。点击「读取候选」可选取当前投屏文字。'),
      ui:ui('控件树独立读取，不使用图像位置。每步只能选择一种树来源。'),
      color:ui('单击快照吸取颜色，拖动限定搜索区域。操作不会发送到设备。'),
      png:ui('拖框后点击「截取模板」。截取后默认全屏查找，可再拖框限制范围。'),
      reference:ui('先将当前投屏保存为基准，再验证变化像素数。切换会话后需重新取帧。')}[k];
    options(el('choices'),[ui('从当前画面选择')]);
    draw();
  }
  function sync(){
    $('case-plan').value=JSON.stringify(plan,null,2);
    delete $('case-plan').dataset.modified;
  }
  function update(id,fn){
    el(id).oninput=()=>{fn(el(id).value);tabs();sync();};
  }
  update('label',v=>step().label=v);
  update('timeout',v=>step().timeout_ms=Number(v));
  update('mode',v=>step().mode=v);
  update('query',v=>item()[kind()]=v);
  update('score',v=>v===''?delete item().min_score:item().min_score=Number(v));
  update('color',v=>item().color=v);
  update('min',v=>item().min_pixels=Number(v));
  update('tol',v=>item().tolerance=Number(v));
  update('absent',v=>item().absent=v==='yes');
  update('exact',v=>item().exact=v==='yes');
  update('focus',v=>v===''?delete item().focused:item().focused=v==='true');
  update('failure',v=>plan.stop_on_failure=v==='stop');
  el('field').onchange=()=>{
    item().field=el('field').value;
    if(['text','content-desc'].includes(item().field))item().source='uiautomator';
    item().ui='';render();
  };
  el('source').onchange=()=>{item().source=el('source').value;render();};
  el('steps').onchange=()=>{s=Number(el('steps').value);i=0;render();};
  el('type').onchange=()=>{step().conditions[i]={...defaults[el('type').value]};render();};
  el('plus').onclick=()=>{s=plan.steps.push(newStep())-1;i=0;render();};
  el('remove').onclick=()=>{plan.steps.splice(s,1);s=Math.max(0,s-1);i=0;render();};
  el('add').onclick=()=>{i=step().conditions.push({ocr:''})-1;render();};
  el('delete').onclick=()=>{step().conditions.splice(i,1);i=Math.max(0,i-1);render();};
  el('clear').onclick=()=>{delete item().box;draw();};
  function point(e){
    const r=image.getBoundingClientRect();
    return [Math.max(0,Math.min(image.width-1,Math.floor((e.clientX-r.left)*image.width/r.width))),
      Math.max(0,Math.min(image.height-1,Math.floor((e.clientY-r.top)*image.height/r.height)))];
  }
  image.onpointerdown=e=>{
    if(!origin||kind()==='ui'||busy||!e.isPrimary)return;
    anchor=point(e);selection=null;image.setPointerCapture(e.pointerId);
  };
  image.onpointermove=e=>{
    if(!anchor)return;
    const [x,y]=anchor,[u,v]=point(e);
    selection=[Math.min(x,u),Math.min(y,v),Math.abs(x-u)+1,Math.abs(y-v)+1];draw();
  };
  image.onpointerup=e=>{
    if(!anchor)return;
    image.onpointermove(e);
    if(selection[2]<=2 && selection[3]<=2 && kind()==='color'){
      const rgb=ctx.getImageData(...anchor,1,1).data;
      item().color='#'+Array.from(rgb.slice(0,3),v=>v.toString(16).padStart(2,'0')).join('');
      el('color').value=item().color;tabs();
    }else item().box=selection;
    anchor=null;draw();
  };
  image.onpointercancel=()=>{anchor=null;draw();};
  el('crop').onclick=()=>{
    const b=item().box;
    if(!origin||!b||Math.max(...b.slice(2))>512)return status(ui('请先框选不超过 512 × 512 的模板'));
    const tmp=document.createElement('canvas');
    tmp.width=b[2];tmp.height=b[3];tmp.getContext('2d').drawImage(frozen,...b,0,0,b[2],b[3]);
    const data=tmp.toDataURL('image/png').split(',')[1];
    if(data.length>110000)return status(ui('模板过大，请缩小框选范围'));
    delete item().template_id;delete item().template_box;delete item().box;
    item().png_base64=data;render();status(ui('已截取模板 · ')+b[2]+' × '+b[3]);
  };
  function download(name,value){
    const link=document.createElement('a');
    link.download=name;link.href=typeof value==='string'?value:URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'}));
    link.click();setTimeout(()=>URL.revokeObjectURL(link.href),10000);
  }
  function load(data){
    if(!Array.isArray(data?.steps)||!data.steps.length||data.steps.length>10||
       data.steps.some(t=>!Array.isArray(t?.conditions)||!t.conditions.length||t.conditions.length>8||
       t.conditions.some(c=>!c||typeof c!=='object'||(c.color!=null&&typeof c.color!=='string')||
       (c.box&&(!Array.isArray(c.box)||c.box.length!==4||!c.box.every(Number.isInteger))))))
      throw Error(ui('用例格式无效'));
    check(data);
    plan=data;s=i=0;render();sync();
  }
  function check(data){
    if('title' in data && (typeof data.title!=='string'||data.title.length>100))throw Error(ui('用例标题限 100 字'));
    for(const t of data.steps){
      for(const c of t.conditions){
        if(![c.ocr,c.ui,c.color,c.template_id,c.png_base64,c.reference_id].some(v=>typeof v==='string'&&v.trim()))
          throw Error(ui('请补全目标内容、模板或基准帧'));
      }
    }
    for(const t of data.steps){
      for(const c of t.conditions){
        if(c.box && (c.box.some(n=>n<0)||!c.box[2]||!c.box[3]))throw Error(ui('选区无效，请重新框选'));
        if('min_pixels' in c && (!Number.isInteger(c.min_pixels)||c.min_pixels<1))throw Error(ui('最少像素应为正整数'));
        if('tolerance' in c && (!Number.isInteger(c.tolerance)||c.tolerance<0||c.tolerance>255))throw Error(ui('容差应为 0–255 的整数'));
        if('min_score' in c && !(c.min_score>=0&&c.min_score<=1))throw Error(ui('置信度应在 0 到 1 之间'));
      }
    }
    if(data.steps.some(t=>!Number.isInteger(t.timeout_ms??3000)||(t.timeout_ms??3000)<100||(t.timeout_ms??3000)>15000))
      throw Error(ui('每步超时应为 100–15000 毫秒'));
    if(data.steps.reduce((n,t)=>n+(t.timeout_ms??3000),0)>30000)throw Error(ui('总超时不能超过 30 秒'));
    if(new Blob([JSON.stringify(data)]).size>125000)throw Error(ui('用例过大，请缩小模板或拆分用例'));
  }
  function action(id,fn){
    el(id).onclick=async()=>{
      if(busy)return;
      busy=true;el('fields').inert=true;
      for(const button of dialog.querySelectorAll('button:not(:disabled)')){button.disabled=true;button.dataset.pending='1';}
      status(ui('正在处理…'));
      try{
        if(id!=='refresh' && (session!==origin||geometry!==geometryVersion))throw Error(ui('投屏或尺寸已变化，请更新画面'));
        await fn();
      }catch(error){status(error.message);}
      finally{
        busy=false;el('fields').inert=false;
        for(const b of dialog.querySelectorAll('[data-pending]')){b.disabled=false;delete b.dataset.pending;}
        el('export').disabled=!report;
      }
    };
  }
  action('refresh',()=>{capture();status(ui('画面已更新'));});
  action('base',async()=>{
    const value=await request('mirror_compare',{});
    item().reference_id=value.frame_id;el('ref').textContent=ui(' 已设置 · 仅本次投屏有效');status(ui('基准帧已保存'));
  });
  action('read',async()=>{
    const c=item(),ocr=kind()==='ocr';
    options(el('choices'),[ui('从当前画面选择')]);
    const value=ocr?await request('mirror_inspect',{source:'none',incremental:false}):
      await request('mirror_ui_state',{source:el('source').value==='activity_views'?'activity_views':'auto'});
    if(ocr && value.black_frame)throw Error(ui('主屏为近黑画面，请检查设备是否亮屏'));
    if(!ocr && value.source!==el('source').value)throw Error(ui('系统控件树不可用，可切换到 Activity 资源 ID'));
    const field=c.field||'resource-id';
    const values=[...new Set((ocr?value.lines:value.nodes).map(n=>ocr?n.text:n[field]).filter(v=>v&&v.length<=200))];
    options(el('choices'),[ui('请选择目标'),...values]);
    el('choices').onchange=()=>{
      const v=values[Number(el('choices').value)-1];
      if(v){el('query').value=v;el('query').oninput();}
    };
    status(ui('读取到 ')+values.length+ui(' 项')+(value.truncated?ui(' · 显示部分候选'):''));
  });
  function results(value){
    report=value;el('results').replaceChildren();
    for(const row of value.steps){
      const div=document.createElement('div');div.className=row.matched?'pass':'fail';
      div.textContent=(row.matched?ui('通过'):ui('未通过'))+' · '+(row.label||ui('步骤 ')+row.index)+' · '+row.elapsed_ms+' ms';
      row.checks?.forEach((c,n)=>{
        const detail=document.createElement('small');
        detail.textContent=(c.passed?'✓ ':'× ')+ui('条件 ')+(n+1)+' · '+(c.kind==='ocr'?c.engine+' '+c.count+ui(' 行'):
          c.kind==='ui'?c.source+' '+c.count+ui(' 项'):c.matches?ui('模板 ')+(c.matched?ui('命中'):ui('未命中')):(c.pixels??c.changed_pixels)+ui(' 像素'));
        div.append(detail);
      });
      el('results').append(div);
    }
    window.diagnostics.refresh();
    el('results').scrollIntoView({block:'nearest'});
    status((value.title||ui('用例'))+' · '+(value.passed?ui('通过'):ui('未通过'))+' · '+value.succeeded+'/'+value.total+ui(' · 跳过 ')+value.skipped+' · '+value.elapsed_ms+' ms');
  }
  async function run(single){
    const data=single?{title:plan.title||'',steps:[step()]}:plan;
    status(ui('执行中 · ')+(plan.title||data.steps[0].label||ui('未命名用例')));
    if(!session||!rendered)throw Error(ui('请先启动投屏并等到首帧'));
    check(data);sync();report=evidence=null;el('shot').hidden=true;el('results').replaceChildren();
    const value=await request('mirror_run_case',data);
    results(value);
    if(!value.passed&&el('evidence').checked && session===origin){
      evidence=canvas.toDataURL('image/png');el('shot').hidden=false;
    }
  }
  action('test',()=>run(true));action('run',()=>run(false));
  el('save').onclick=()=>{try{check(plan);sync();download('assertions.json',plan);}catch(e){status(e.message);}};
  el('export').onclick=async()=>{try{download('assertion-report.json',await api('/reports/safe',{report}));}catch(e){status(e.message);}};
  el('shot').onclick=()=>download('after-failure.png',evidence);
  el('import').onclick=()=>el('file').click();
  el('file').onchange=async()=>{
    const file=el('file').files[0];if(!file)return;
    try{
      if(file.size>200000)throw Error(ui('文件过大'));
      load(JSON.parse(await file.text()));status(ui('已载入用例'));
    }catch(e){status(e.message);}
    finally{el('file').value='';}
  };
  el('close').onclick=()=>dialog.close();
  dialog.oncancel=e=>{if(busy)e.preventDefault();};
  dialog.onclose=()=>{
    if(!$('case-plan').dataset.modified)sync();
    evidence=origin=null;el('shot').hidden=true;frozen.width=image.width=1;
  };
  $('case-plan').oninput=()=>$('case-plan').dataset.modified='yes';
  $('open-assertions').onclick=()=>{
    dialog.showModal();
    try{
      report=evidence=null;el('export').disabled=true;el('results').replaceChildren();
      render();
      if($('case-plan').dataset.modified)load(JSON.parse($('case-plan').value));
      capture();status(ui('只读验证 · 不会向设备发送操作'));
    }catch(e){status(e.message);}
  };
})();
