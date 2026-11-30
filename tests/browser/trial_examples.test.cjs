// Optional DOM integration tests. See tests/browser/README.md for dependencies.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {resolve} = require('node:path');
const {JSDOM} = require('jsdom');
const docs = resolve(__dirname, '../../togo_mcp/data/docs');
const bundle = readFileSync(resolve(docs, 'assets/llm-meta-widget.js'), 'utf8').replace(/export \{[^}]+\};\s*$/, '');
const integration = readFileSync(resolve(docs, 'assets/trial-examples.js'), 'utf8').replace('export function', 'function');
const tick = () => new Promise(r => setTimeout(r, 10));
async function until(check) {
  for (let n=0; n<200; n++) { if (check()) return; await tick(); }
  throw new Error('Timed out waiting for widget');
}
async function fixture(language='en', noTools=false) {
  const html=readFileSync(resolve(docs,language==='ja'?'togomcp-intro-ja.html':'togomcp-intro.html'),'utf8');
  const dom=new JSDOM(html,{url:'https://togomcp.example/',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window;
  const sent=[];
  let release;
  const held=new Promise(r=>{release=r;});
  const expected=[...w.document.querySelectorAll('.example-prompt')].map(p=>{const c=p.cloneNode(true);c.querySelector('strong').remove();return c.textContent.trim();});
  for (const key of ['Response','Headers','TextDecoder','TextEncoder','ReadableStream','AbortController']) w[key]=globalThis[key];
  w.ResizeObserver=class {observe(){} disconnect(){}};
  w.fetch=async (url,init={})=>{
    const u=String(url);
    if (u.includes('/single_llm_calls')) {
      sent.push(JSON.parse(init.body));
      await held;
      return new Response('event: done\ndata: {"content":"Mock answer","finish_reason":"stop"}\n\n',{headers:{'Content-Type':'text/event-stream'}});
    }
    if (u.includes('/api/llms')) return Response.json({llms:[{family:'ollama',available_models:[{value:'gpt-oss-120b',max_input_tokens:131072}]}]});
    if (u.includes('/api/mcp_servers')) {
      // Exercise clicking before lazy discovery has completed.
      await new Promise(r=>setTimeout(r,30));
      return Response.json({mcp_servers:noTools?[]:[{uuid:'togo',name:'TogoMCP',tools:[{id:1,name:'TogoMCP_Usage_Guide',description:'Guide'}]}]});
    }
    throw new Error('Unexpected fetch: '+u);
  };
  w.eval(bundle);
  w.eval(integration);
  w.eval("installTrialExamples(document.querySelector('llm-meta-widget'))");
  const widget=w.document.querySelector('llm-meta-widget');
  return {dom,w,sent,expected,release,widget,buttons:[...w.document.querySelectorAll('.trial-example-button')],input:widget.querySelector('.lmw-input')};
}
for(const lang of ['en','ja']) {
  test(`${lang}: all three examples submit their exact prompt, once, after tools load`,async()=>{
    for(let i=0;i<3;i++) {
      const f=await fixture(lang);
      try {
        assert.equal(f.buttons.length,3);
        assert.match(f.buttons[i].textContent,lang==='ja'?/この質問を試す/:/Try this prompt/);
        f.buttons[i].click();
        f.buttons[i].click();
        assert.equal(f.sent.length,0);
        await until(()=>f.sent.length===1);
        assert.equal(f.sent[0].messages.at(-1).content,f.expected[i]);
        assert.deepEqual(f.sent[0].tool_ids,[1]);
        assert.equal(f.w.getComputedStyle(f.widget.querySelector('#llm-meta-widget-chat')).display==='none',false);
        assert.ok(f.buttons.every(b=>b.disabled));
        f.release();
        await until(()=>!f.input.disabled);
        assert.equal(f.sent.length,1);
        assert.ok(f.buttons.every(b=>!b.disabled));
      } finally {f.release();await new Promise(r=>setTimeout(r,30));f.dom.window.close();}
    }
  });
}
test('cancel preserves a draft; accepting replaces and submits it',async()=>{
 const f=await fixture();
 try {
  f.input.value='Unsent draft';f.w.confirm=()=>false;f.buttons[0].click();await tick();
  assert.equal(f.input.value,'Unsent draft');assert.equal(f.sent.length,0);
  f.w.confirm=()=>true;f.buttons[0].click();await until(()=>f.sent.length===1);
  assert.equal(f.sent[0].messages.at(-1).content,f.expected[0]);
 } finally {f.release();await new Promise(r=>setTimeout(r,30));f.dom.window.close();}
});
test('editing while discovery loads prevents an unintended overwrite',async()=>{
 const f=await fixture();
 try {f.buttons[0].click();f.input.value='New draft';await new Promise(r=>setTimeout(r,100));assert.equal(f.sent.length,0);assert.equal(f.input.value,'New draft');}
 finally {f.release();await new Promise(r=>setTimeout(r,30));f.dom.window.close();}
});
test('unavailable tools do not trigger inference',async()=>{
 const f=await fixture('ja',true);
 try {f.buttons[0].click();await until(()=>f.w.document.querySelector('.trial-example-status').textContent.includes('ツールを利用できません'));assert.equal(f.sent.length,0);}
 finally {f.release();await new Promise(r=>setTimeout(r,30));f.dom.window.close();}
});
test('exchange cap opens the chat and explains Clear without sending again',async()=>{
 const f=await fixture();
 try {
  f.release();
  for(let n=0;n<4;n++) {f.buttons[0].click();await until(()=>f.sent.length===n+1);await until(()=>!f.input.disabled || n===3);await tick();}
  f.buttons[1].click();await tick();assert.equal(f.sent.length,4);
  assert.match(f.w.document.querySelectorAll('.trial-example-status')[1].textContent,/Clear/);
  f.widget.querySelector('.lmw-clear').click();f.buttons[1].click();await until(()=>f.sent.length===5);
  assert.equal(f.sent[4].messages.at(-1).content,f.expected[1]);
 } finally {f.dom.window.close();}
});

test('manual submissions also disable the example buttons while running',async()=>{
 const f=await fixture();
 try {
  f.input.value='Manual question';f.widget.querySelector('.lmw-form').requestSubmit();
  await until(()=>f.sent.length===1);await tick();assert.ok(f.buttons.every(b=>b.disabled));
  f.buttons[0].click();assert.equal(f.sent.length,1);
 } finally {f.release();await new Promise(r=>setTimeout(r,30));f.dom.window.close();}
});
test('deselected tools are respected instead of silently re-enabled',async()=>{
 const f=await fixture();
 try {
  f.widget.querySelector('#llm-meta-widget-toggle').click();
  await until(()=>f.widget.querySelector('.lmw-tools-server-row input'));
  f.widget.querySelector('.lmw-tools-server-row input').click();
  f.buttons[0].click();await until(()=>f.w.document.querySelector('.trial-example-status').textContent.includes('Tools are unavailable'));
  assert.equal(f.sent.length,0);
 } finally {f.release();await new Promise(r=>setTimeout(r,30));f.dom.window.close();}
});
