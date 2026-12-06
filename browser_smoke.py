"""Exercise the actual app and HTTP LLM adapter in Windows Chrome, using a local provider."""
import json
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
import llm
from app import Handler, ROOT

TEST = r'''
<script>
(async()=>{
 const assert=(ok,msg)=>{if(!ok)throw Error(msg)};
 const cell=i=>document.querySelector(`.cell[data-index="${i}"]`);
 const click=(i,ctrl=false)=>{cell(i).dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,ctrlKey:ctrl}));document.dispatchEvent(new PointerEvent('pointerup',{bubbles:true}))};
 const rightClick=i=>{const r=cell(i).getBoundingClientRect();cell(i).dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,clientX:r.left+10,clientY:r.top+10}))};
 const choose=kind=>document.querySelector(`#contextTypes [data-kind="${kind}"]`).click();
 try {
  await ready;
  const original=await(await fetch('/example')).json();
  setPuzzle(original);
  assert(!document.getElementById('one_per_row'),'no global rule switches');
  assert(document.querySelectorAll('.cell').length===16,'16 cells');
  await $('solve').onclick();assert(result.status==='unique','unique example');assert(document.querySelectorAll('.person').length===4,'four positions rendered');
  $('clues').value+='\nat(Alice,4,4)';await $('solve').onclick();assert(result.status==='unsatisfiable','contradiction');
  const empty=structuredClone(original);empty.objects=[];empty.clues='';setPuzzle(empty);$('tool').value='select';
  cell(0).scrollIntoView({block:'center'});click(0);click(5,true);assert(selected.size===2&&selected.has(0)&&selected.has(5),'ctrl multi-selection');
  rightClick(0);assert(!$('contextMenu').classList.contains('hidden'),'right-click opens menu');choose('bed');
  assert(puzzle.objects.length===1&&puzzle.objects[0].cells.length===2,'one shared ID for disconnected selection');assert(puzzle.objects[0].occupiable,'bed default access');
  const bedId=puzzle.objects[0].id;click(0);rightClick(0);choose('empty');assert(puzzle.objects.length===1&&puzzle.objects[0].id===bedId&&puzzle.objects[0].cells[0]===5,'empty removes subset and retains remainder ID');
  click(0);click(5,true);click(5,true);assert(selected.size===1&&selected.has(0),'ctrl toggle deselect');
  cell(0).scrollIntoView({block:'center'});cell(0).dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0}));const r=cell(5).getBoundingClientRect();document.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:r.left+32,clientY:r.top+32}));document.dispatchEvent(new PointerEvent('pointerup',{bubbles:true}));assert(selected.size===4&&[0,1,4,5].every(i=>selected.has(i)),'rectangle drag');
  rightClick(0);choose('table');assert(puzzle.objects.length===1&&puzzle.objects[0].kind==='table'&&puzzle.objects[0].cells.length===4&&!puzzle.objects[0].occupiable,'replace footprints with one table');
  click(10);rightClick(10);$('defaultAccess').checked=false;$('defaultAccess').onchange();$('accessOverride').checked=true;choose('plant');assert(puzzle.objects.find(o=>o.kind==='plant').occupiable,'access override');
  $('tool').value='room';$('room').value='new_room';click(2);assert(puzzle.cells[2].room==='new_room','paint room');
  setPuzzle(original);$('clues').value='on(Alice,missing_object)';await $('validate').onclick();assert($('status').classList.contains('error'),'syntax validation');
  setPuzzle(original);$('clues').value='';await $('solve').onclick();assert(result===null&&$('status').textContent.includes('No formal clues'),'empty editor blocks solving');$('clues').value='in_row(Alice,1)';await $('solve').onclick();assert(result.status==='multiple','multiple solutions');$('next').click();assert(solutionIndex===1,'solution navigation');
  setPuzzle(original);$('natural').value='Alice was in row 1.';$('natural').dispatchEvent(new Event('input'));const before=$('clues').value;await $('translate').onclick();assert(translation.all_supported&&!$('applyTranslation').disabled,'validated LLM preview');assert($('clues').value===before,'preview does not overwrite clues');await $('solve').onclick();assert(result===null&&$('status').textContent.includes('not been applied'),'unapplied preview blocks solving');
  $('clues').value='';$('applyTranslation').click();assert($('clues').value.includes('in_row(Alice,1)'),'reviewed translation applies');
  $('natural').value='Alice was in row 1.';$('natural').dispatchEvent(new Event('input'));await $('translate').onclick();$('natural').value+=' Changed';$('natural').dispatchEvent(new Event('input'));assert($('applyTranslation').disabled,'changed inputs invalidate preview');
  $('natural').value='Need visibility.';$('natural').dispatchEvent(new Event('input'));await $('translate').onclick();assert(!translation.all_supported&&$('applyTranslation').disabled,'unsupported blocks apply');assert($('translationItems').textContent.includes('visible('),'function design proposal shown');
  $('natural').value='Invent a function.';$('natural').dispatchEvent(new Event('input'));await $('translate').onclick();assert(translation.items[0].status==='invalid'&&$('applyTranslation').disabled,'invented function is rejected');
  const restored=JSON.parse(JSON.stringify(collect()));await api('/validate-map',restored);setPuzzle(restored);assert(puzzle.objects.length===4&&puzzle.natural_clues==='Invent a function.','JSON round trip');
  const c=await(await fetch('/config')).json();assert(c.configured&&!JSON.stringify(c).includes('test-secret'),'public config excludes key');
  document.body.dataset.testResult='PASS';const report=document.createElement('pre');report.id='test-report';report.textContent='BROWSER_SMOKE_PASS';document.body.append(report);
 } catch(e) {document.body.dataset.testResult='FAIL';const report=document.createElement('pre');report.id='test-report';report.textContent='BROWSER_SMOKE_FAIL: '+e.stack;document.body.append(report)}
})();
</script>
'''


class SmokeHandler(Handler):
    def log_message(self, *args): pass
    def do_GET(self):
        if self.path == '/':
            self.respond(200, (ROOT/'index.html').read_text(encoding='utf-8').replace('</body>',TEST+'</body>'),'text/html; charset=utf-8')
        else: super().do_GET()


class Provider(BaseHTTPRequestHandler):
    calls = 0
    def log_message(self,*args): pass
    def do_POST(self):
        Provider.calls += 1
        request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        context=json.loads(request['messages'][1]['content'])
        text=context['sources'][0]['text']
        item=dict(source_id=1,status='supported',formal=['in_row(Alice,1)'],explanation='Alice explicitly occupies row one.',questions=[],proposals=[])
        if text=='Need visibility.':
            item.update(status='unsupported',formal=[],explanation='The language has no sight-line predicate.',proposals=[dict(signature='visible(a:person,b:person)->bool',semantics='There is an unobstructed sight line between two people.',map_data='Opaque edges and sight-line rules.',example='visible(Alice,Bob)')])
        elif text=='Invent a function.':item.update(formal=['invented(Alice)'])
        body=json.dumps({'choices':[{'message':{'content':json.dumps({'items':[item]})}}]}).encode()
        self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)


if __name__=='__main__':
    provider=ThreadingHTTPServer(('127.0.0.1',0),Provider)
    server=ThreadingHTTPServer(('127.0.0.1',0),SmokeHandler)
    for s in (provider,server):threading.Thread(target=s.serve_forever,daemon=True).start()
    browser=Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
    cfg=dict(LLM_API_KEY='test-secret',LLM_BASE_URL=f'http://127.0.0.1:{provider.server_port}/v1',LLM_MODEL='local-test-model')
    profile=tempfile.mkdtemp(prefix='murdoku-browser-v2-')
    try:
        with patch('llm.config',return_value=cfg):
            proc=subprocess.run([str(browser),'--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check','--window-size=1600,1200','--user-data-dir='+profile,'--dump-dom','--virtual-time-budget=20000',f'http://127.0.0.1:{server.server_port}/'],capture_output=True,text=True,encoding='utf-8',timeout=50)
        passed='data-test-result="PASS"' in proc.stdout
        if not passed:
            Path('browser-smoke-failure.html').write_text(proc.stdout,encoding='utf-8')
            import re
            report=re.search(r'<pre id="test-report">(.*?)</pre>',proc.stdout,re.S)
            print(report.group(1) if report else proc.stderr[-2000:])
        print('Browser smoke test:', 'PASS' if passed else 'FAIL',f'({Provider.calls} local mock LLM calls, no real API calls)')
        raise SystemExit(0 if passed else 1)
    finally:
        for s in (server,provider):s.shutdown();s.server_close()
