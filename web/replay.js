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
      $('lab-input').value=$('lab-result').textContent=junit='';
      $('lab-save').disabled=true;
      recording=false;
      confirm.checked=false;
      base.value=plan.value=$('replay-files').value='';
      note('');
      lastId=null;
    }
    running=active;
    if(run?.regression && lastId!==run.run_id+run.state+run.regression.sent){
      lastId=run.run_id+run.state+run.regression.sent;
      note({run_id:run.run_id,...run.regression,error:run.error,comparison:run.comparison,environments:run.environments,restored:run.restored,evidence:run.evidence_zip||run.evidence_error});
    }
    update();
  }
  async function load(file){
    if(!file||file.size>4194304)throw Error('Expected JSON ≤ 4 MiB');
    return JSON.parse(await file.text());
  }
  function edit(){confirm.checked=false;update();}
  for(const field of [plan,rounds,base,$('replay-video'),$('replay-matrix'),$('profile-package'),$('profile-archive')])field.addEventListener('input',edit);
  confirm.onchange=update;
  $('replay-clear').onclick=()=>{base.value='';edit();};
  $('replay-import').onclick=()=>$('replay-file').click();
  $('replay-file').onchange=async e=>{
    const current=scope;
    try{
      const value=await load(e.target.files[0]);
      if(current!==scope)return;
      plan.value=JSON.stringify(value,null,2);
      $('profile-package').value=value.package?.android||value.package||'';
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
        const result=await call('case_record_start',{package:pkg,semantic:$('capture-semantic').checked});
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
          matrix:$('replay-matrix').checked,video:$('replay-video').checked,archive:$('profile-archive').checked};
        confirm.checked=false;
        if((options.plan.package?.android||options.plan.package)!==pkg)throw Error('Package mismatch');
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
  let junit='';
  async function review(mode){
    const current=scope;
    const input=$('lab-input').value;
    const preview=$('lab-result');
    $('lab-save').disabled=true;
    junit='';
    try{
      let args;
      if(mode==='maestro')args={operation:mode,source:input};
      else if(mode==='evidence'){
        const files=[...$('replay-files').files];
        if(!files.length||files.length>8)throw Error('Select 1–8 JSON reports');
        const reports=[];
        for(const file of files){
          const {state,error,regression,checkpoints,checkpoint_keys,steps,verdict,step}=await load(file);
          reports.push({state,error,regression,checkpoints,checkpoint_keys,steps,verdict,step});
        }
        args={operation:mode,reports};
      }else args=JSON.parse(input);
      if(scope!==current)return;
      const result=await call('case_lab',args);
      if(scope!==current)return;
      preview.textContent=result.markdown||JSON.stringify(result,null,2);
      junit=result.junit||'';
      $('lab-save').disabled=!junit;
      if(result.review_required&&result.plan){
        confirm.checked=false;
        plan.value=JSON.stringify(result.plan,null,2);
        $('profile-package').value=result.plan.package?.android||result.plan.package;
        edit();
      }
    }catch(error){preview.textContent=error.message;}
  }
  for(const key of ['maestro','preview','evidence'])$('lab-'+key).onclick=()=>review(key);
  $('lab-save').onclick=()=>{
    if(!junit)return;
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([junit],{type:'application/xml'}));
    link.download='junit.xml';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),10000);
  };
  return {render};
})();
