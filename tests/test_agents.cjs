const {test}=require('node:test');
const assert=require('node:assert/strict');
const {agentConfig}=require('../web/agents.js');
test('client presets keep full, lite and standalone OCR paths distinct',()=>{
  const app={command:'python3',args:['-B','/Apps/Mirror Copilot for Android/copilot_mcp.py']},ocr={command:'python3',args:['-B','ocr_mcp.py']};
  for(const p of ['lite','full','ocr']){
    const name='android_copilot'+(p==='full'?'':'_'+p);
    const args=p==='lite'?[...app.args,'--lite']:p==='ocr'?ocr.args:app.args;
    for(const client of ['vscode','claude','gemini','cursor','json']){
      const data=JSON.parse(agentConfig(client,p,app,ocr));
      assert.deepEqual(data[client==='vscode'?'servers':'mcpServers'][name].args,args);
    }
    assert.ok(agentConfig('codex',p,app,ocr).includes(JSON.stringify(args)));
  }
  assert.equal(app.args.length,2);
});
