#if SMOKE
import WebKit
extension MirrorApp {
    func runChecks(_ view: WKWebView) {
        if let width = Int(ProcessInfo.processInfo.environment["MIRROR_TEST_WIDTH"] ?? "") {
            view.window?.setContentSize(NSSize(width: width, height: 740))
            view.callAsyncJavaScript("""
            const el = id => document.getElementById(id);
            el('toggle-links').click();
            await new Promise(resolve=>setTimeout(resolve,400));
            const panels = ['deep-links','diagnostics-panel'].map(id=>{
              const panel=el(id);
              return {id,width:panel.offsetWidth,overflow:panel.scrollWidth-panel.clientWidth};
            });
            return JSON.stringify({width:innerWidth,panels,
              order:el('open-capabilities').nextElementSibling===el('environment'),
              visible:el('environment').offsetWidth>0,
              overflow:document.documentElement.scrollWidth-innerWidth});
            """,arguments:[:],in:nil,in:.page) { result in
                print(result)
                NSApp.terminate(nil)
            }
            return
        }
        do {
            let defaults = MirrorEnvironment()
            print("Environment:", try defaults.validate())
            if let path = ProcessInfo.processInfo.environment["MIRROR_TEST_SCRCPY"] {
                var custom = defaults
                custom.paths = [defaults.resolved[0], defaults.resolved[1], path]
                print("Custom:", try custom.validate())
                defer { defaults.save() }
                custom.save()
                precondition(MirrorEnvironment().paths == custom.paths)
            }
        } catch { print("Invalid environment", error) }
        view.callAsyncJavaScript("""
        const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
        const result = {};
        try {
          result.decoder = (await VideoDecoder.isConfigSupported({codec:'avc1.42E01E'})).supported;
          result.devices = (await api('/devices')).length;
          if (serial === '--links') {
            const el=id=>document.getElementById('link-'+id);
            await window.diagnostics.ready;
            document.getElementById('toggle-links').click();
            await wait(450);
            result.empty=el('case').options.length===0&&!el('package').value&&!el('uri').value;
            el('import').click();el('assist').open=true;
            result.width=el('importer').scrollWidth-el('importer').clientWidth;
            result.guide=el('instruction').textContent.includes('uiautomator');
            el('paste').value=JSON.stringify({cases:[{title:'详情',uri:'demo://page?id=1&id=2#abc',package:'com.example.app',expected:'标题',steps:[{conditions:[{ocr:'标题'}]}]}, {uri:'bad'}]});
            el('check').click();await wait(450);
            result.preview=el('report').textContent;
            result.errors=el('errors').textContent;
            el('apply').click();await wait(400);
            result.selected=el('source').value;
            result.expect=el('expect').textContent;
            result.check=el('preview').value;
            result.verify=!el('verify').hidden&&el('verify').disabled;
            el('import').click();el('paste').value='{"cases":[';el('check').click();await wait(300);
            result.invalid=el('report').textContent;
            el('cancel').click();
            result.retained=el('uri').value;
            return JSON.stringify(result);
          }
          if (serial === '--guide') {
            const el=id=>document.getElementById(id);
            await window.diagnostics.ready;
            window.setupUI.open('connect');
            result.guide=el('guide').open;
            result.width=el('guide').scrollWidth-el('guide').clientWidth;
            window.setupUI.open('license');
            await wait(300);
            result.license=el('mit-text').textContent.includes('MIT License');
            result.notices=el('apache-text').textContent.length;
            el('guide-mcp').click();
            result.mcp=el('agent-panel').open;
            result.overflow=document.documentElement.scrollWidth-innerWidth;
            result.windowOrder=el('help-launch').nextElementSibling===el('new-window') && el('new-window').textContent===ui('新建窗口');
            el('new-window').click();
            await wait(1800);
            result.windows=(await api('/diagnostics')).window_id;
            return JSON.stringify(result);
          }
          if (serial === '--studio') {
            const el=id=>document.getElementById(id);
            await window.diagnostics.ready;
            session='studio-fixture';rendered=1;geometryVersion=1;
            canvas.width=640;canvas.height=360;
            const paint=n=>{
              context.fillStyle='black';context.fillRect(0,0,640,360);
              context.fillStyle='white';context.fillRect(n,100,100,60);
              shownFrame={stream_frame:rendered++,geometry_version:1,displayed_ms:Date.now()};
              window.studio.frame();
            };
            paint(30);el('watch-toggle').click();
            await wait(85);paint(240);
            await wait(85);paint(30);
            window.studio.touch({x:300,y:270,width:640,height:360,action:0});
            const t=window.studio.read().timeline;
            result.count=t.captures.length;
            result.route=t.focus_candidates;
            result.raw=context.getImageData(300,270,1,1).data[0];
            result.thumb=window.studio.read({capture_id:t.captures[1].capture_id}).data.length;
            window.studio.transcript('向下两次，然后向右，确定后等待设置','');
            el('plan-preview').click();result.plan=el('plan-result').textContent;
            result.rtc=typeof RTCPeerConnection;
            if(code){
              el('rtc-code').value=code;
              el('rtc-start').click();
              for(let i=0;i<150&&el('rtc-use').disabled;i++){paint(i);await wait(100);}
              result.receiver=el('rtc-status').textContent;
            }
            window.studio.reset();session=null;
            result.cleared=!window.studio.read().timeline.enabled;
            return JSON.stringify(result);
          }
          if (serial === '--lan') {
            const el=id=>document.getElementById(id);
            await window.diagnostics.ready;
            const started=performance.now();
            await el('lan-open').onclick();
            result.ms=Math.round(performance.now()-started);
            result.items=el('lan-list').children.length;
            result.overflow=el('lan').scrollWidth-el('lan').clientWidth;
            result.blank=el('lan-port').value==='';
            result.note=el('lan-note').textContent;
            el('lan').close();
            await wait(60);
            const original=api, calls=[];
            api=async (path,body,options)=>{
              if(path==='/lan-devices')return {warnings:[],rows:[
                {serial:'10.1.2.3:2024',source:'历史记录'},{serial:'10.1.2.4',source:'局域网 · 未验证'}]};
              if(path==='/lan-connect'){
                calls.push(body.address);
                const serial=body.address.includes(':')?body.address:body.address+':5555';
                return {serial,devices:[{serial:'usb',state:'device',model:'USB'},{serial,state:'device',model:serial}]};
              }
              return original(path,body,options);
            };
            await el('lan-open').onclick();
            await el('lan-list').firstElementChild.lastElementChild.onclick();
            result.reconnect=el('devices').value;
            await wait(60);
            await el('lan-open').onclick();
            el('lan-list').lastElementChild.querySelector('button').click();
            el('lan-port').value='2024';
            await el('lan-form').onsubmit({preventDefault(){}});
            result.custom=el('devices').value;
            await wait(60);
            await el('lan-open').onclick();
            el('lan-address').value='10.1.2.5';
            await el('lan-form').onsubmit({preventDefault(){}});
            result.standard=el('devices').value;
            result.requests=calls;
            result.closed=!el('lan').open;
            api=original;
            return JSON.stringify(result);
          }
          if (serial === '--agents') {
            const el=id=>document.getElementById('agent-'+id);
            el('panel').open=true;
            await el('refresh').onclick();
            result.start=el('http-state').textContent;
            const {stdio,ocr}=await api('/mcp/setup');
            for(const profile of ['lite','full','ocr']){
              el('profile').value=profile;
              JSON.parse(agentConfig('json',profile,stdio,ocr));
              await el('check').onclick();
              result[profile]=el('status').textContent;
            }
            await el('enable').onclick();
            result.http=el('http-state').textContent;
            await el('disable').onclick();
            result.stop=el('http-state').textContent;
            result.stats=el('stats').textContent.includes('mirror_status');
            result.overflow=el('panel').scrollWidth-el('panel').clientWidth;
            return JSON.stringify(result);
          }
          if (serial === '--assertion-fixture') {
            const original=api,stop=new AbortController();
            session='assertions-fixture';
            canvas.width=1024;canvas.height=600;
            context.fillStyle='#101820';context.fillRect(0,0,1024,600);
            context.fillStyle='#fff';context.font='56px sans-serif';
            context.fillText('Mirror Copilot for Android',40,100);
            context.fillText('项目列表',40,220);
            context.fillStyle='#ff0000';context.fillRect(330,340,40,30);
            rendered=1;presentedAt=Date.now();shownFrame={geometry_version:1};
            const samples=[];
            api=async (path,body,options)=>{
              if(path==='/ocr/setup')return {enabled:true};
              if(path==='/ocr/next')return {id:'mixed',engine:samples.length?'wasm':'auto',expires:Date.now()+15000,
                external:{op:'mirror_wait_visual',conditions:[{op:'mirror_find_color',color:'ff0000',min_pixels:1200}]}};
              if(path==='/ocr/result'){
                samples.push({engine:body.engine,error:body.error,english:body.lines?.some(l=>l.text.includes('Android')),
                  chinese:body.lines?.some(l=>l.text.includes('项目列表')),count:body.result?.checks[0].pixels,frame:body.frame});
                if(samples.length===2)stop.abort();
                return {};
              }
              return original(path,body,options);
            };
            await serveOcr(session,stop.signal,sharedPixels(stop.signal));
            api=original;
            document.getElementById('open-assertions').click();
            const input=document.getElementById('ae-query');
            input.value='项目列表';input.dispatchEvent(new Event('input'));
            await wait(350);
            return JSON.stringify(samples);
          }
          if (serial === '--fixture' || serial === '--bands') {
            const bands=serial==='--bands';
            const original=api;
            const stop=new AbortController();
            session='fixture';
            canvas.width=1024;canvas.height=600;
            context.fillStyle='#101820';context.fillRect(0,0,1024,600);
            context.fillStyle='white';context.font='36px sans-serif';
            context.fillText('Mirror Copilot for Android',40,80);
            context.fillText('项目列表',40,180);
            const samples=[];
            let begin,first,correct=true;
            api=async (path,body,options)=>{
              if(path==='/ocr/setup')return {enabled:true};
              if(path==='/ocr/next'){
                rendered++;
                presentedAt=Date.now();
                if(bands){
                  context.fillStyle='#101820';context.fillRect(0,350,1024,150);
                  context.fillStyle='white';context.fillText(samples.length%2?'ACTIVE':'READY',40,430);
                } else if(samples.length===7){
                  context.fillStyle='#101820';context.fillRect(0,0,1024,600);
                  context.fillStyle='white';context.fillText('HELLO TEST',40,80);
                }
                begin=performance.now();
                return {id:'f',engine:bands&&samples.length<8?'incremental':'auto',expires:Date.now()+5000,after:0};
              }
              if(path==='/ocr/result'){
                const elapsed=Math.round((performance.now()-begin)*100)/100;
                if(bands){
                  samples.push([elapsed,!!body.incremental,body.lines.map(l=>l.text).sort(),body.ocr_region]);
                  if(samples.length===16){
                    result.same=samples.slice(0,8).every((s,i)=>JSON.stringify(s[2])===JSON.stringify(samples[i+8][2]));
                    stop.abort();
                  }
                  return {};
                }
                if(!samples.length)first=JSON.stringify(body.lines);
                else if(samples.length<7)correct=correct&&first===JSON.stringify(body.lines);
                samples.push([elapsed,body.cached||false,body.frame]);
                if(samples.length===8){
                  result.invalidated=JSON.stringify(body.lines)!==first && !!body.lines?.length;
                  stop.abort();
                }
                return {};
              }
              return original(path,body,options);
            };
            await serveOcr(session,stop.signal);
            api=original;session=null;
            result.samples=samples;result.correct=correct;
            return JSON.stringify(result);
          }
          if (serial === '--measure') {
            const signal=new AbortController().signal;
            canvas.width=1600;canvas.height=960;
            const draw=(stamp)=>{
              context.fillStyle='#182238';context.fillRect(0,0,1600,960);
              context.fillStyle='#ff0000';context.fillRect(995,495,11,11);
              rendered++; presentedAt=stamp;
              shownFrame={displayed_ms:Date.now(),received_ms:stamp,stream_frame:rendered};
              pendingSnapshot?.();
            };
            const after=Date.now();
            const job={engine:'preview',expires:after+2000,after,after_frame:1};
            draw(after-1);
            const pending=waitForSnapshot(job,signal);
            setTimeout(()=>draw(after),10);
            setTimeout(()=>draw(Date.now()),40);
            const shot=await pending;
            result.fresh=shot.frame===3&&shot.captured>after;
            result.preview=[shot.image_width,shot.image_height];
            const png=snapshot({...job,engine:'png',box:[900,400,200,200]});
            const img=new Image(); img.src='data:image/png;base64,'+png.data;
            await img.decode();
            const buf=document.createElement('canvas');buf.width=200;buf.height=200;
            const ctx=buf.getContext('2d');
            ctx.drawImage(img,0,0);
            result.pixel=Array.from(ctx.getImageData(100,100,1,1).data);
            result.timeout=(await waitForSnapshot({...job,after_frame:3,expires:Date.now()+100},signal)).expired;
            return JSON.stringify(result);
          }
          if (serial === '--overlay') {
            // Feed the production capture loop a synthetic overlay. No device input.
            const original = api;
            const signal = new AbortController();
            const now = Date.now();
            session = 'overlay';
            presentedAt = now-5;
            const g=document.getElementById('screen').getContext('2d');
            g.fillStyle='#202636';g.fillRect(0,0,1600,960);
            g.fillStyle='white';g.font='48px sans-serif';g.fillText('播放页面',280,245);
            const bar=()=> {
              g.fillStyle='#101820'; g.fillRect(0,800,1600,160);
              g.fillStyle='white';
              ['播放','切歌','原唱','音量'].forEach((text,i)=>g.fillText(text,210+i*320,880));
              presentedAt=Date.now();rendered++;
            };
            setTimeout(bar,115);
            setTimeout(()=>g.clearRect(0,800,1600,160),715);
            api = async (path, body, options) => {
              if (path==='/ocr/next') return {id:'overlay',expires:now+3000,after:now};
              if (path==='/ocr/result') {
                result.received=Date.now()-now;
                result.target=body.lines?.map(l=>l.text);
                result.engine=body.engine;
                result.captured=body.captured-now;
                result.failure=body.error || '';
                signal.abort();
                return {};
              }
              return original(path,body,options);
            };
            await serveOcr(session,signal.signal);
            session=null;
            api=original;
            return JSON.stringify(result);
          }
          if (serial) {
            for(let i=0;i<60 && !Array.from(document.getElementById('devices').options).some(o=>o.value===serial);i++)
              await wait(100);
            await pickDevice(serial);
            document.getElementById('start').click();
            for(let i=0;i<(benchmark?500:120) && document.getElementById('open-ocr').disabled;i++) await wait(100);
            result.stream = document.getElementById('status').textContent;
            result.frame = document.getElementById('stats').textContent;
            if(document.getElementById('open-ocr').disabled) throw Error('No live frames');
            result.diagnostics = document.getElementById('diagnostics-panel').offsetWidth;
            result.environment = !document.getElementById('environment').hidden;
            if (agentBench) {
              for(let i=0;i<90;i++){
                const {stats}=await api('/agent/info');
                if(stats.some(row=>row.name==='mirror_stream_health'&&row.calls>=2))break;
                await wait(1000);
              }
              result.calls=(await api('/agent/info')).stats;
              return JSON.stringify(result);
            }
            if (assertionsBench) {
              const el=id=>document.getElementById('ae-'+id);
              const choose=(id,v)=>{el(id).value=v;el(id).dispatchEvent(new Event('input'));el(id).dispatchEvent(new Event('change'));};
              const set=(id,v)=>{el(id).value=v;el(id).dispatchEvent(new Event('input'));};
              const go=async id=>{await el(id).onclick();return el('message').textContent;};
              const load=async type=>{
                choose('type',type);
                const message=await go('read');
                result[type+'Read']=message;
                if(el('choices').options.length<2)return false;
                choose('choices','1');
                return true;
              };
              document.getElementById('open-assertions').click();
              const pane=document.getElementById('assertions');
              result.editor=pane.open;
              const sample=el('image').getContext('2d').getImageData(0,0,1,1).data;
              result.darkSample=Math.max(...sample.slice(0,3))<32;
              result.overflow=[pane,el('fields'),el('stage')].map(d=>d.scrollWidth-d.clientWidth);
              const add=()=>el('add').click();
              let found=false;
              for(let attempt=0;attempt<6&&!found;attempt++){
                await wait(900);
                found=await load('ocr');
              }
              if(found){
                result.ocr=await go('test');
                add();
              }else{
                set('query','Mirror Copilot for Android');
                choose('absent','yes');
                result.emptyGuard=await go('test');
              }
              if(await load('ui')){
                result.ui=await go('test');
                add();
              }else{
                choose('field','class');
                result.classRead=await go('read');
                if(el('choices').options.length>1){choose('choices','1');add();}
              }
              choose('type','color');
              set('tol','255');
              set('min','600');
              const img=el('image');
              const r=img.getBoundingClientRect();
              const pointer=(event,x,y)=>img['onpointer'+event]({isPrimary:true,pointerId:1,
                clientX:r.left+(x+.5)*r.width/img.width,clientY:r.top+(y+.5)*r.height/img.height});
              img.setPointerCapture=()=>{};
              pointer('down',0,0);pointer('up',0,0);
              result.picker=/^#[0-9a-f]{6}$/i.test(el('color').value);
              pointer('down',0,0);pointer('up',29,19);
              result.box=el('area').textContent;
              result.mixed=await go('run');
              result.checks=el('results').querySelectorAll('small').length;
              el('plus').click();
              choose('type','color');set('tol','255');set('min','601');set('timeout','300');
              pointer('down',0,0);pointer('up',29,19);
              set('failure','continue');
              el('evidence').checked=true;
              el('plus').click();choose('type','color');set('tol','255');
              result.negative=await go('run');
              result.evidence=!el('shot').hidden;
              result.report=!el('export').disabled;
              choose('type','png');
              pointer('down',10,10);pointer('up',39,39);el('crop').click();
              result.template=!!el('template').querySelector('img');
              result.templateRun=await go('test');
              choose('type','reference');
              result.baseline=await go('base');
              set('tol','255');choose('absent','yes');
              result.referenceRun=await go('test');
              el('close').click();
              await stop();
              return JSON.stringify(result);
            }
            if (testAction) {
              document.querySelector('[data-owner=test]').click();
              await wait(7000);
              document.querySelector('[data-owner=user]').click();
              await wait(400);
              await stop();
              return JSON.stringify(result);
            }
            if (recording) {
              const btn=document.getElementById('record');
              for(let i=0;i<40 && btn.disabled;i++) await wait(100);
              const grant=document.querySelector('[data-grant=record]');
              if(!grant.checked)grant.click();
              for(let i=0;i<40 && !grant.checked;i++) await wait(100);
              if(!grant.checked)throw Error('Recording authorization failed');
              btn.click(); await wait(3300);
              result.manual = document.getElementById('record-state').textContent;
              btn.click();await wait(700);
              result.saved = document.getElementById('record-state').textContent;
              document.querySelector('[data-owner=test]').click();
              await wait(8500);
              document.querySelector('[data-owner=user]').click();
              await wait(400);
            }
            result.guide = !document.getElementById('ocr-guide').hidden;
            if (pixelBench) {
              const run=document.getElementById('case-run');
              document.getElementById('case-plan').value=JSON.stringify({steps:[{conditions:[{color:'000000',tolerance:255}]}]});
              run.click();
              for(let j=0;j<100 && run.disabled;j++)await wait(50);
              result.caseStatus=document.getElementById('analysis-status').textContent;
              if (queueBench) {
                // Emulate a slow main-frame wait without pausing the video or sending input.
                const capture=waitForSnapshot;
                waitForSnapshot=async(job,signal)=>{
                  await wait(350);
                  return capture(job,signal);
                };
              }
              await wait(queueBench ? 20000 : 35000);
              await stop();
              return JSON.stringify(result);
            }
            if (checkOCR) await wait(benchmark ? 55000 : 12000);
            document.getElementById('open-ocr').click();
            const live=document.getElementById('ocr-view');
            for(let i=0;i<150;i++){
              await wait(100);
              const d=live.contentDocument;
              result.lines = d?.querySelectorAll('section div').length || 0;
              result.timing = d?.querySelector('output')?.textContent || '';
              if(result.lines) break;
            }
            document.getElementById('close-ocr').click();
            await stop();
            return JSON.stringify(result);
          }
          const c = document.getElementById('screen'), g = c.getContext('2d');
          g.fillStyle = '#111';g.fillRect(0,0,c.width,c.height);
          g.fillStyle = '#fff'; g.font = '70px sans-serif';g.fillText('本地视频',300,350);
          try {
            const codec = 'avc1.420032';
            let decoded = false, codecError;
            const onError = e => { codecError = String(e); };
            const decoder = new VideoDecoder({error:onError,output:frame=>{
              g.drawImage(frame,0,0); frame.close(); decoded=true;
            }});
            decoder.configure({codec, optimizeForLatency:true});
            const encoder = new VideoEncoder({error:onError,output:chunk=>decoder.decode(chunk)});
            encoder.configure({codec,width:c.width,height:c.height,bitrate:4000000,
                               framerate:30,avc:{format:'annexb'}});
            const frame = new VideoFrame(c,{timestamp:0});
            encoder.encode(frame,{keyFrame:true});
            frame.close();
            await encoder.flush();
            await decoder.flush();
            result.roundtrip = decoded;
            if(codecError) result.codecError=codecError;
            encoder.close();decoder.close();
          } catch(e) {result.codecError=String(e)}
          const dlg = document.getElementById('ocr-panel'), frame = document.getElementById('ocr-view');
          dlg.showModal();frame.src='/ocr/index.html';
          for(let i=0;i<150;i++){
            await wait(100);
            const d=frame.contentDocument;
            result.ocr = d?.querySelector('section')?.innerText || '';
            result.timing = d?.querySelector('output')?.textContent || '';
            if(result.ocr) break;
          }
        }catch(e){result.error=String(e)}
        return JSON.stringify(result);
        """, arguments: ["code": ProcessInfo.processInfo.environment["RTC_TEST_CODE"] ?? "", "agentBench": CommandLine.arguments.contains("--agent-bench"), "assertionsBench": CommandLine.arguments.contains("--assertions"), "queueBench": CommandLine.arguments.contains("--queue-bench"), "pixelBench": CommandLine.arguments.contains("--pixels"), "benchmark": CommandLine.arguments.contains("--bench"), "testAction": CommandLine.arguments.contains("--actions"), "recording": CommandLine.arguments.contains("--record"), "checkOCR": CommandLine.arguments.contains("--ocr"), "serial": CommandLine.arguments.dropFirst().first ?? ""], in: nil, in: .page) { result in
            print(result)
            if CommandLine.arguments.contains("--assertion-fixture"),
               let path = ProcessInfo.processInfo.environment["ASSERTION_PREVIEW"] {
                let config = WKSnapshotConfiguration()
                config.snapshotWidth = 620
                view.takeSnapshot(with: config) { image, _ in
                    if let data = image?.tiffRepresentation,
                       let bitmap = NSBitmapImageRep(data: data),
                       let png = bitmap.representation(using: .png, properties: [:]) {
                        try? png.write(to: URL(fileURLWithPath: path))
                    }
                    NSApp.terminate(nil)
                }
                return
            }
            NSApp.terminate(nil)
        }
    }
}
#endif
