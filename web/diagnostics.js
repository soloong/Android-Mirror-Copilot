'use strict';
class ViewHealth {
  static connection(stream,clientId,serial,session,aborter){
    if(session)return;
    const other=stream?.client_id && stream.client_id!==clientId;
    if(other && stream.connected)return ui('另一窗口正在投屏 · ')+stream.serial;
    if(aborter && !aborter.signal.aborted && !other)
      return ui('正在连接设备 · ')+(stream?.serial===serial && !stream.error ? (stream.phase ? ui(stream.phase) : ui('等待首帧')) : ui('检查设备'));
    if(stream?.connected)return ui('正在同步投屏状态');
  }
  static classify(now,lastPoll,receiving,displayed,stream) {
    if(lastPoll && now-lastPoll>8000)return ui('本机诊断服务暂未响应');
    if(!stream || !stream.connected)return stream?.error?ui('投屏已断开：')+stream.error:ui('投屏未连接 / 已停止');
    if(!receiving)return ui('连接存活，等待当前窗口首帧');
    if(now-receiving>3000)return ui('连接存活 · 暂无新帧（静止画面也可能如此）');
    if(!displayed || now-displayed>3000)return ui('仍在收帧，但当前窗口未显示新帧');
    return ui('正在接收并显示画面');
  }
}

if(typeof document!=='undefined') (()=>{
  const state={owner:null,lastPoll:0,offset:null,rtt:null,bestRtt:Infinity,lastReceive:0,lastDisplay:0,pts:null,
    bridge:null,received:null,display:null,delay:null,records:new Map(),snapshot:null,info:null,polling:false,logSignature:null};
  const time=value=>value===null||value===undefined?ui('未知'):new Date(value).toLocaleTimeString(document.documentElement.lang,{hour12:false})+'.'+String(Math.floor(value)%1000).padStart(3,'0');
  const text=(id,value)=>{$(id).textContent=value;};
  const role=mode=>({user:ui('手动操作中'),test:ui('自动测试中'),readonly:ui('观看中')}[mode]||ui('尚未分配'));
  const target=()=>activeSerial||$('devices').value;
  let grantBusy=false;
  const switches=[...document.querySelectorAll('[data-grant]')];
  for(const box of switches)box.onchange=async()=>{
    const enabled=box.checked,capability=box.dataset.grant;
    grantBusy=true;
    render();
    try{
      const result=await api('/permissions',{session:session||null,serial:target(),capability,enabled});
      state.snapshot.grants=result.grants;
      text('permission-message',enabled?ui('已授权，可随时取消勾选撤销'):ui('已撤销'));
    }catch(e){text('permission-message',e.message);}
    finally{grantBusy=false;render();}
  };
  let shellBusy=false, testBusy=false, pythonBusy=false, commandRun=null;
  const context=()=>({client_id:clientId,owner_revision:state.owner?.revision??0});
  const canControl=()=>Boolean(state.owner && state.owner.client_id===clientId && state.owner.mode!=='readonly');
  function operation(record){
    const old=state.records.get(record.id);
    if(old&&old.status===record.status&&old.marker===record.marker&&old.result===record.result)return;
    state.dirty=true;
    window.studio?.operation(record);state.records.set(record.id,record);while(state.records.size>200)state.records.delete(state.records.keys().next().value);}
  function displayOwnership(){
    const owner=state.owner,mine=owner?.client_id===clientId;
    text('control-state',role(owner?.mode)+(owner?.client_id&&!mine?ui(' · 另一窗口控制，当前窗口仅可观看'):''));
    for(const button of document.querySelectorAll('[data-owner]'))button.setAttribute('aria-pressed',String(mine&&owner?.mode===button.dataset.owner));
    $('control-state').className=canControl()?'owned-'+owner.mode:'owned-readonly';
    for(const button of document.querySelectorAll('[data-key]'))button.disabled=!canControl();
    $('start').disabled=Boolean(aborter)||picking||!target()||!canControl();
    window.keyActions?.changed?.();
    window.dispatchEvent(new Event('device-state'));
  }
  function render(){
    displayOwnership();
    const current=state.snapshot?.case;
    $('case-now').hidden=!current;
    if(current)text('case-now',current.title+' · '+current.state+' '+current.index+'/'+current.total);
    const stream=state.snapshot?.stream, now=Date.now();
    const health=ViewHealth.connection(stream,clientId,activeSerial,session,aborter)
      || ViewHealth.classify(now,state.lastPoll,state.lastReceive,state.lastDisplay,stream);
    text('live-health',state.pollError || health);
    const pythonScript=state.snapshot?.python_script;
    $('python-script-capability').hidden=!pythonScript;
    const grants=state.snapshot?.grants||{};
    for(const box of switches){
      const key=box.dataset.grant;
      if(key==='python')box.parentElement.hidden=!pythonScript;
      if(!grantBusy)box.checked=!!grants[key];
      box.disabled=grantBusy||!canControl()||!target()||picking||!state.snapshot||
        (['files','matrix'].includes(key)&&(!session||state.owner?.mode!=='test'))||(key==='record'&&!session)||(key==='python'&&state.owner?.mode!=='test');
    }
    window.renderProfile?.(state.snapshot?.profile_id);
    const recording=stream?.recording;
    $('record').disabled=recordBusy || !session || !canControl() || !stream?.connected;
    $('record').classList.toggle('active',!!recording?.active);
    $('record').textContent=recording?.active?ui('停止录屏'):grants.record?ui('开始录屏'):ui('授权录屏');
    const info=recording?.active ? (recording.frames?ui('录制中 · ')+recording.frames+ui(' 帧'):ui('等待关键帧…'))
      : recording?.error || (recording?.path?ui('已保存 · ')+recording.path:'');
    text('record-state',recordError || info);
    $('record-state').hidden=!(recordError || info);
    text('adb-shell-target',target() || ui('未选择'));
    $('adb-shell-send').disabled=!grants.shell||picking||shellBusy || !canControl() || !target() || Boolean(aborter && !session);
    const testAvailable=Boolean(session && state.owner?.client_id===clientId && !testBusy);
    $('test-send-keys').disabled=$('test-mark').disabled=!(testAvailable && state.owner.mode==='test');
    $('test-focus').disabled=$('test-tree').disabled=$('test-read-log').disabled=!testAvailable;
    $('commands-run').disabled=$('test-send-keys').disabled;
    $('commands-stop').disabled=!commandRun?.id || commandRun.stopRequested;
    $('python-script-panel').hidden=!pythonScript;
    if(pythonScript){
      text('python-script-name',`脚本 ${pythonScript}`);
      text('python-script-workdir',`工作目录 ${state.snapshot.python_workdir} · 在电脑上执行，最长 60 秒`);
    }
    $('python-script-run').disabled=!grants.python||pythonBusy || !pythonScript || !canControl()
      || state.owner.mode!=='test' || !target() || Boolean(aborter && !session);
    const age=value=>value?((now-value)/1000).toFixed(1)+ui(' 秒前'):ui('未知');
    const queues=state.snapshot?.queues;
    const rows=[['ocr','OCR'],['screenshots',ui('截图')],['pixels',ui('像素')],['secondary',ui('副屏')],['observations',ui('观察')],['timeline',ui('回看')]];
    text('diag-queues',ui('窗口 ')+windowId+(queues?.ocr?'\n'+ui('待处理')+'  '+rows.map(([id,label])=>label+' '+(queues[id]?.pending??0)).join(' · ')+
      '\n'+ui('同帧合并')+'  '+(queues.ocr.merged+queues.screenshots.merged)+ui(' 次'):''));
    text('diag-frame',`${ui("窗口最近收帧")}：${time(state.lastReceive||null)}（${age(state.lastReceive)}）\n${ui("窗口最近显示")}：${time(state.lastDisplay||null)}（${age(state.lastDisplay)}）\n${ui("桥接最近收帧")}：${time(stream?.last_frame_ms)}\n${ui("桥接视频帧数")}：${stream?.frame_count??0}\n${ui("编码 PTS")}：${state.pts??stream?.pts_us??ui('未知')} μs\n${ui("真实采集墙钟时间：协议未提供")}`);
    text('diag-delay',`${ui("本机 API 往返")}：${state.rtt===null?ui('未知'):state.rtt.toFixed(1)+' ms'}\n${ui("桥接收帧 → 当前窗口显示")}：${state.delay===null?ui('未知'):state.delay.toFixed(1)+ui(' ms（估算）')}\n${ui("估算仅包含桥接传输、界面排队与解码；不包含设备采集和编码，不是完整投屏延迟。")}`);
    if(state.dirty){
      state.dirty=false;
      const records=[...state.records.values()].sort((a,b)=>a.sequence-b.sequence).slice(-100);
      const signature=JSON.stringify(records);
      if(signature!==state.logSignature){
        state.logSignature=signature;
        $('operation-list').replaceChildren(...records.reverse().map(record=>{
          const row=document.createElement('tr');
          const detail=JSON.stringify(record.detail);
          for(const value of [record.id,time(record.client_sent_ms),time(record.received_ms),record.kind,detail,`${record.status} · ${record.duration_ms??'…'} ms`,record.marker]){
            const cell=document.createElement('td');cell.textContent=value;row.append(cell);
          }
          row.title=record.result||'';return row;
        }));
      }
    }
    $('diag-sync').checked=Boolean(state.snapshot?.sync_log);
  }
  async function refresh(){
    if(state.polling)return;state.polling=true;
    const begin=Date.now(), clock=performance.now(), abort=new AbortController();
    const deadline=setTimeout(()=>abort.abort(),6000);
    try{
      const result=await api('/diagnostics?since='+(state.snapshot?.revision??''),undefined,{signal:abort.signal});state.pollError=null;
      const rtt=performance.now()-clock, end=Date.now();
      if(rtt<state.bestRtt || state.offset===null){state.bestRtt=rtt;state.offset=result.server_time_ms-(begin+end)/2;}
      state.rtt=rtt;state.lastPoll=end;state.snapshot=result;
      const previous=state.owner;state.owner=result.owner;
      if(previous && (previous.revision!==result.owner.revision || previous.client_id!==result.owner.client_id)){
        window.keyActions?.disconnected(ui('控制权已切换，按键已松开'));
        gestureGeneration++;pointer=null;activeTouch=null;
        text('control-notice',ui('控制权已切换，旧连发已取消；旧请求会被服务端拒绝。'));
      }
      updateOccupied(result.occupied||[]);result.operations.forEach(operation);render();
    }catch(error){state.pollError=ui('本机诊断请求未响应：')+error.message;text('live-health',state.pollError);}finally{clearTimeout(deadline);state.polling=false;}
  }
  async function take(mode,takeover=true){
    try{
      if(canControl())await releaseAllInputs();
      const result=await api('/ownership',{...context(),mode,takeover});
      state.owner=result.owner;window.keyActions?.disconnected(ui('控制权已切换，按键已松开'));
      text('control-notice',ui('已切换为')+role(mode)+ui('；连发和保持按键已释放。')+(result.owner.stream_stopped?ui('跨窗口接管已结束原投屏，请在当前窗口点击启动投屏。'):ui('实体触屏和遥控器不受此限制。')));
      render();await refresh();
    }catch(error){text('control-notice',error.message);await refresh();}
  }
  async function inspect(deep){
    text('diag-info-status',deep?ui('正在拉取已安装 APK 到电脑解析；可能占用传输带宽，可继续查看画面…'):ui('按需读取设备和版本信息…'));
    $('diag-info').disabled=$('diag-apk').disabled=true;
    try{
      const result=await api(deep?'/diagnostics/apk':'/diagnostics/info',{serial:target(),package:$('diag-package').value.trim(),refresh:true});
      state.info=result;
      const labels={serial:ui('设备'),model:ui('型号'),manufacturer:ui('厂商'),android:'Android',sdk:'API',package:ui('包名'),installed:ui('已安装'),version_name:ui('版本'),version_code:ui('版本号'),last_update:ui('设备安装更新时间'),build_time:ui('APK 构建时间'),channel:ui('渠道'),commit:ui('构建 commit'),apk_sha256:'APK SHA-256'};
      const candidate=result.build_time_candidate ? '\n构建时间候选（字段已裁剪，取自 APK 中唯一符合格式的字符串）：'+result.build_time_candidate : '';
      text('diag-info-result',Object.entries(labels).map(([key,label])=>`${label}：${result[key]??ui('未知')}`).join('\n')+candidate+'\n信息采样：'+time(result.sampled_ms)+'\n来源：'+result.build_source);
      text('diag-info-status',ui('读取完成；未公开或被裁剪的字段显示未知。'));
    }catch(error){text('diag-info-status',error.message);}finally{$('diag-info').disabled=$('diag-apk').disabled=false;}
  }
  let recordBusy=false,recordError='';
  $('record').onclick=async()=>{
    if(recordBusy || !session)return;
    if(!state.snapshot?.stream?.recording?.active&&!state.snapshot?.grants?.record){
      const panel=$('permissions-panel');panel.open=true;panel.scrollIntoView({block:'center'});
      panel.querySelector('input').focus();return;
    }
    recordBusy=true;recordError='';render();
    try {
      const stream=state.snapshot.stream;
      const result=await api(stream.recording?.active?'/record/stop':'/record/start',{session});
      if(state.snapshot.stream?.session===stream.session)state.snapshot.stream.recording=result;
    } catch(error) {recordError=error.message;}
    finally {recordBusy=false;render();}
  };
  $('open-capabilities').onclick=()=>$('capabilities').showModal();
  const settings=window.webkit?.messageHandlers?.environment;
  if(settings){
    $('environment').hidden=false;
    $('new-window').hidden=false;
    $('new-window').onclick=()=>settings.postMessage('new-window');
    $('environment').onclick=()=>settings.postMessage('show');
  }
  for(const button of document.querySelectorAll('[data-owner]'))button.onclick=()=>take(button.dataset.owner);
  $('devices').addEventListener('change',render);
  async function requestTest(tool,args) {
    const current=session;
    const reply=await api('/test-action',{session:current,tool,arguments:args});
    if(current!==session)throw Error(ui('投屏已切换'));
    if(reply.error)throw new Error(reply.error.message);
    const result=JSON.parse(reply.result.content[0].text);
    if(reply.result.isError) {
      const sent=Number.isInteger(result.sent)?`已发送 ${result.sent} 键。`:'';
      throw new Error(sent+result.error);
    }
    return result;
  }
  async function testAction(tool, args, format) {
    if(testBusy || !session || state.owner?.client_id!==clientId)return;
    testBusy=true;
    text('test-status',ui('正在执行…'));
    $('test-result').hidden=true;
    render();
    try {
      const result=await requestTest(tool,args);
      text('test-result',format(result));
      $('test-result').hidden=false;
      text('test-status',ui('操作完成'));
      void refresh();
    }catch(error){text('test-status',error.message);}
    finally{testBusy=false;render();}
  }
  $('test-keys-form').onsubmit=event=>{
    event.preventDefault();
    const raw=$('test-keys').value.trim();
    if(!/^\d+(?:[\s,，]+\d+)*$/.test(raw)){
      text('test-status',ui('请输入数字 KeyCode，用空格或逗号分隔。'));
      return;
    }
    const keys=raw.split(/[\s,，]+/).map(Number);
    void testAction('mirror_press_keys',{keys,interval_ms:$('test-interval').valueAsNumber},
      result=>`已向 ${result.serial} 的控制通道发送 ${result.sent} 键\n${result.operations.join('\n')}`);
  };
  function describeView(node){
    return [node.text,node['content-desc'],node['resource-id']||node.class,node.bounds||node.local_bounds]
      .filter(Boolean).join(' · ');
  }
  function formatTestView(result) {
    const focused=result.focused.map(describeView).join('\n')||ui('当前未读到焦点');
    const nodes=result.nodes.map(describeView).join('\n')||ui('当前未读到匹配控件');
    return `来源 ${result.source}\n\n焦点\n${focused}\n\n控件${result.truncated?ui('（显示前 60 项）'):''}\n${nodes}`;
  }
  function inspectTestView(source){
    void testAction('mirror_ui_state',{source,contains:$('test-view-filter').value.trim()},formatTestView);
  }
  $('test-focus').onclick=()=>inspectTestView('activity_views');
  $('test-tree').onclick=()=>inspectTestView('auto');
  $('test-mark').onclick=()=>testAction('mirror_mark',{label:ui('交互测试')},result=>{
    $('test-marker').value=result.operation.id;
    return `${result.operation.id} · ${result.marker}`;
  });
  $('test-read-log').onclick=()=>testAction('mirror_read_log',{marker_id:$('test-marker').value.trim(),lines:2000},
    result=>result.output+(result.truncated?'\n日志已截断':''));
  function formatCommandStep(step) {
    const result=step.result;
    switch(step.name){
      case 'keys': return `已发送 ${result.sent} 键 · ${result.operations.join(' ')}`;
      case 'wait': return result.interrupted?ui('等待已中断'):`已等待 ${result.milliseconds} 毫秒`;
      case 'focus': case 'tree': return formatTestView(result);
      case 'mark': return result.operation.id;
      default: return (result.output||ui('没有输出'))+(result.truncated?'\n输出已截断':'');
    }
  }
  $('commands-form').onsubmit=async event=>{
    event.preventDefault();
    if($('commands-run').disabled)return;
    const page={...context(),session,serial:activeSerial};
    commandRun={id:null,stopRequested:false,page};
    testBusy=true;
    const output=$('commands-output');
    output.textContent='';output.hidden=false;
    text('commands-status',ui('正在提交指令…'));
    render();
    try {
      const started=await api('/test-script/start',{...page,script:$('commands-input').value,
        interval_ms:$('test-interval').valueAsNumber,marker_id:$('test-marker').value.trim()});
      commandRun.id=started.run_id;
      let offset=0;
      while(true){
        const result=await api('/test-script/status',{run_id:started.run_id,from_step:offset});
        for(const step of result.results){
          output.textContent+=`第 ${step.line} 行 · ${step.name}\n${formatCommandStep(step)}\n\n`;
        }
        if(result.results.length)output.scrollTop=output.scrollHeight;
        offset=result.next_step;
        if(result.marker_id)$('test-marker').value=result.marker_id;
        if(result.state!=='running'){
          const status=result.state==='completed'?ui('执行完成'):result.state==='cancelled'
            ?ui('已停止后续指令'):`第 ${result.line} 行：${result.error}`;
          text('commands-status',status);
          break;
        }
        text('commands-status',commandRun.stopRequested?ui('正在等待当前指令结束')
          :result.line?`正在执行第 ${result.line} 行`:ui('等待服务端开始执行'));
        render();
        await new Promise(resolve=>setTimeout(resolve,350));
      }
    }catch(error){text('commands-status',error.message);}
    finally{commandRun=null;testBusy=false;render();void refresh();}
  };
  $('commands-stop').onclick=async()=>{
    const run=commandRun;
    if(!run?.id || run.stopRequested)return;
    run.stopRequested=true;
    text('commands-status',ui('正在等待当前指令结束'));
    render();
    try{await api('/test-script/stop',{...run.page,run_id:run.id});}
    catch(error){
      if(commandRun===run){run.stopRequested=false;text('commands-status',error.message);render();}
    }
  };
  $('python-script-run').onclick=async()=>{
    if($('python-script-run').disabled)return;
    pythonBusy=true;
    $('python-script-output').hidden=true;
    text('python-script-status',ui('正在运行…'));
    render();
    try {
      const result=await api('/python-script',{serial:target(),session});
      text('python-script-status',result.timed_out?ui('运行超过 60 秒，已停止。')
        :`退出码 ${result.exit_code}${result.truncated?ui(' · 输出已截断'):''}`);
      text('python-script-output',result.output||ui('没有输出'));
      $('python-script-output').hidden=false;
      void refresh();
    }catch(error){text('python-script-status',error.message);}
    finally{pythonBusy=false;render();}
  };
  $('adb-shell-form').onsubmit=async event=>{
    event.preventDefault();
    const serial=target(), command=$('adb-shell-command').value.trim();
    if(shellBusy || !canControl() || !serial || !command || (aborter && !session))return;
    const output=$('adb-shell-output');
    output.hidden=true;
    text('adb-shell-status',ui('正在等待 ')+serial+ui(' 返回…'));
    shellBusy=true;
    render();
    try{
      const result=await api('/adb-shell',{...context(),serial,session,command});
      const status=result.timed_out ? ui('等待输出超时。命令可能已在设备上执行。') : ui('退出码 ')+result.exit_code;
      text('adb-shell-status',serial+' · '+status+(result.truncated?ui(' · 输出已截断'):''));
      text('adb-shell-output',result.output || ui('没有输出'));
      output.hidden=false;
    }catch(error){text('adb-shell-status',error.message);}
    finally{shellBusy=false;render();}
  };
  $('diag-info').onclick=()=>inspect(false);$('diag-apk').onclick=()=>inspect(true);
  $('diag-sync').onchange=async()=>{
    try{await api('/diagnostics/config',{...context(),serial:target(),enabled:$('diag-sync').checked});text('diag-log-status',ui('同步开关已更新；开启时仅按操作合并写标记。'));}
    catch(error){text('diag-log-status',error.message);}
    await refresh();
  };
  $('diag-mark').onclick=async()=>{
    try{const result=await api('/diagnostics/mark',{...context(),serial:target(),label:$('diag-mark-label').value});operation(result.operation);text('diag-log-status',result.operation.id+' · '+result.marker);await refresh();}
    catch(error){text('diag-log-status',error.message);}
  };
  $('diag-read-log').onclick=async()=>{
    try{text('diag-log-output',(await api('/diagnostics/logcat',{serial:target()})).output||ui('没有 操作标记日志'));}
    catch(error){text('diag-log-output',error.message);}
  };
  $('diag-export').onclick=async()=>{
    try{const exported=await api('/diagnostics/export');exported.browser={last_received_ms:state.lastReceive,last_displayed_ms:state.lastDisplay,bridge_to_display_ms:state.delay,rtt_ms:state.rtt};
      const url=URL.createObjectURL(new Blob([JSON.stringify(exported,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='android-copilot-operations-'+Date.now()+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),10000);
    }catch(error){text('diag-log-status',error.message);}
  };
  window.diagnostics={context,requestTest,
    timing:()=>({last_received_ms:state.lastReceive,last_displayed_ms:state.lastDisplay,bridge_to_display_ms:state.delay,rtt_ms:state.rtt,displayed_frames:rendered}),
    canControl,refresh,operation,get revision(){return state.owner?.revision??0;},
    resetFrames(){state.lastReceive=0;state.lastDisplay=0;state.pts=null;state.delay=null;},
    received(pts,bridge){state.lastReceive=Date.now();state.pts=pts;state.bridge=bridge;},
    displayed(pts,timing){state.lastDisplay=Date.now();state.pts=pts;if(timing&&state.offset!==null){const delay=state.lastDisplay+state.offset-timing.bridge_ms;state.delay=delay>=0&&delay<60000?delay:null;}},
    ready:(async()=>{await refresh();if(state.owner&&!state.owner.client_id)await take('user',false);})()
  };
  setInterval(()=>{if(!document.hidden||session)refresh();},2000);
  addEventListener('languagechange-ui',render);
  setInterval(()=>{if(!document.hidden)render();},1000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
})();

if(typeof document!=='undefined') (()=>{
  const field = name => $('speed-'+name);
  const panel = field('panel');
  if (!panel) return;
  let run = null, timer, busy=false;
  async function perform(action) {
    if (busy) return;
    busy=true;
    try {
      const args={};
      if (action==='start'||action==='set') {
        for (const key of ['down_kbps','up_kbps','seconds','delay_ms'])
          args[key]=field(key).valueAsNumber;
      }
      let result;
      if (action==='start') {
        result=await api('/speed/start',{session,ip:field('ip').value.trim(),peer:field('peer').value.trim(),...args});
      } else {
        if (action!=='status') args.run_id=run;
        result=await window.diagnostics.requestTest('mirror_speed_'+action,args);
      }
      run=result.run_id;
      field('info').textContent=result.active ?
        '↓ '+result.down_kbps+' ↑ '+result.up_kbps+' kbps · '+result.seconds_left+' s · 授权 '+result.lease_left+' s · '+result.connections+' 连接 · '+Math.round((result.downloaded+result.uploaded)/1000)+' KB':'未启动';
      if(action!=='status') field('error').textContent='';
    } catch(e) {
      if(action==='status'){run=null;field('info').textContent='请先开启自动测试';}
      else field('error').textContent=e.message;
    } finally {
      field('start').disabled=!!run;
      for(const key of ['ip','peer'])field(key).disabled=!!run;
      for(const key of ['set','stop','release'])field(key).disabled=!run;
      busy=false;
    }
  }
  for(const key of ['start','set','stop','release'])field(key).onclick=()=>perform(key);
  panel.ontoggle=()=>{
    clearInterval(timer);
    if(panel.open){perform('status');timer=setInterval(()=>perform('status'),2000);}
  };
})();
