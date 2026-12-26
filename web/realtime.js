'use strict';
(()=>{
  const start=$('rtc-start'),end=$('rtc-stop'),use=$('rtc-use'),note=$('rtc-status');
  let active,suggestion='';
  function stop(reason=ui('已停止共享')){
    const old=active;
    active=null;suggestion='';use.disabled=true;start.disabled=false;end.disabled=true;
    if(!old)return;
    clearTimeout(old.timer);old.abort.abort();
    old.stream?.getTracks().forEach(t=>t.stop());old.pc.close();
    note.textContent=reason;
  }
  start.onclick=async()=>{
    if(active)return;
    if(!session||!rendered){note.textContent=ui('请先启动投屏');return;}
    const code=$('rtc-code').value.trim().match(/^(\d{4,5})\.([0-9a-f]{48})$/);
    if(!code||Number(code[1])<1024||Number(code[1])>65535){note.textContent=ui('配对码无效');return;}
    let peer;
    try{
      const pc=new RTCPeerConnection({iceServers:[]});
      active=peer={pc,abort:new AbortController()};
      $('rtc-code').value='';start.disabled=true;end.disabled=false;
      note.textContent=ui('正在连接本机接收端…');
      peer.timer=setTimeout(()=>{if(peer===active)stop(ui('连接超时，请重新配对'));},18000);
      const channel=pc.createDataChannel('suggestions');
      channel.onopen=()=>{
        if(peer!==active)return;
        clearTimeout(peer.timer);note.textContent=ui('正在共享无声视频');
      };
      channel.onclose=()=>{if(peer===active)stop(ui('接收端已关闭'));};
      channel.onmessage=e=>{
        if(peer!==active||typeof e.data!=='string'||e.data.length>1500)return;
        try{
          const data=JSON.parse(e.data);
          suggestion=typeof data.suggestion==='string'?data.suggestion.slice(0,200):'';
          note.textContent=ui('共享中 · ')+(suggestion||String(data.status||'').slice(0,200));
          use.disabled=!suggestion;
        }catch(_){return;}
      };
      pc.oniceconnectionstatechange=()=>{
        if(peer===active&&channel.readyState!=='open')note.textContent='ICE · '+pc.iceConnectionState;
      };
      pc.onconnectionstatechange=()=>{
        if(peer===active&&['disconnected','failed','closed'].includes(pc.connectionState))stop(ui('视频连接已断开'));
      };
      peer.stream=canvas.captureStream(12);
      pc.addTrack(peer.stream.getVideoTracks()[0],peer.stream);
      await pc.setLocalDescription(await pc.createOffer());
      if(pc.iceGatheringState!=='complete')await new Promise(resolve=>{
        pc.onicegatheringstatechange=()=>{if(pc.iceGatheringState==='complete')resolve();};
        setTimeout(resolve,2400);
      });
      if(peer!==active)return;
      const reply=await fetch('http://127.0.0.1:'+code[1]+'/offer',{
        method:'POST',redirect:'error',credentials:'omit',referrerPolicy:'no-referrer',
        headers:{'Content-Type':'application/json','Authorization':'Bearer '+code[2]},
        body:JSON.stringify(pc.localDescription),signal:peer.abort.signal});
      if(!reply.ok)throw Error(ui('配对失败，请检查接收端和配对码'));
      await pc.setRemoteDescription(await reply.json());
      if(peer===active&&channel.readyState!=='open')note.textContent='ICE · '+pc.iceConnectionState+' · '+(pc.localDescription.sdp.match(/a=candidate:/g)||[]).length;
    }catch(error){
      if(!peer)note.textContent=error.message;
      else if(peer===active)stop(error.message);
    }
  };
  end.onclick=()=>stop();
  use.onclick=()=>{
    const input=$('plan-input');
    input.value=suggestion;input.oninput();input.closest('details').open=true;input.focus();
  };
  window.realtime={stop};
})();
