"""Browser host for the same viewer and MCP tools used by chat clients."""

from html import escape

from mcp_core.apps.diagram_viewer import diagram_viewer_html
from mcp_core.core.config import MCP_SETTINGS

# Feature detection keeps this page usable without a browser agent.
WEBMCP = """
function registerDiagramTools(tools) {
  const context = document.modelContext || navigator.modelContext;
  if (!context) return;
  if (typeof context.registerTool === 'function') {
    for (const tool of tools) {
      try { Promise.resolve(context.registerTool(tool)).catch(console.warn); }
      catch (error) { console.warn(error); }
    }
  } else if (typeof context.provideContext === 'function') {
    context.provideContext({tools});
  }
}
"""


def builder_html() -> str:
    """Use the active catalog, including enabled plugins. No second render API."""
    options = "".join(
        f'<option value="{escape(name)}" data-format="{fmt}">{escape(name)}</option>'
        for name, cfg in sorted(MCP_SETTINGS.diagram_types.items())
        if (
            fmt := next(
                (f for f in ("html", "svg", "png", "jpeg") if f in cfg.formats), None
            )
        )
    )
    return (
        _PAGE.replace("<!--options-->", options)
        .replace("/*webmcp*/", WEBMCP)
        .replace("<!--viewer-->", escape(diagram_viewer_html()))
    )


_PAGE = r"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Diagram builder | UML-MCP</title>
<style>
:root{color-scheme:light dark;font:14px system-ui}
body{margin:0;display:flex;flex-direction:column;height:100dvh}
header{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:12px 16px;border-bottom:1px solid color-mix(in srgb,CanvasText 18%,transparent)}
select,button{padding:7px 10px;max-width:100%;font:inherit;border-radius:6px}
#shared{margin:0 16px 12px}
#shared textarea{width:100%;box-sizing:border-box;padding:12px;border-radius:6px;margin-bottom:8px}
#shared:not([hidden])~iframe{display:none}
iframe{width:100%;flex:1;min-height:360px;border:0}
#notice{margin:0 16px;overflow-wrap:anywhere}
</style>
<header><strong>UML-MCP</strong><label for="type">Diagram type</label>
<select id="type"><!--options--></select></header>
<div id="shared" hidden>
  <p>Rendering sends this shared source to the configured renderer.</p>
  <textarea aria-label="Shared source" rows="8"></textarea>
  <button type="button">Open in editor</button>
</div>
<div id="notice" role="status"></div>
<iframe title="Diagram builder" sandbox="allow-scripts allow-downloads" allow="clipboard-write"></iframe>
<script>
/*webmcp*/
const frame=document.querySelector('iframe'), type=document.querySelector('#type'),
      notice=document.querySelector('#notice'), types=Array.from(type.options,o=>o.value);
const initial=new URLSearchParams(location.search).get('type');
type.value=types.includes(initial)?initial:types.includes('sequence')?'sequence':types[0];
const send=msg=>frame.contentWindow.postMessage({jsonrpc:'2.0',...msg},'*');
let serial=0,session,version='2025-11-25',generation=0;
async function rpc(method,params,notify=false) {
  const id=++serial;
  const headers={'X-UML-MCP-Viewer':'1','Content-Type':'application/json',Accept:'application/json, text/event-stream'};
  if(session)headers['Mcp-Session-Id']=session;
  if(method!=='initialize')headers['MCP-Protocol-Version']=version;
  const response=await fetch('/mcp',{method:'POST',headers,signal:AbortSignal.timeout(28000),
    body:JSON.stringify({jsonrpc:'2.0',method,params,...(notify?{}:{id})})});
  if(!response.ok)throw Error('MCP '+response.status+' '+response.statusText);
  if(notify)return;
  if(method==='initialize')session=response.headers.get('Mcp-Session-Id');
  const text=await response.text();
  const packet=response.headers.get('content-type')?.includes('text/event-stream')
    ? text.split(/\r?\n\r?\n/).map(block=>block.split(/\r?\n/).filter(line=>line.startsWith('data:')).map(line=>line.slice(5)).join('\n'))
        .filter(Boolean).map(line=>JSON.parse(line)).find(msg=>msg.id===id)
    : JSON.parse(text);
  if(!packet || packet.error)throw Error(packet?.error?.message||'Missing MCP response');
  return packet.result;
}
async function connect() {
  const hello=await rpc('initialize',{protocolVersion:version,capabilities:{extensions:{'io.modelcontextprotocol/ui':{mimeTypes:['text/html;profile=mcp-app']}}},
    clientInfo:{name:'uml-mcp-browser',version:'1'}});
  version=hello.protocolVersion;
  await rpc('notifications/initialized',{},true);
}
let connection;
async function call(name,args) {
  if(!['generate_uml_image','validate_uml','rerender_diagram','download_diagram'].includes(name))
    throw Error('Unsupported viewer tool');
  await (connection ||= connect().catch(e=>{connection=null;throw e}));
  return rpc('tools/call',{name,arguments:args});
}
async function show({diagram_type,code,editable=false}) {
  if(!types.includes(diagram_type))throw Error('Unknown diagram type');
  const request=++generation;
  type.value=diagram_type;
  const args={diagram_type,output_format:type.selectedOptions[0].dataset.format,editable};
  if(typeof code==='string')args.code=code;
  notice.textContent='Rendering…';
  try{
    const result=await call('generate_uml_image',args);
    if(request!==generation)return {cancelled:true};
    if(result.isError)throw Error(result.content?.[0]?.text||'Rendering failed');
    send({method:'ui/notifications/tool-input',params:{arguments:args}});
    send({method:'ui/notifications/tool-result',params:result});
    notice.textContent='';
    return {diagram_type,editable,success:result.structuredContent?.success===true};
  }catch(error){
    if(request===generation)notice.textContent=error.message;
    throw error;
  }
}
function download(resource){
  if(!resource?.blob || resource.blob.length>11000000)throw Error('Invalid file');
  const bytes=Uint8Array.from(atob(resource.blob),c=>c.charCodeAt(0));
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([bytes],{type:resource.mimeType}));
  a.download=resource.uri.split('/').pop()||'diagram';
  document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),60000);
}
function start(){
  const shared=document.querySelector('#shared');
  const load=code=>{
    shared.hidden=true;
    show({diagram_type:type.value,code,editable:true}).catch(()=>{shared.hidden=!code});
  };
  const choose=()=>load();
  type.onchange=choose;
  registerDiagramTools([{
    name:'generate_uml_image',
    description:'Preview a diagram. Set editable only when the user asks to edit. Rendering may send source to an external renderer.',
    inputSchema:{type:'object',required:['diagram_type'],properties:{
      diagram_type:{type:'string',enum:types},code:{type:'string'},editable:{type:'boolean',default:false}}},
    execute:show
  }]);
  const draft=new URLSearchParams(location.hash.slice(1)).get('source');
  if(draft && draft.length<=12000){
    const input=shared.querySelector('textarea');
    input.value=draft;
    shared.hidden=false;
    shared.querySelector('button').onclick=()=>load(input.value);
    history.replaceState(null,'',location.pathname+location.search);
  }else choose();
}
window.addEventListener('message',async event=>{
  const m=event.data;
  if(event.source!==frame.contentWindow || m?.jsonrpc!=='2.0')return;
  const reply=result=>{if(m.id!=null)send({id:m.id,result})};
  try{
    if(m.method==='ui/initialize')reply({protocolVersion:'2026-01-26',
      hostInfo:{name:'uml-mcp-browser',version:'1'},
      hostCapabilities:{serverTools:{},downloadFile:{},openLinks:{}},
      hostContext:{theme:matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light',displayMode:'inline'}});
    else if(m.method==='ui/notifications/initialized')start();
    else if(m.method==='tools/call')reply(await call(m.params.name,m.params.arguments));
    else if(m.method==='ui/download-file'){for(const item of m.params.contents)download(item.resource);reply({})}
    else if(m.method==='ui/open-link'){
      const url=new URL(m.params.url);
      if(url.protocol!=='https:')throw Error('Only HTTPS links can be opened');
      window.open(url.href,'_blank','noopener,noreferrer');reply({});
    } else if(m.id!=null)throw Error('Unsupported request');
  }catch(error){if(m.id!=null)send({id:m.id,error:{code:-32000,message:error.message}})}
});
</script>
<template id="content"><!--viewer--></template>
<script>frame.srcdoc=document.querySelector('#content').content.textContent;</script>
</html>"""
