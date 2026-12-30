'use strict';
window.replayPanel=(()=>{
  const plan=$('replay-plan'), rounds=$('replay-rounds'), confirm=$('replay-confirm');
  const base=$('replay-base'), output=$('replay-output');
  let scope='', busy=false, recording=false, running=false, lastId;
  const note=value=>{output.textContent=typeof value==='string'?value:JSON.stringify(value,null,2);};
  const call=(name,args)=>window.diagnostics.requestTest('mirror_'+name,args);
  function update(){
    const blocked=!scope||busy||running;
    if(recording){
      $('profile-start').disabled=true;
      $('profile-now').disabled=true;
      $('profile-package').disabled=true;
    }
    $('capture-begin').disabled=blocked||recording;
    $('capture-end').disabled=blocked||!recording;
    $('replay-go').disabled=blocked||recording||!confirm.checked;
    $('replay-compare').disabled=blocked;
    for(const field of [plan,rounds,base,confirm,$('replay-import'),$('replay-clear')])field.disabled=blocked||recording;
    $('replay-save').disabled=blocked||!plan.value;
  }
  function render(next,active,run){
    if(scope!==next){
      scope=next;
      recording=false;
      confirm.checked=false;
      base.value=plan.value=$('replay-files').value='';
      note('');
      lastId=null;
    }
    running=active;
    if(run?.regression && lastId!==run.run_id+run.state+run.regression.sent){
      lastId=run.run_id+run.state+run.regression.sent;
      note({run_id:run.run_id,...run.regression,error:run.error,comparison:run.comparison});
    }
    update();
  }
  async function load(file){
    if(!file||file.size>4194304)throw Error('Expected JSON ≤ 4 MiB');
    return JSON.parse(await file.text());
  }
  function edit(){confirm.checked=false;update();}
  for(const field of [plan,rounds,base,$('profile-package'),$('profile-archive')])field.addEventListener('input',edit);
  confirm.onchange=update;
  $('replay-clear').onclick=()=>{base.value='';edit();};
  $('replay-import').onclick=()=>$('replay-file').click();
  $('replay-file').onchange=async e=>{
    const current=scope;
    try{
      const value=await load(e.target.files[0]);
      if(current!==scope)return;
      plan.value=JSON.stringify(value,null,2);
      $('profile-package').value=value.package||'';
      edit();
    }catch(err){note(err.message);}
    finally{e.target.value='';}
  };
  $('replay-save').onclick=()=>{
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([plan.value],{type:'application/json'}));
    a.download='replay.json';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  };
  async function act(action){
    const current=scope,pkg=$('profile-package').value.trim();
    busy=true;
    update();
    try{
      if(action==='capture-begin'){
        const result=await call('case_record_start',{package:pkg});
        if(scope!==current)return;
        recording=true;
        confirm.checked=false;
        note(result);
      }else if(action==='capture-end'){
        recording=false;
        const result=await call('case_record_stop',{});
        if(scope!==current)return;
        plan.value=JSON.stringify(result.plan,null,2);
        note(ui('生成用例')+' × '+result.plan.steps.length);
      }else if(action==='replay-go'){
        const options={plan:JSON.parse(plan.value),rounds:Number(rounds.value),confirm:confirm.checked,
          archive:$('profile-archive').checked};
        confirm.checked=false;
        if(options.plan.package!==pkg)throw Error('Package mismatch');
        if(base.files.length)options.baseline=(await load(base.files[0])).baseline;
        if(base.files.length&&!options.baseline)throw Error('Missing baseline');
        if(scope!==current)return;
        const result=await call('regression_start',options);
        if(scope===current)window.followProfile(result);
      }else{
        const files=[...$('replay-files').files];
        if(files.length<2||files.length>8)throw Error('2–8 JSON');
        const baselines=[];
        for(const file of files)baselines.push((await load(file)).baseline);
        if(scope!==current)return;
        const result=await call('regression_compare',{baselines});
        if(scope===current)note(result);
      }
    }catch(error){if(scope===current)note(error.message);}
    finally{busy=false;update();}
  }
  for(const key of ['capture-begin','capture-end','replay-go','replay-compare'])$(key).onclick=()=>act(key);
  return {render};
})();
