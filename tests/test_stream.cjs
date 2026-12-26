const {test}=require('node:test');
const assert=require('node:assert/strict');
const {StreamReader}=require('../web/stream.js');
test('fragmented and concatenated packets retain timing, payload and nonzero offsets',async()=>{
  const bytes=Buffer.alloc(300*51);
  for(let i=0;i<300;i++){
    bytes.writeBigUInt64BE((1n<<62n)+BigInt(i),51*i);
    bytes.writeUInt32BE(31,51*i+8);
    bytes.writeBigUInt64BE(BigInt(700+i),51*i+12);
    bytes.fill(i%255,51*i+20,51*i+51);
  }
  for(const len of [1,7,20,44,51,271,bytes.length]){
    let pos=0;
    const stream=new StreamReader({read:async()=>pos>=bytes.length?{done:true}:{value:bytes.subarray(pos,pos+=len)}});
    for(let i=0;i<300;i++){
      const header=await stream.header(20);
      assert.equal(header.getBigUint64(0),(1n<<62n)+BigInt(i));
      assert.equal(header.getBigUint64(12),BigInt(700+i));
      const payload=await stream.read(header.getUint32(8));
      assert.ok(Buffer.from(payload).equals(Buffer.alloc(31,i%255)));
      if(len===bytes.length)assert.equal(payload.buffer,bytes.buffer);
    }
    await assert.rejects(stream.read(1),/断开/);
    await assert.rejects(stream.read(17*1024*1024),/异常/);
  }
});
