'use strict';
(()=>{
  const dialog=$('guide'), native=window.webkit?.messageHandlers?.environment;
  const notice=text=>$('guide-note').textContent=text;
  const pages=['connect','privacy','license','credits'];
  const portable=params.has('portable');
  let licenses;
  function device(){
    const list=Array.from($('devices').options).filter(o=>o.value);
    $('guide-devices').textContent=list.length?list.map(o=>o.textContent.replace('(unauthorized)',' ('+ui('等待设备确认授权')+')').replace('(offline)',' ('+ui('离线')+')').replace('(device)',' ('+ui('已授权')+')')).join(' · '):ui('未检测到设备');
  }
  function title(name=''){
    document.title=name?'Mirror Copilot for Android · '+name:'Mirror Copilot for Android';
    native?.postMessage({device:name});
    if(portable&&window!==parent)parent.postMessage({device:name},location.origin);
  }
  function open(page){
    if(page==='quick'){
      dialog.close();$('open-capabilities').click();return;
    }
    notice('');
    for(const id of pages)$('guide-'+id).hidden=id!==page;
    for(const b of dialog.querySelectorAll('[data-guide]'))b.setAttribute('aria-pressed',String(b.dataset.guide===page));
    $('guide-done').textContent=page==='connect'?ui('跳过或完成'):ui('关闭');
    if(!dialog.open)dialog.showModal();
    dialog.scrollTop=0;
    if(page==='license'||page==='credits'){
      licenses??=api('/notices');
      licenses.then(data=>{
        for(const id of ['mit','onnx','apache'])$(id+'-text').textContent=data[id];
      }).catch(e=>{licenses=null;notice(e.message);});
    }
    device();
  }
  function agents(http){
    if(http&&windowId!=='main'){notice(ui('本机 HTTP 只在主设备标签页管理。'));return;}
    dialog.close();
    const panel=$('agent-panel');
    panel.open=true;
    $('agent-admin').open=http;
    const section=http?$('agent-admin'):panel;
    section.querySelector('summary').focus();
    section.scrollIntoView({block:'start'});
  }
  for(const b of dialog.querySelectorAll('[data-guide]'))b.onclick=()=>open(b.dataset.guide);
  $('guide-done').onclick=()=>dialog.close();
  $('guide-launch').onclick=()=>open('connect');
  $('help-launch').onclick=()=>open('privacy');
  $('guide-mcp').onclick=()=>agents(false);
  $('guide-http').onclick=()=>agents(true);
  $('guide-refresh').onclick=async()=>{await refresh();device();};
  $('guide-env').onclick=()=>{$('environment').click();};
  $('devices').addEventListener('change',device);
  if(native){
    $('guide-cli').onclick=()=>native.postMessage('install-cli');
    $('guide-mic').onclick=()=>native.postMessage('microphone');
    $('guide-speech').onclick=()=>native.postMessage('speech');
  }else{
    $('permissions').hidden=true;
    function portableLabels(){
    $('voice-tip').textContent=ui('点击「语音输入」时按浏览器提示授权。部分浏览器可能联网识别，权限可在浏览器的麦克风设置中撤销。');
    $('cli-tip').textContent=ui('便携版无需注册。复制当前解释器与 CLI 路径后，在终端末尾追加 windows 查看设备。');
    $('guide-cli').textContent=ui('复制命令');
    }
    portableLabels();
    addEventListener('languagechange-ui',portableLabels);
    $('guide-cli').onclick=async()=>{
      try{
        const {stdio}=await api('/mcp/setup');
        const path=stdio.args.at(-1).replace(/copilot_mcp\.py$/,'android-copilot');
        await navigator.clipboard.writeText('"'+stdio.command+'" -B "'+path+'" windows');
        notice(ui('已复制 CLI 命令'));
      }catch(e){notice(e.message);}
    };
    $('guide-env').hidden=!portable;
    if(portable)$('guide-env').onclick=()=>{dialog.close();$('environment').click();};
    if(portable){
      $('environment').hidden=false;
      $('environment').onclick=async()=>{
        try{await api('/portable/settings',{});status(ui('请在环境设置中保存，重启后生效'));}
        catch(e){status(e.message);}
      };
      $('new-window').hidden=false;
      $('new-window').title=ui('新建窗口');
      $('new-window').onclick=()=>parent.postMessage({newTab:true},location.origin);
      if(params.get('welcome')==='1')open('connect');
    }
  }
  $('comfort').onchange=()=>{
    const enabled=$('comfort').checked;
    document.body.classList.toggle('comfort',enabled);
    native?.postMessage({comfort:enabled});
  };
  addEventListener('languagechange-ui',()=>{
    $('guide-done').textContent=$('guide-connect').hidden?ui('关闭'):ui('跳过或完成');
    device();
  });
  window.setupUI={open,notice,device,title};
})();
