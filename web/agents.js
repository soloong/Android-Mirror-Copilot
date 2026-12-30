'use strict';
function agentConfig(client,profile,setup,ocr){
  const entry=profile==='ocr'?ocr:setup;
  if(!entry?.command||!entry.args)throw Error('请用桌面版启动统一 MCP 服务');
  const args=[...entry.args];
  if(profile==='lite')args.push('--lite');
  const name='android_copilot'+(profile==='full'?'':'_'+profile);
  const command=entry.command;
  if(client==='codex')return '[mcp_servers.'+name+']\ncommand = '+JSON.stringify(command)+'\nargs = '+JSON.stringify(args)+'\ntool_timeout_sec = 200\n';
  if(client==='opencode')return JSON.stringify({mcp:{[name]:{type:'local',command:[command,...args]}}},null,2);
  const server={command,args};
  if(client==='vscode'||client==='claude')server.type='stdio';
  return JSON.stringify({[client==='vscode'?'servers':'mcpServers']:{[name]:server}},null,2);
}
if(typeof module!=='undefined')module.exports={agentConfig};
else (()=>{
  const node=id=>document.getElementById('agent-'+id);
  const say=t=>node('status').textContent=t;
  const panel=node('panel');
  async function refresh(){
    const info=await api('/agent/info');
    node('http-state').textContent=info.enabled?ui('已开启 · 本次应用运行有效'):ui('已关闭');
    node('enable').hidden=info.enabled;
    node('disable').hidden=node('copy-http').hidden=!info.enabled;
    node('stats').textContent=info.stats.length?'调用 / 错误 · 均值 / P95（ms）\n'+info.stats.map(
      r=>r.name+'\n'+r.calls+' / '+r.errors+' · '+r.mean_ms+' / '+r.p95_ms).join('\n'):ui('暂无调用');
    return info;
  }
  const setup=api('/mcp/setup').then(({stdio,ocr})=>{
    // The standalone web bridge has only its original Codex connector.
    if(!ocr){
      node('options').hidden=node('admin').hidden=true;
      node('copy').textContent=ui('复制 Codex 配置');
    }else{
      document.getElementById('ocr-guide').hidden=false;
      node('admin').hidden=windowId!=='main';
      node('check').disabled=windowId!=='main';
    }
    return {stdio,ocr};
  }).catch(e=>{say(e.message);return null;});
  async function config(){
    const value=await setup;
    if(!value)throw Error(ui('无法读取接入配置，请重新加载页面'));
    const {stdio,ocr}=value;
    if(ocr)return agentConfig(node('client').value,node('profile').value,stdio,ocr);
    if(stdio)return agentConfig('codex','full',stdio);
    return '[mcp_servers.android_copilot]\ntool_timeout_sec = 200\nurl = '+JSON.stringify(location.origin+'/mcp')+
      '\nhttp_headers = { Authorization = '+JSON.stringify('Bearer '+token)+' }\n';
  }
  function action(id,fn){
    node(id).onclick=async()=>{
      node(id).disabled=true;
      try{await fn();}catch(e){say(e.message);}
      finally{node(id).disabled=false;}
    };
  }
  // WebKit needs clipboard.write to begin in the original user gesture.
  function copy(id,promise,message){
    action(id,async()=>{
      const data=promise();
      if(navigator.clipboard?.write&&window.ClipboardItem){
        await navigator.clipboard.write([new ClipboardItem({'text/plain':data.then(t=>new Blob([t],{type:'text/plain'}))})]);
      }else await navigator.clipboard.writeText(await data);
      say(message);
    });
  }
  copy('copy',config,ui('已复制配置，请合并到客户端配置中。'));
  copy('guide',async()=>(await refresh()).guide,ui('已复制通用 Agent 指南。'));
  action('refresh',refresh);
  action('check',async()=>{
    say(ui('正在验证本机 MCP 进程…'));
    const v=await api('/agent/check',{profile:node('profile').value});
    say(ui('自检通过 · ')+v.version+' · '+v.tools+ui(' 个工具 · 握手、目录、Ping')+(v.status_checked?ui('、状态读取'):ui('（未读取画面）')));
    await refresh();
  });
  for(const command of ['enable','disable'])action(command,async()=>{
    await api('/agent/http',{action:command});await refresh();
    say(command==='enable'?ui('已启用本机只读 HTTP。'):ui('已关闭，旧令牌已失效。'));
  });
  copy('copy-http',async()=>{
    const v=await api('/agent/http',{action:'copy'});
    return JSON.stringify({mcpServers:{android_copilot_lite:{type:'http',url:location.origin+'/agent/mcp',
      headers:{Authorization:'Bearer '+v.token}}}},null,2);
  },ui('已复制本机 HTTP 配置，含敏感令牌。'));
  panel.ontoggle=()=>{
    if(!panel.open)return;
    refresh().catch(e=>say(e.message));
  };
})();
