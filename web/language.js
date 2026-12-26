'use strict';
// Bind the original interface before the app adds device names, OCR or case data.
// Only these static nodes and explicit ui() calls participate in localization.
const interfaceLanguage=(()=>{
  const languages={en:'English','zh-CN':'简体中文',ja:'日本語',ko:'한국어',de:'Deutsch',fr:'Français',es:'Español'};
  const selectors=[...document.querySelectorAll('[data-language]')];
  const bindings=[];
  const automatic={en:'System default','zh-CN':'跟随系统',ja:'システム設定',ko:'시스템 설정',de:'Systemsprache',fr:'Langue du système',es:'Idioma del sistema'};
  let current='', preference='';
  function translate(source){
    if(typeof source!=='string')return source;
    const key=source.trim();
    const value=window.mirrorMessages[current]?.[key];
    return value ? source.replace(key,()=>value) : source;
  }
  function bind(element,attribute,source){
    if(!source || !/[\u4e00-\u9fff]/.test(source))return;
    bindings.push(()=> {
      if(attribute)element.setAttribute(attribute,translate(source));
      else element.nodeValue=translate(source);
    });
  }
  const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  while(walker.nextNode()){
    const node=walker.currentNode;
    if(!node.parentElement.closest('script,style,textarea,[data-literal]'))bind(node,null,node.nodeValue);
  }
  for(const element of document.querySelectorAll('[placeholder],[aria-label],[title]')){
    for(const name of ['placeholder','aria-label','title'])bind(element,name,element.getAttribute(name));
  }
  function apply(code){
    if(typeof code!=='string'||(code!=='system'&&!Object.hasOwn(languages,code))||code===preference)return;
    preference=code;
    current=code==='system'?window.mirrorSystemLanguage:code;
    document.documentElement.lang=current;
    for(const render of bindings)render();
    for(const select of selectors){
      select.options[0].textContent=automatic[current];
      select.value=code;
      select.title=languages[current];
    }
    window.dispatchEvent(new Event('languagechange-ui'));
    for(const frame of document.querySelectorAll('iframe')){
      frame.contentWindow?.postMessage({mirrorLanguage:code},location.origin);
    }
  }
  for(const select of selectors){
    select.add(new Option('System default','system'));
    for(const [code,label] of Object.entries(languages))select.add(new Option(label,code));
    select.onchange=async()=>{
      for(const picker of selectors)picker.disabled=true;
      try{
        const result=await api('/language',{language:select.value});
        apply(result.language);
        window.webkit?.messageHandlers?.environment?.postMessage({language:preference});
        if(parent!==window)parent.postMessage({mirrorLanguage:preference},location.origin);
      }catch(error){
        select.value=preference;
        alert(translate('语言保存失败')+' · '+error.message);
      }finally{for(const picker of selectors)picker.disabled=false;}
    };
  }
  addEventListener('message',event=>{
    if(event.origin!==location.origin||!event.data?.mirrorLanguage)return;
    if(event.source===parent||[...document.querySelectorAll('iframe')].some(f=>f.contentWindow===event.source))
      apply(event.data.mirrorLanguage);
  });
  apply(window.mirrorLanguage);
  return {apply,translate};
})();
function ui(source){return interfaceLanguage.translate(source);}
