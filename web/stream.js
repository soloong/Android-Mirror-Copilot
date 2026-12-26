'use strict';
// Keep a view into the unread tail. Only a packet crossing chunks needs a copy.
class StreamReader {
  constructor(reader){this.reader=reader;this.tail=new Uint8Array();}
  async read(size){
    if(!Number.isInteger(size)||size<1||size>16*1024*1024)throw Error('视频包大小异常');
    let joined,offset=0;
    while(offset<size){
      if(!this.tail.length){
        const {done,value}=await this.reader.read();
        if(done)throw Error('设备已断开，请重新启动投屏');
        this.tail=value;
        if(!value.length)continue;
      }
      const n=Math.min(size-offset,this.tail.length);
      const piece=this.tail.subarray(0,n);
      this.tail=this.tail.subarray(n);
      if(n===size)return piece;
      joined??=new Uint8Array(size);
      joined.set(piece,offset);
      offset+=n;
    }
    return joined;
  }
  async header(length){
    const bytes=await this.read(length);
    return new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  }
}
if(typeof module!=='undefined')module.exports={StreamReader};
