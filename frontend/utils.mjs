export const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const money=n=>'₹'+Number(n??0).toLocaleString('en-IN');
export function createSSEParser(onEvent){
  let buffer='';const decoder=new TextDecoder();
  function consume(text){buffer+=text;let end;while((end=buffer.indexOf('\n\n'))!==-1){const block=buffer.slice(0,end);buffer=buffer.slice(end+2);const lines=block.split('\n');const kind=lines.find(x=>x.startsWith('event: '))?.slice(7);const raw=lines.filter(x=>x.startsWith('data: ')).map(x=>x.slice(6)).join('\n');if(raw&&kind)onEvent(kind,JSON.parse(raw));}}
  return {push(bytes){consume(decoder.decode(bytes,{stream:true}));},finish(){consume(decoder.decode());if(buffer.trim())throw new Error('Incomplete SSE event');}};
}
