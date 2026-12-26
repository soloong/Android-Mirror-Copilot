const test=require('node:test');
const assert=require('node:assert/strict');
const {maskCase,maskCredentials}=require('../web/privacy.js');
test('redacts common secrets while retaining ordinary parameters',()=>{
  const data=[{uri:'demo://detail?%74oken=private&id=42&api_key=private#private',
    steps:[{expected:'Bearer private'}],notes:'{"password":"private"}'}];
  const masked=maskCase(data);
  assert.ok(!JSON.stringify(masked).includes('private'));
  assert.ok(masked[0].uri.includes('id=42'));
  assert.ok(data[0].uri.includes('private'));
  assert.ok(!maskCredentials('https://' + 'user:private@example.org?a=1&sign=private').includes('private'));
});
