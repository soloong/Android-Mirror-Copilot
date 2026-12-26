'use strict';
// Only for shareable copies. Never rewrite the device request or local editor.
const credentialKey=/token|pass(?:word|wd)?|secret|session|auth|cookie|signature|^sig[n]?$|(?:api|access|private)[_-]?key|^key$|凭证|密码/i;
function maskCredentials(text){
  return text.replace(/(:\/\/)[^/\s?#@]+@/g,'$1<hidden>@')
    .replace(/(:\/\/[^\s#"']*)#[^\s"']*/g,'$1#<hidden>')
    .replace(/\bBearer\s+[^\s,"']+/gi,'Bearer <hidden>')
    .replace(/([^\s?&=,:;"'{}]{1,80})(["']?\s*(?:=(?!=)|:(?!\/\/))\s*)(?:"[^"]*"|'[^']*'|[^\s&;,#}"']+)/gu,
      (whole,key,separator)=>{
        let name=key;
        try{name=decodeURIComponent(key);}catch{}
        if(!credentialKey.test(name))return whole;
        return key+separator+(separator.includes(':')?'"<hidden>"':'<hidden>');
      });
}
function maskCase(value){
  if(typeof value==='string')return maskCredentials(value);
  if(Array.isArray(value))return value.map(maskCase);
  if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).map(
    ([k,v])=>[k,credentialKey.test(k)?'<hidden>':maskCase(v)]));
  return value;
}
if(typeof module!=='undefined')module.exports={maskCase,maskCredentials};
