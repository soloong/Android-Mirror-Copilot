'use strict';
// Confirmed device state is kept separate from requests in flight.
class KeyActions {
  constructor(send,connected,notify,wait=ms=>new Promise(resolve=>setTimeout(resolve,ms)),changed=()=>{}) {
    this.send=send;this.connected=connected;this.notify=notify;this.wait=wait;this.changed=changed;
    this.generation=0;this.held=null;this.pressed=new Set();this.busy=false;this.repeating=false;this.uncertain=false;this.revision=-1;this.epoch=0;
  }
  code(value) {
    if(!/^\d+$/.test(String(value)) || Number(value)>2147483647)throw new Error('KeyCode 须为非负 Android 整数');
    return Number(value);
  }
  sync(result) {
    if(Array.isArray(result?.pressed_keys)) {
      if(Number.isInteger(result.key_revision) && result.key_revision<this.revision)return;
      if(Number.isInteger(result.key_revision))this.revision=result.key_revision;
      this.uncertain=false;
      this.pressed=new Set(result.pressed_keys);
      if(this.held!==null && !this.pressed.has(this.held))this.held=null;
      this.changed();
    }
  }
  async key(value,action='tap') {
    const key=this.code(value);
    if(!this.connected())throw new Error('请先启动投屏');
    const result=await this.send({type:'key',key,action});
    if(!result)throw new Error('按键发送失败');
    this.sync(result);
    return result;
  }
  cancel() { this.generation++;this.wakeRepeat?.();this.changed(); }
  released(ok,error) {
    if(ok){this.uncertain=false;this.held=null;this.pressed.clear();this.notify('已停止并松开全部按键');}
    else if(this.held!==null || this.pressed.size){this.uncertain=true;this.notify('松开未确认：'+(error || '连接不可用')+'；请重试松开');}
    this.changed();
  }
  disconnected(message='连接已结束') {this.epoch++;this.cancel();this.busy=false;this.repeating=false;this.runningRepeat=null;this.held=null;this.pressed.clear();this.revision=-1;this.uncertain=false;this.notify(message);this.changed();}
  async toggleHold(value) {
    if(this.busy)throw new Error('正在发送，请稍候');
    if(this.repeating)throw new Error('请先停止连发');
    const epoch=this.epoch, held=this.held, key=held===null?this.code(value):held;
    if(held===null && this.pressed.size)throw new Error('设备有其他按键按下，请先松开全部');
    this.busy=true;this.changed();
    try {
      await this.key(key,held===null?'down':'up');
      if(epoch!==this.epoch)return;
      this.held=held===null?key:null;
      this.notify(held===null?`已${ui("按住")} KeyCode ${key}，再点按钮松开`:`KeyCode ${key} 已松开`);
    } catch(error) {if(epoch===this.epoch){this.held=key;this.uncertain=true;throw error;}}
    finally {if(epoch===this.epoch){this.busy=false;this.changed();}}
  }
  async repeat(value,count,interval,mode='tap') {
    const key=this.code(value);
    if(this.busy||this.repeating||this.held!==null||this.pressed.size)throw new Error('请先松开已按住的按键或停止当前连发');
    if(!['tap','down'].includes(mode)||!Number.isInteger(count)||count<1||count>500||!Number.isInteger(interval)||interval<50||interval>5000)
      throw new Error('连发次数须为 1～500，间隔须为 50～5000 ms');
    const epoch=this.epoch, generation=++this.generation;this.repeating=true;this.runningRepeat=generation;this.changed();
    const interrupted=new Promise(resolve=>{this.wakeRepeat=resolve;});
    let down=false;
    try {
      for(let i=0;i<count && generation===this.generation;i++) {
        // Keep this flag before the request: a lost response may follow a successful DOWN.
        if(mode==='down')down=true;
        await this.key(key,mode);
        if(generation!==this.generation)return;
        this.notify(`KeyCode ${key}：${i+1}/${count}（${mode==='tap'?'连续短按':'按住重复'}）`);
        if(i+1<count)await Promise.race([this.wait(interval),interrupted]);
      }
      if(generation===this.generation)this.notify('连发完成');
    } catch(error){if(epoch===this.epoch)throw error;}
    finally {
      try {if(down && epoch===this.epoch)await this.key(key,'up');}
      catch(error){if(epoch===this.epoch){this.held=key;this.uncertain=true;throw error;}}
      finally{if(this.runningRepeat===generation){this.repeating=false;this.runningRepeat=null;this.wakeRepeat=null;this.changed();}}
    }
  }
}
if(typeof document!=='undefined') {
  const notify=text=>{$('key-status').textContent=ui(text);};
  let actions;
  const render=()=>{
    if(!actions)return;
    const held=actions.held, readonly=Boolean(window.diagnostics&&!window.diagnostics.canControl()), locked=actions.busy||actions.repeating||held!==null||readonly;
    $('custom-key').disabled=locked;$('key-preset').disabled=locked;
    $('key-hold').disabled=actions.busy||actions.repeating||readonly;
    $('key-hold').setAttribute('aria-pressed',String(held!==null));
    $('key-hold').classList.toggle('held',held!==null);
    $('key-hold').textContent=actions.busy?ui('正在确认…'):held!==null?(actions.uncertain?`${ui("状态未确认")} ${held} · ${ui("重试松开")}`:`${ui("已按住")} ${held} · ${ui("点击松开")}`):`${ui("按住")} KeyCode ${$('custom-key').value}`;
    $('key-held-state').textContent=held!==null?(actions.uncertain?`⚠ KeyCode ${held} ${ui("状态未确认")}`:`● KeyCode ${held} ${ui("持续按下")}`):
      actions.pressed.size?`KeyCode ${[...actions.pressed].join(', ')}`:'○ '+ui('未按下');
    for(const id of ['key-tap','key-long','key-repeat'])$(id).disabled=locked||Boolean(actions.pressed.size);
  };
  addEventListener("languagechange-ui",render);
  const send=async event=>{const result=await control(event);if(!result)throw new Error(lastControlError||ui('按键发送失败'));return result;};
  actions=new KeyActions(send,()=>Boolean(session)&&(!window.diagnostics||window.diagnostics.canControl()),notify,undefined,render);window.keyActions=actions;
  const run=async action=>{try{await action();}catch(error){notify(error.message);}finally{render();}};
  const value=()=>$('custom-key').value;
  for(const button of document.querySelectorAll('[data-key]'))button.onclick=()=>run(()=>actions.key(button.dataset.key));
  $('key-preset').onchange=()=>{$('custom-key').value=$('key-preset').value;render();};$('custom-key').oninput=render;
  $('key-hold').onclick=()=>run(()=>actions.toggleHold(value()));
  for(const [id,action] of [['key-tap','tap'],['key-long','long']])$(id).onclick=()=>run(()=>actions.key(value(),action));
  $('key-repeat').onclick=()=>run(()=>actions.repeat(value(),Number($('key-count').value),Number($('key-interval').value),$('key-repeat-mode').value));
  $('key-release').onclick=()=>run(()=>releaseAllInputs());
  const map={ArrowUp:19,ArrowDown:20,ArrowLeft:21,ArrowRight:22,Enter:23,Escape:4,Backspace:67,Tab:61,' ':85,Home:3,AudioVolumeUp:24,AudioVolumeDown:25,AudioVolumeMute:164};
  const physical=new Map();actions.clearKeyboard=()=>physical.clear();
  canvas.addEventListener('keydown',event=>{
    const key=map[event.key];if(key===undefined||event.ctrlKey||event.altKey||event.metaKey)return;
    event.preventDefault();physical.set(event.code,key);run(()=>actions.key(key,'down'));
  });
  window.addEventListener('keyup',event=>{
    const key=physical.get(event.code);if(key===undefined)return;
    physical.delete(event.code);event.preventDefault();run(()=>actions.key(key,'up'));
  });
  window.addEventListener('blur',()=>physical.clear());
  document.addEventListener('visibilitychange',()=>{if(document.hidden)physical.clear();});
  render();
}
