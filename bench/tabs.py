"""Exercise portable device tabs with two fake devices, never sending device input."""
from pathlib import Path
import subprocess
import threading
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
import localization

check=b"""<script>
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function verifyTabs(){
  const main=tabs.get('main').frame.contentWindow;
  for(let i=0;i<60&&!main.setupUI;i++)await wait(100);
  const el=id=>main.document.getElementById(id);
  if(!el('guide').open)throw Error('welcome');
  if(main.document.documentElement.lang!=='de')throw Error('system locale');
  const picker=main.document.querySelector('#guide [data-language]');
  async function change(code){
    picker.value=code;
    await picker.onchange();
    if(main.document.documentElement.lang!==(code==='system'?'de':code))throw Error('failed language '+code);
  }
  if(picker.value!=='system')throw Error('missing system choice');
  await change('en');await change('system');await change('zh-CN');
  if(main.document.querySelector('[data-owner=readonly]').textContent!==String.fromCodePoint(0x89c2,0x770b,0x6a21,0x5f0f))throw Error('mode');
  el('guide-done').click();el('new-window').click();
  for(let i=0;i<60&&tabs.size!==2;i++)await wait(100);
  const [first,second]=[...tabs.values()];
  if(!first.frame.hidden||second.frame.hidden)throw Error('selection');
  for(let i=0;i<60&&!second.frame.contentWindow.setupUI;i++)await wait(100);
  const a=await main.api('/diagnostics'),b=await second.frame.contentWindow.api('/diagnostics');
  if(a.window_id!=='main'||b.window_id===a.window_id)throw Error('id');
  const next=second.frame.contentWindow;
  await Promise.all([main.diagnostics.ready,next.diagnostics.ready]);
  if(next.document.documentElement.lang!=='zh-CN')throw Error('new window language');
  await main.pickDevice('A123');
  const toggle=main.document.querySelector('[data-grant=shell]');
  await main.diagnostics.refresh();
  if(toggle.disabled||toggle.checked)throw Error('grant default');
  toggle.click();
  for(let i=0;i<40&&!toggle.checked;i++)await wait(50);
  if(!(await main.api('/diagnostics')).grants.shell)throw Error('grant missing');
  const labels=new Set();
  el('link-uri').value='demo://sample?id=123';
  for(const code of ['ja','ko','de','fr','es','zh-CN','en']){
    await change(code);
    for(let i=0;i<50&&next.document.documentElement.lang!==code;i++)await wait(50);
    if(next.document.documentElement.lang!==code||el('devices').value!=='A123'||!toggle.checked||el('link-uri').value!=='demo://sample?id=123')throw Error('state changed '+code);
    labels.add(el('start').textContent);
  }
  if(labels.size!==7)throw Error('translated buttons');
  toggle.click();
  for(let i=0;i<40&&toggle.checked;i++)await wait(50);
  if((await main.api('/diagnostics')).grants.shell)throw Error('grant stale');
  if(first.label.textContent.includes('A123')||main.document.title.includes('A123'))throw Error('idle title');
  await next.diagnostics.refresh();
  if(!next.document.querySelector('#devices option[value="A123"]')?.disabled)throw Error('not disabled');
  let rejected=false;
  try{await next.pickDevice('A123');}catch{rejected=true;}
  if(!rejected)throw Error('second window accepted duplicate');
  await next.pickDevice('B123');
  const originalFetch=next.fetch;
  let produce,finish;
  next.fetch=async (url,opts)=>{
    if(String(url).startsWith('/stream?')){
      const bytes=new TextEncoder().encode(JSON.stringify({name:'fixture',version:'test'}));
      const packet=new Uint8Array(4+bytes.length);
      new DataView(packet.buffer).setUint32(0,bytes.length);packet.set(bytes,4);
      const body=new ReadableStream({start(ctrl){ctrl.enqueue(packet);finish=()=>ctrl.close();}});
      return new Response(body,{headers:{'X-Mirror-Session':'fake'}});
    }
    if(url==='/stop')return new Response('{}');
    return originalFetch.call(next,url,opts);
  };
  next.VideoDecoder=class{
    constructor(args){produce=()=>{const image=next.document.createElement('canvas');
      Object.assign(image,{timestamp:0,displayWidth:100,displayHeight:100,close:()=>{}});
      args.output(image);
    };}
    close(){}
  };
  next.serveOcr=next.serveScreenshots=next.serveObservations=()=>{};
  const playing=next.start();
  for(let i=0;i<60&&!produce;i++)await wait(50);
  if(second.label.textContent.includes('B123'))throw Error('title before first frame');
  produce();
  await wait(150);
  if(!second.label.textContent.includes('B123'))throw Error('live title');
  await change('fr');await wait(120);
  if(!second.label.textContent.includes('B123'))throw Error('language broke stream');
  finish();await playing;
  await wait(150);
  if(second.label.textContent.includes('B123'))throw Error('stale title');
  nav.querySelector('[aria-label]').click();
  for(let i=0;i<60&&tabs.size!==1;i++)await wait(100);
  if(first.frame.hidden||tabs.size!==1)throw Error('close');
  document.title='Tabs passed';
}
verifyTabs().catch(e=>document.title='Error '+e.message);
</script>"""


class Fixture(server.Handler):
    def reply(self,code,body,kind='application/json'):
        if self.path=='/tabs':
            body=body.replace(b'</html>',check+b'</html>')
        return super().reply(code,body,kind)


with server.ThreadingHTTPServer(('127.0.0.1',0),Fixture) as host, tempfile.TemporaryDirectory() as profile:
    localization.PREFERENCE=Path(profile)/'language'
    host.authority='127.0.0.1:'+str(host.server_port)
    host.app=server.App('unused','unused')
    host.app.system_language='de'
    server.App.devices=lambda self:[dict(serial=s,state='device',model='fixture') for s in ['A123','B123']]
    threading.Thread(target=host.serve_forever,daemon=True).start()
    try:
        output=subprocess.check_output(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
            '--headless','--no-first-run','--user-data-dir='+profile,'--disable-background-networking','--disable-sync',
            '--dump-dom','--virtual-time-budget=22000','http://'+host.authority+'/tabs#token='+host.app.token+'&portable=1&welcome=1'],
            timeout=30,stderr=subprocess.DEVNULL)
        title=output.split(b'<title>')[1].split(b'</title>')[0]
        print(title)
        assert localization.language()=='fr'
        assert title==b'Tabs passed'
    finally:
        host.shutdown()
        for app in list(host.app.windows.values()):
            app.shutdown()
