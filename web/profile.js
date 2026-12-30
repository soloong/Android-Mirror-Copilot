'use strict';
(()=>{
  const el = key => $('profile-'+key);
  const inputs = [...el('panel').querySelectorAll('input')];
  const message = text => { el('message').textContent = text; };
  const call = (action, args) => window.diagnostics.requestTest('mirror_profile_'+action, args);
  let run = null, scope = '', busy = false, timer, seen;
  function render(profileId) {
    const allowed = session && window.diagnostics.canControl() &&
      document.querySelector('[data-owner="test"]').getAttribute('aria-pressed')==='true' &&
      document.querySelector('[data-grant="shell"]').checked;
    const next = allowed ? session+'-'+window.diagnostics.revision : '';
    if (scope!==next) {
      clearTimeout(timer);
      scope=next;
      seen=null;
      run=null;
      el('details').textContent='';
      el('stats').replaceChildren();
      el('archive').checked=false;
      el('trace').value=0;
      message('');
    }
    // A run can also start from a Full MCP client or the CLI.
    if (allowed && !busy && profileId && profileId!==seen && el('panel').open) {
      clearTimeout(timer);
      seen=profileId;
      run={run_id:profileId,state:'running'};
      poll();
    }
    const active = run?.state==='running';
    el('hint').hidden=!!allowed;
    for(const field of inputs) field.disabled=busy||active||!allowed;
    window.replayPanel?.render(scope,active||busy,run);
    el('trace').disabled=busy||active||!allowed||!el('archive').checked;
    el('start').disabled=el('now').disabled=busy||active||!allowed;
    el('stop').disabled=busy||!active;
    el('json').disabled=el('html').disabled=busy||!run||active;
  }
  function display(result) {
    const row=result.latest||result;
    const cells=[['CPU',row.cpu_pct,'%'],['PSS',row.pss_kb,' KiB'],['RSS',row.rss_kb,' KiB'],
      [ui('线程'),row.threads,''],['HWUI FPS',row.fps,''],['Jank',row.jank_pct,'%']];
    el('stats').replaceChildren(...cells.map(([name,value,unit])=>{
      const item=document.createElement('div'), number=document.createElement('strong');
      item.textContent=name;
      number.textContent=value==null?'—':value+unit;
      item.append(number);
      return item;
    }));
    el('details').textContent=JSON.stringify(result,null,2);
    message(run ? [run.state,run.regression?.verdict,'× '+run.count,ui('异常')+' '+run.incidents.length,run.error,
      run.trace.analysis,run.archive_error||run.archive].filter(Boolean).join(' · ') : 'PID '+(row.pid??'—'));
  }
  async function poll() {
    const id=run?.run_id;
    try {
      const result=await call('status',{run_id:id});
      if(run?.run_id!==id)return;
      run=result;
      el('package').value=result.package;
      display(result);
      render();
      if(run.state==='running')timer=setTimeout(poll,1500);
    } catch(error) {
      if(run?.run_id!==id)return;
      message(error.message);
      if(run.state==='running')timer=setTimeout(poll,3000);
    }
  }
  async function action(key) {
    busy=true;
    render();
    const current=scope, pkg=el('package').value.trim();
    try {
      if(key==='start'){
        const options={package:pkg,seconds:Number(el('seconds').value),interval_s:Number(el('interval').value),
          trace_seconds:Number(el('trace').value),archive:el('archive').checked};
        const result=await call('start',options);
        if(current!==scope)return;
        seen=result.run_id;
        run=result;
        message(ui('正在采样…'));
        poll();
      } else if(key==='now'){
        const result=await window.diagnostics.requestTest('mirror_runtime',{package:pkg});
        if(current===scope){run=null;display(result);}
      } else if(key==='stop'){
        await call('stop',{run_id:run.run_id});
      } else {
        const result=await call('report',{run_id:run.run_id,format:key});
        if(current!==scope)return;
        const blob=new Blob([key==='html'?result.html:JSON.stringify(result,null,2)],
          {type:key==='html'?'text/html':'application/json'});
        const link=document.createElement('a');
        link.href=URL.createObjectURL(blob);
        link.download='profile-'+run.run_id+'.'+key;
        link.click();
        setTimeout(()=>URL.revokeObjectURL(link.href),10000);
      }
    } catch(error) { message(error.message); }
    finally { busy=false;render(); }
  }
  for(const key of ['now','start','stop','json','html'])el(key).onclick=()=>action(key);
  el('archive').onchange=()=>{
    if(!el('archive').checked)el('trace').value=0;
    render();
  };
  el('panel').ontoggle=()=>render();
  window.followProfile=result=>{
    if(!scope)return;
    clearTimeout(timer);
    run=result;
    seen=run.run_id;
    render();
    poll();
  };
  window.renderProfile=render;
  render();
})();
