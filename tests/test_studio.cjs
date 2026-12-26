const {test}=require('node:test');
const assert=require('node:assert/strict');
const {navigationPlan}=require('../web/studio.js');
test('literal navigation with final OCR check',()=>{
  const plan=navigationPlan('向下两次，然后向右，确定后等待设置。');
  assert.deepEqual(plan.map(s=>s.key),[20,20,22,23]);
  assert.deepEqual(plan[3],{key:23,condition:'text',text:'设置'});
  assert.equal(navigationPlan('返回八次').length,8);
});
test('reject ambiguous or unbounded input before execution',()=>{
  for(const s of ['下八次，返回','下，点击所有','向下两次，','上后等待','等待','下0次','上下','执行命令',''])
    assert.throws(()=>navigationPlan(s));
});
