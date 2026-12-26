'use strict';

// Only retain the pixels of two recent OCR inputs. Compare every byte before
// borrowing text from another frame. Timing always belongs to the new draw.
class TextCache {
  constructor(){this.entries=[];}
  lookup(job,width,height,frame,read){
    const rect=job.box || [0,0,width,height];
    const key=[job.engine,width,height,...rect].join('/');
    const old=this.entries.find(e=>e.key===key);
    if(old && old.frame===frame) return old;
    const pixels=new Uint32Array(read(...rect).data.buffer);
    let same=old && pixels.length===old.pixels.length;
    if(same)for(let i=0;i<pixels.length;i++)if(pixels[i]!==old.pixels[i]){same=false;break;}
    if(same){old.frame=frame;return old;}
    return {frame,key,pixels};
  }
  store(entry,result){
    entry.engine=result.engine;
    entry.lines=result.lines;
    this.entries=[entry,...this.entries.filter(e=>e.key!==entry.key)].slice(0,2);
  }
}

// Sample a small grid only on demand. Bounds describe changed cells, never
// replace full-resolution pixels for screenshot coordinates or input.
function compareCells(a,b,ignore,delta){
  const [x,y,w,h]=b.box;
  let changed=0,total=0, x0=b.cols,y0=b.rows,x1=0,y1=0;
  for(let j=0;j<b.rows;j++)for(let i=0;i<b.cols;i++){
    const cx=x+(i+.5)*w/b.cols,cy=y+(j+.5)*h/b.rows;
    if(ignore.some(([l,t,r,s])=>cx>=l&&cy>=t&&cx<l+r&&cy<t+s))continue;
    total++;
    const k=(j*b.cols+i)*4;
    if(Math.max(Math.abs(a.data[k]-b.data[k]),Math.abs(a.data[k+1]-b.data[k+1]),Math.abs(a.data[k+2]-b.data[k+2]))<delta)continue;
    changed++; x0=Math.min(x0,i); y0=Math.min(y0,j); x1=Math.max(x1,i+1); y1=Math.max(y1,j+1);
  }
  if(!total)throw Error('忽略区域覆盖了全部检测点');
  const left=Math.floor(x0*w/b.cols), top=Math.floor(y0*h/b.rows);
  return {ratio:changed/total, changed_box:changed?[x+left,y+top,Math.ceil(x1*w/b.cols)-left,Math.ceil(y1*h/b.rows)-top]:null};
}

function observer(signal){
  const refs=new Map();
  const grid=document.createElement('canvas'),ctx=grid.getContext('2d',{willReadFrequently:true});
  return async (job,cancelled=()=>false)=>{
    const {condition,baseline_id,ignore=[],delta=24,threshold=.01,stable_ms=300}=job.external;
    let ref=refs.get(baseline_id);
    if(baseline_id&&!ref)throw Error('画面基准已过期，请重新采样');
    const box=job.box||ref?.box||[0,0,canvas.width,canvas.height];
    const [x,y,w,h]=box;
    const version=geometryVersion;
    if(ref&&(ref.version!==version||ref.box.join()!==box.join()))throw Error('画面尺寸或采样区域已变化');
    if([box,...ignore].some(([l,t,r,s])=>l+r>canvas.width||t+s>canvas.height))throw Error('检测范围超出投屏');
    grid.width=Math.min(160,w);grid.height=Math.min(96,h);
    let last=0,stableSince,report;
    const start=performance.now();
    while(!signal.aborted && !cancelled() && Date.now()<job.expires-15){
      if(version!==geometryVersion)throw Error('投屏尺寸已变化');
      if(rendered!==last && (!job.after||presentedAt>job.after)){
        ctx.drawImage(canvas,x,y,w,h,0,0,grid.width,grid.height);
        const sample={box,version,cols:grid.width,rows:grid.height,data:ctx.getImageData(0,0,grid.width,grid.height).data};
        last=rendered;
        const diff=compareCells(ref||sample,sample,ignore,delta);
        report={...diff,frame:last,captured:presentedAt,...shownFrame,box};
        if(condition==='baseline'){
          refs.set(job.id,sample);
          if(refs.size>4)refs.delete(refs.keys().next().value);
          return {...report,baseline_id:job.id,matched:true};
        }
        if(condition==='compare'||(condition==='change'&&diff.ratio>=threshold))
          return {...report,matched:diff.ratio>=threshold};
        if(!ref||(condition==='stable'&&diff.ratio>=threshold)){
          ref=sample;stableSince=performance.now();
        }
        if(stableSince===undefined)stableSince=performance.now();
      }
      if(condition==='stable'&&report&&performance.now()-stableSince>=stable_ms)
        return {...report,matched:true,observed_ms:Math.round(performance.now()-start)};
      await new Promise(r=>setTimeout(r,Math.min(40,Math.max(1,job.expires-Date.now()-18))));
    }
    return {...report,timed_out:true,matched:false};
  };
}

// Restrict incremental inference to page inspection. Keep whole text rows and
// expand through old line boxes so an edited or removed line cannot survive.
function changedBand(previous,pixels,width,height){
  if(!previous || previous.engine!=='vision')return null;
  const old=previous.pixels;
  let lo=0,hi=pixels.length;
  while(lo<hi && old[lo]===pixels[lo])lo++;
  if(lo===hi)return null;
  while(hi>lo && old[hi-1]===pixels[hi-1])hi--;
  let top=Math.max(0,Math.floor(lo/width)-40);
  let bottom=Math.min(height,Math.ceil(hi/width)+40);
  let grew;
  do {
    if(bottom-top>height*.55)return null;
    grew=false;
    for(const {box:[,y,,h]} of previous.lines){
      if(y>=bottom || y+h<=top)continue;
      const a=Math.max(0,y-6), b=Math.min(height,y+h+6);
      if(a<top || b>bottom){
        top=Math.min(top,a);bottom=Math.max(bottom,b);grew=true;
      }
    }
  } while(grew);
  return [0,top,width,bottom-top];
}

function sameTarget(entry,rect,width,read){
  if(!entry)return false;
  const [x,y,w,h]=rect;
  const pixels=new Uint32Array(read(...rect).data.buffer);
  for(let j=0;j<h;j++)for(let i=0;i<w;i++)
    if(pixels[j*w+i]!==entry.pixels[(y+j)*width+x+i])return false;
  return true;
}
