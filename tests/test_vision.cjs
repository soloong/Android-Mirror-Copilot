const {test}=require('node:test');
const assert=require('node:assert/strict');
const {processFrame}=require('../web/vision.js');
const frame=(w,h)=>({width:w,height:h,geometry_version:1,data:new Uint8ClampedArray(w*h*4).fill(255)});
function pixel(f,x,y,r,g,b,a=255){f.data.set([r,g,b,a],4*(y*f.width+x));}
function compute(live,options,id='base',version=1){
  return processFrame({live,options,id,version,expires:Date.now()+5000}).result;
}
test('single-pixel changes, exact ROI, tolerance boundaries and lifetime',()=>{
  const f=frame(80,60),g=frame(80,60);
  compute(f,{op:'mirror_compare'});
  pixel(g,21,22,246,255,255);
  pixel(g,79,59,245,255,255);
  const r=compute(g,{op:'mirror_compare',reference_id:'base',tolerance:9});
  assert.equal(r.changed_pixels,1);
  assert.deepEqual(r.changed_box,[79,59,1,1]);
  assert.equal(r.max_delta,10);
  const c=compute(g,{op:'mirror_find_color',color:'#f5ffff',box:[1,1,30,30],tolerance:1});
  assert.equal(c.pixels,1);
  assert.deepEqual(c.bounds,[21,22,1,1]);
  assert.throws(()=>compute(g,{op:'mirror_compare',reference_id:'base'},'b',2));
  for(let k=0;k<4;k++)compute(g,{op:'mirror_compare'},'ref'+k);
  assert.throws(()=>compute(g,{op:'mirror_compare',reference_id:'base'}));
});
test('100 known translations including edges, bounded noise and absent controls',()=>{
  for(let k=0;k<100;k++){
    const f=frame(91,80),g=frame(91,80);
    const x=k===0?80:k*7%81,y=k===0?71:k*11%72;
    for(let j=0;j<9;j++)for(let i=0;i<11;i++){
      const v=(k+20*i+45*j)%200;
      pixel(f,i+1,j+1,v,80,20);
      pixel(g,x+i,y+j,v+(k%8)+1,80,20);
    }
    compute(f,{op:'mirror_compare'},'src');
    const q={op:'mirror_find_image',template_id:'src',template_box:[1,1,11,9],tolerance:8};
    const result=compute(g,q);
    assert.deepEqual(result.matches.map(m=>m.box),[[x,y,11,9]]);
    assert.equal(compute(g,{...q,tolerance:0}).matched,false);
    assert.equal(compute(frame(91,80),q).matched,false);
  }
});
test('transparent PNG mask, edge coordinates, multiple matches and truncation',()=>{
  const template=frame(3,2),live=frame(8,5);
  pixel(template,0,0,0,0,0,0);
  pixel(template,1,1,0,1,2);
  pixel(live,1,1,0,1,2);pixel(live,6,4,0,1,2);
  const query={template,live,options:{op:'mirror_find_image',limit:1}};
  const r=processFrame(query).result;
  assert.deepEqual(r.matches[0].box,[0,0,3,2]);assert.ok(r.truncated);
  query.options.box=[5,3,3,2];
  assert.deepEqual(processFrame(query).result.matches[0].box,[5,3,3,2]);
  template.data.fill(0);
  assert.throws(()=>processFrame(query));
});
test('an exact match ranks ahead of earlier near matches even with limit=1',()=>{
  const template=frame(1,1),live=frame(4,1);
  pixel(live,0,0,253,253,253);pixel(live,1,0,254,254,254);
  const r=processFrame({template,live,options:{op:'mirror_find_image',limit:1,tolerance:4}}).result;
  assert.deepEqual(r.matches[0].box,[2,0,1,1]);
  assert.equal(r.matches[0].mean_delta,0);
  assert.ok(r.truncated);
});
test('measure 100 translated highlights, borders and ambiguous focus',()=>{
  for(let i=0;i<100;i++){
    const f=frame(180,120),x=i+1,y=i%50+2;
    for(let a=0;a<46;a++)for(let b=0;b<28;b++)
      if(!a||!b||a===45||b===27)pixel(f,x+a,y+b,253,2,1);
    const op={op:'mirror_visual_focus',color:'#ff0000',tolerance:2};
    const r=compute(f,op);
    assert.equal(r.unique,true);
    assert.deepEqual(r.candidates[0].box,[x,y,46,28]);
    assert.deepEqual(r.candidates[0].center,[x+23,y+14]);
    assert.equal(r.candidates[0].border_coverage,1);
    assert.equal(compute(f,{...op,tolerance:1}).count,0);
    for(let j=150;j<180;j++)for(let k=90;k<120;k++)pixel(f,j,k,255,0,0);
    const both=compute(f,{...op,limit:1});
    assert.equal(both.unique,false);
    assert.equal(both.count,2);
  }
});
test('same-frame visual assertions apply thresholds, inverse and reference',()=>{
  const f=frame(32,32);
  compute(f,{op:'mirror_compare'},'previous');
  const next=frame(32,32);
  pixel(next,0,0,255,0,0);
  const r=compute(next,{op:'mirror_wait_visual',conditions:[
    {op:'mirror_find_color',color:'ff0000',min_pixels:2},
    {op:'mirror_find_color',color:'000000',absent:true},
    {op:'mirror_compare',reference_id:'previous'},
    {op:'mirror_find_image',template_id:'previous',template_box:[0,0,4,4],limit:1}
  ]});
  assert.deepEqual(r.checks.map(c=>c.passed),[false,true,true,true]);
});
