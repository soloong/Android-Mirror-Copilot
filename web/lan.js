// Passive discovery never initiates a connection. A row or form click is required.
(() => {
  const panel = $('lan'), list = $('lan-list'), note = $('lan-note');
  const host = $('lan-address'), port = $('lan-port');
  let connecting = false, revision = 0;

  async function choose(serial, connected) {
    if (connecting) return;
    if (aborter) { note.textContent = ui('当前窗口正在投屏，请先停止或新建窗口'); return; }
    if (!connected && !window.diagnostics?.canControl()) {
      note.textContent = ui('当前仅可观看，请先接管为手动操作或自动测试');
      return;
    }
    const current = ++revision;
    connecting = true;
    $('lan-refresh').disabled = true;
    $('lan-connect').disabled = true;
    list.inert = true;
    note.textContent = (connected ? ui('正在确认 ') : ui('正在连接 ')) + serial + '…';
    try {
      const reply = connected ? {serial, devices:await api('/devices')} : await api('/lan-connect',{address:serial});
      if (!panel.open || current !== revision || aborter) {
        if(!connected&&!aborter)await pickDevice('');
        return;
      }
      if (!reply.devices.some(d => d.serial === reply.serial && d.state === 'device'))
        throw Error(ui('设备状态已变化，请刷新'));
      if(connected)await pickDevice(reply.serial);
      else chosen=reply.serial;
      displayDevices(reply.devices, reply.serial);
      $('start').disabled=!window.diagnostics?.canControl();
      status(ui('已选择 ') + reply.serial + ui('，可启动投屏'));
      panel.close();
      $('start').focus();
    } catch (error) { if (current === revision) note.textContent = error.message; }
    finally {
      connecting = false;
      $('lan-refresh').disabled = $('lan-connect').disabled = list.inert = false;
      if (panel.open && current !== revision) discover();
    }
  }
  function row(device) {
    const item = document.createElement('div'), label = document.createElement('div');
    const title = document.createElement('b'), info = document.createElement('small');
    const button = document.createElement('button');
    const connected = device.state === 'device';
    title.textContent = device.serial;
    info.textContent = [ui(device.source||""), device.model !== device.serial && device.model].filter(Boolean).join(' · ');
    label.append(title, info);
    if (!connected) {
      const edit = document.createElement('button');
      edit.textContent = ui('填入地址');
      edit.onclick = () => {
        const [ip, servicePort] = device.serial.split(':');
        host.value = ip; port.value = servicePort || ''; port.focus();
      };
      item.append(edit);
    }
    button.textContent = connected ? ui('选择') : device.source === '历史记录' ? ui('重连') : ui('连接');
    if(device.busy){button.textContent=ui('其他窗口使用中');button.disabled=true;}
    button.onclick = () => choose(device.serial, connected);
    item.prepend(label); item.append(button);
    return item;
  }
  async function discover() {
    if (connecting) return;
    const current = ++revision;
    $('lan-refresh').disabled = true;
    note.textContent = ui('正在读取本机设备列表…');
    list.replaceChildren();
    try {
      const {rows, warnings} = await api('/lan-devices');
      if (current !== revision) return;
      list.replaceChildren(...rows.map(row));
      note.textContent = [rows.length ? ui('共 ') + rows.length + ui(' 项') : ui('未发现设备，可手动输入地址'), ...warnings].join(' · ');
    } catch (error) { if (current === revision) note.textContent = error.message; }
    finally { if (current === revision) $('lan-refresh').disabled = false; }
  }
  panel.onclose = () => { ++revision; };
  $('lan-open').onclick = () => {
    host.value = port.value = '';
    panel.showModal();
    return discover();
  };
  $('lan-refresh').onclick = discover;
  $('lan-form').onsubmit = event => {
    event.preventDefault();
    const ip = host.value.trim();
    if (ip.includes(':') && port.value) {
      note.textContent = ui('地址已含端口，请只填写一次端口');
      return;
    }
    return choose(ip + (port.value ? ':' + port.value : ''), false);
  };
})();
