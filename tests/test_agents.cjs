const {test}=require('node:test');
const assert=require('node:assert/strict');
const {agentConfig}=require('../web/agents.js');
test('client presets keep full, lite and standalone OCR paths distinct',()=>{
  const app={command:'python3',args:['-B','/Apps/Mirror Copilot for Android/copilot_mcp.py']},ocr={command:'python3',args:['-B','ocr_mcp.py']};
  for(const p of ['lite','full','ocr']){
    const name='android_copilot'+(p==='full'?'':'_'+p);
    const args=p==='lite'?[...app.args,'--lite']:p==='ocr'?ocr.args:app.args;
    for(const client of ['vscode','claude','gemini','qwen','cursor','json']){
      const data=JSON.parse(agentConfig(client,p,app,ocr));
      assert.deepEqual(data[client==='vscode'?'servers':'mcpServers'][name].args,args);
    }
    assert.deepEqual(JSON.parse(agentConfig('opencode',p,app,ocr)),
      {mcp:{[name]:{type:'local',command:[app.command,...args]}}});
    assert.ok(agentConfig('codex',p,app,ocr).includes(JSON.stringify(args)));
  }
  assert.equal(app.args.length,2);
});

test('each localized README includes the generated read-only agent presets',()=>{
  const fs=require('node:fs');
  const path=require('node:path');
  const setup={command:'/usr/bin/python3',args:['-B','/path/to/Android-Mirror-Copilot/copilot_mcp.py']};
  for(const suffix of ['', '.en', '.zh-CN', '.ja', '.ko', '.de', '.fr', '.es']){
    const doc=fs.readFileSync(path.join(__dirname,'..','README'+suffix+'.md'),'utf8');
    assert.ok(doc.includes('id="clients"') && doc.includes('](#clients)'),suffix);
    for(const client of ['Claude Code','Codex','Cursor CLI','VS Code','Gemini CLI','OpenCode','Qwen Code','MCP Inspector']){
      assert.ok(doc.includes('| **'+client+'**'),suffix+' matrix '+client);
    }
    const anchor=doc.match(/\[Agent · MCP\]\(#([^)]+)\)/);
    assert.ok(anchor && doc.split('\n').some(line=>line.startsWith('## ') &&
      line.slice(3).toLowerCase().replaceAll(' ','-')===anchor[1]),suffix);
    for(const client of ['codex','claude','cursor']){
      assert.ok(doc.includes(agentConfig(client,'full',setup).trim()),suffix+' full '+client);
    }
    for(const client of ['codex','claude','cursor','gemini','qwen','opencode','vscode','json']){
      assert.ok(doc.includes(agentConfig(client,'lite',setup).trim()),suffix+' '+client);
    }
  }
});
