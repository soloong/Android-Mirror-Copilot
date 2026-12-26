'use strict';
// Worker-local, bounded references. All coordinates are full-resolution pixels.
const refs=new Map();
function rect(frame,box){
  const [x,y,w,h]=box||[0,0,frame.width,frame.height];
  if(x<0||y<0||w<1||h<1||x+w>frame.width||y+h>frame.height)throw Error('像素区域超出原图');
  return [x,y,w,h];
}
function scan(frame,box,other,color,tolerance){
  const [x,y,w,h]=box, a=frame.data, b=other?.data;
  const rgb=color?parseInt(color.replace('#',''),16):0;
  const red=rgb>>16, green=(rgb>>8)&255, blue=rgb&255;
  let count=0,x0=x+w,y0=y+h,x1=-1,y1=-1,first=null,maxDelta=0;
  for(let j=y;j<y+h;j++){
    let k=4*(j*frame.width+x),start=-1,end=-1;
    if(b){
      for(let i=x;i<x+w;i++,k+=4){
        const d=Math.max(Math.abs(a[k]-b[k]),Math.abs(a[k+1]-b[k+1]),Math.abs(a[k+2]-b[k+2]));
        maxDelta=Math.max(maxDelta,d);
        if(d<=tolerance)continue;
        if(start<0)start=i;
        end=i;count++;
      }
    } else {
      for(let i=x;i<x+w;i++,k+=4){
        if(Math.abs(a[k]-red)>tolerance||Math.abs(a[k+1]-green)>tolerance||Math.abs(a[k+2]-blue)>tolerance)continue;
        if(start<0)start=i;
        end=i;count++;
      }
    }
    if(start<0)continue;
    if(!first)first=[start,j];
    x0=Math.min(x0,start);y0=Math.min(y0,j);x1=Math.max(x1,end);y1=j;
  }
  const bounds=count?[x0,y0,x1-x0+1,y1-y0+1]:null;
  return b?{changed_pixels:count,changed_box:bounds,ratio:count/(w*h),max_delta:maxDelta,identical:maxDelta===0}
    :{matched:count>0,pixels:count,bounds,first,ratio:count/(w*h)};
}
function match(frame,box,t,region,tol,limit,expires){
  const [x,y,w,h]=box,[tx,ty,tw,th]=rect(t,region),a=frame.data,b=t.data;
  const offsets=new Int32Array(tw*th),source=new Int32Array(tw*th);
  let n=0,low=Infinity,high=-1,dark=0,bright=0;
  for(let j=0;j<th;j++)for(let i=0;i<tw;i++){
    const k=4*((ty+j)*t.width+tx+i);
    if(!b[k+3])continue;
    const luma=b[k]+2*b[k+1]+b[k+2];
    if(luma<low){low=luma;dark=n;}
    if(luma>high){high=luma;bright=n;}
    offsets[n]=4*(j*frame.width+i);source[n++]=k;
  }
  if(!n)throw Error('模板没有可见像素');
  // Test contrasting anchors first. A candidate must pass every unmasked pixel.
  for(const list of [offsets,source]){
    [list[0],list[dark]]=[list[dark],list[0]];
    if(n>1){
      const k=bright===0?dark:bright;
      [list[1],list[k]]=[list[k],list[1]];
    }
  }
  const matches=[];
  let checked=0,truncated=false;
  for(let j=y;j<=y+h-th;j++){
    let start=4*(j*frame.width+x);
    candidate: for(let i=x;i<=x+w-tw;i++,start+=4){
      let worst=0,sum=0;
      for(let z=0;z<n;z++){
        if((++checked&65535)===0 && Date.now()>=expires-80)throw Error('模板搜索超时，请缩小 box');
        const k=start+offsets[z],m=source[z];
        const d=Math.max(Math.abs(a[k]-b[m]),Math.abs(a[k+1]-b[m+1]),Math.abs(a[k+2]-b[m+2]));
        if(d>tol)continue candidate;
        worst=Math.max(worst,d);
        sum+=d;
        if(truncated && sum>=matches[limit-1].sum)continue candidate;
      }
      matches.push({box:[i,j,tw,th],center:[i+(tw>>1),j+(th>>1)],max_delta:worst,sum});
      matches.sort((a,b)=>a.sum-b.sum);
      if(matches.length>limit){
        truncated=true;
        matches.pop();
        if(!matches[limit-1].sum)return finish();
      }
    }
  }
  return finish();
  function finish(){
    return {matched:!!matches.length,truncated,
      matches:matches.map(({sum,...m})=>({...m,mean_delta:sum/n}))};
  }
}
function processFrame({id,options,live,template,version,expires}){
  const {op,frame_id,reference_id,template_id,tolerance=0,limit=5}=options;
  function lookup(key){
    const item=refs.get(key);
    if(!item||item.geometry_version!==version)throw Error('存帧已失效或尺寸已变化');
    return item;
  }
  const frame=frame_id?lookup(frame_id):live;
  const {data,...metadata}=frame;
  const box=rect(frame,options.box);
  let result;
  if(op==='mirror_wait_visual'){
    const checks=options.conditions.map(c=>{
      const out=processFrame({options:c,live:frame,version,expires,template:c.template}).result;
      const hit=(out.pixels??out.changed_pixels??out.matches.length)>=(c.min_pixels??1);
      return {...out,passed:c.absent?!hit:hit};
    });
    result={checks};
  } else if(op==='mirror_visual_focus'){
    result=components(frame,box,options);
  } else if(op==='mirror_compare'&&!reference_id){
    refs.set(id,frame);
    if(refs.size>4)refs.delete(refs.keys().next().value);
    result={frame_id:id};
  } else if(op==='mirror_find_image'){
    result=match(frame,box,template||lookup(template_id),options.template_box,tolerance,limit,expires);
  } else {
    const other=reference_id?lookup(reference_id):null;
    result=scan(frame,box,other,options.color,tolerance);
  }
  return {...metadata,result:{...result,box,tolerance}};
}
if(typeof module!=='undefined')module.exports={processFrame};
else if(typeof document==="undefined")self.onmessage=({data})=>{
  try {self.postMessage(processFrame(data));}
  catch(error){self.postMessage({error:error.message});}
};

// Four-connected components in the highlight mask. Keep only the best N.
function components(frame,box,{color,tolerance=0,min_size=12,limit=5}){
  const [x,y,w,h]=box, rgb=parseInt(color.replace('#',''),16), a=frame.data;
  const mask=new Uint8Array(w*h), stack=new Uint32Array(w*h);
  for(let j=0;j<h;j++){
    let k=4*((y+j)*frame.width+x);
    for(let i=0;i<w;i++,k+=4){
      if(Math.abs(a[k]-(rgb>>16))<=tolerance && Math.abs(a[k+1]-((rgb>>8)&255))<=tolerance &&
         Math.abs(a[k+2]-(rgb&255))<=tolerance)mask[j*w+i]=1;
    }
  }
  let top=0,count=0;
  const candidates=[];
  function push(n){
    if(mask[n]===1){mask[n]=2;stack[top++]=n;}
  }
  for(let p=0;p<w*h;p++){
    if(mask[p]!==1)continue;
    push(p);
    let l=w,r=0,t=h,b=0,n=0;
    while(top){
      const q=stack[--top],i=q%w,j=(q/w)|0;
      l=Math.min(l,i);r=Math.max(r,i);t=Math.min(t,j);b=Math.max(b,j);n++;
      if(i)push(q-1);
      if(i+1<w)push(q+1);
      if(j)push(q-w);
      if(j+1<h)push(q+w);
    }
    const width=r-l+1,height=b-t+1;
    if(Math.min(width,height)<min_size)continue;
    let edges=0;
    for(let i=l;i<=r;i++)edges+=Number(!!mask[t*w+i])+Number(!!mask[b*w+i]);
    for(let j=t+1;j<b;j++)edges+=Number(!!mask[j*w+l])+Number(!!mask[j*w+r]);
    const coverage=edges/(2*(width+height)-4),fill=n/(width*height);
    if(coverage<.45 && fill<.65)continue;
    count++;
    const left=x+l,upper=y+t;
    candidates.push({box:[left,upper,width,height],center:[left+(width>>1),upper+(height>>1)],
      pixels:n,border_coverage:coverage,fill,clipped:l===0||t===0||r===w-1||b===h-1,
      margins:[left,upper,frame.width-left-width,frame.height-upper-height]});
    candidates.sort((a,b)=>b.border_coverage-a.border_coverage||b.pixels-a.pixels);
    if(candidates.length>limit)candidates.pop();
  }
  return {candidates,count,unique:count===1,matched:count>0};
}
