"""Bounded transport retry for idempotent requests at the unified API exit.

WKWebView rejects local fetches with ``TypeError: Load failed`` when a
request dies at the transport layer (≈61 s timeout, connection reset while a
rollback-journal writer convoy drains).  Idempotent GET/HEAD reads must retry
a bounded number of times; POST writes, aborts and HTTP error responses must
not.  See docs/issues/wkwebview-load-failed-lock-convoy.md.
"""

import shutil
import subprocess
import unittest
from pathlib import Path


JS = Path(__file__).resolve().parents[1] / "src/me_finder/static/js"
NODE = shutil.which("node")

PRELUDE = r"""
const fs=require('fs'),assert=require('assert/strict');
global.window=global;
eval.call(global,fs.readFileSync(process.argv[1]+'/07-api.js','utf8'));
"""

EPILOGUE = r"""
console.log('ok');
})().catch(e=>{console.error(e);process.exit(1);});
"""


@unittest.skipUnless(NODE, "node is required for frontend behavior tests")
class ApiRetryFrontendTests(unittest.TestCase):
    def run_script(self, body: str) -> None:
        script = PRELUDE + "(async()=>{\n" + body + EPILOGUE
        result = subprocess.run(
            [NODE, "-e", script, str(JS)],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_get_transport_failure_retries_until_success(self):
        self.run_script(r"""
let calls=0;
const client=MEFinderApi.withFetch(()=>(url,options)=>{
  calls++;
  if(calls===1) return Promise.reject(new TypeError('Load failed'));
  return Promise.resolve({ok:true,json:async()=>({value:42})});
});
const data=await client.getJSON('/api/search?q=x');
assert.equal(data.value,42);
assert.equal(calls,2,'GET must retry after a transport failure');
""")

    def test_post_transport_failure_is_not_retried(self):
        self.run_script(r"""
let calls=0;
const client=MEFinderApi.withFetch(()=>(url,options)=>{
  calls++;
  return Promise.reject(new TypeError('Load failed'));
});
await assert.rejects(client.postJSON('/api/import',{}),TypeError);
assert.equal(calls,1,'POST must not be retried');
""")

    def test_abort_is_not_retried(self):
        self.run_script(r"""
let calls=0;
const client=MEFinderApi.withFetch(()=>()=>{
  calls++;
  const err=new Error('The operation was aborted.');err.name='AbortError';
  return Promise.reject(err);
});
await assert.rejects(client.getJSON('/api/x'),/aborted/);
assert.equal(calls,1,'abort must not be retried');
""")

    def test_persistent_transport_failure_retries_are_bounded(self):
        self.run_script(r"""
let calls=0;
const client=MEFinderApi.withFetch(()=>()=>{
  calls++;
  return Promise.reject(new TypeError('Load failed'));
});
await assert.rejects(client.getJSON('/api/x'),TypeError);
assert.equal(calls,3,'GET retries are bounded to two extra attempts');
""")

    def test_http_error_response_surfaces_without_transport_retry(self):
        self.run_script(r"""
let calls=0;
const client=MEFinderApi.withFetch(()=>()=>{
  calls++;
  return Promise.resolve({ok:false,status:500,json:async()=>({error:'database is locked'})});
});
await assert.rejects(client.getJSON('/api/x'),e=>e.status===500);
assert.equal(calls,1,'HTTP errors must surface without transport retry');
""")

    def test_aborted_signal_stops_retries(self):
        self.run_script(r"""
let calls=0;
const client=MEFinderApi.withFetch(()=>(url,options)=>{
  calls++;
  return Promise.reject(new TypeError('Load failed'));
});
await assert.rejects(client.getJSON('/api/x',{signal:{aborted:true}}),TypeError);
assert.equal(calls,1,'an aborted signal must stop retries');
""")

    def test_raw_fetch_exit_retries_idempotent_reads(self):
        self.run_script(r"""
let calls=0;
const client=MEFinderApi.withFetch(()=>(url,options)=>{
  calls++;
  if(calls===1) return Promise.reject(new TypeError('Load failed'));
  return Promise.resolve({ok:true});
});
const resp=await client.fetch('/api/page.png');
assert.equal(resp.ok,true);
assert.equal(calls,2,'raw GET reads share the retry policy');
let posts=0;
const writer=MEFinderApi.withFetch(()=>(url,options)=>{
  posts++;
  return Promise.reject(new TypeError('Load failed'));
});
await assert.rejects(writer.fetch('/api/upload',{method:'POST'}),TypeError);
assert.equal(posts,1,'raw POST must not be retried');
""")

    def test_abort_during_first_and_second_backoff(self):
        self.run_script(r"""
for (const abortOn of [1,2]) {
  const ctrl=new AbortController(), reason=new Error('cancel during delay');
  let calls=0, timer;
  const client=MEFinderApi.withFetch(()=>()=>{
    calls++;
    if(calls===abortOn) timer=setTimeout(()=>ctrl.abort(reason),25);
    return Promise.reject(new TypeError('Load failed'));
  });
  try {
    await assert.rejects(client.fetch('/api/x',{signal:ctrl.signal}), e=>e===reason);
    assert.equal(calls,abortOn);
  } finally { clearTimeout(timer); }
}
""")

    def test_native_request_inherits_post_method(self):
        self.run_script(r"""
const req=new Request('http://127.0.0.1/api/import',{method:'POST'});
let calls=0;
const client=MEFinderApi.withFetch(()=> (input, init)=>{
  assert.equal(new Request(input,init).method,'POST');
  calls++;
  return Promise.reject(new TypeError('Load failed'));
});
await assert.rejects(client.fetch(req),TypeError);
assert.equal(calls,1);
""")

    def test_native_request_inherits_signal(self):
        self.run_script(r"""
const ctrl=new AbortController(), reason=new Error('inherited cancel');
const req=new Request('http://127.0.0.1/api/x',{signal:ctrl.signal});
let calls=0;
const client=MEFinderApi.withFetch(()=>()=>{
  calls++;
  if(calls===1) setTimeout(()=>ctrl.abort(reason),25);
  return Promise.reject(new TypeError('Load failed'));
});
await assert.rejects(client.getJSON(req), e=>e===reason);
assert.equal(calls,1);
""")

    def test_native_request_signal_and_method_overrides(self):
        self.run_script(r"""
const ctrl=new AbortController();ctrl.abort();
const req=new Request('http://127.0.0.1/api/x',{method:'POST',signal:ctrl.signal});
for (const signal of [null,new AbortController().signal]) {
  let calls=0;
  const client=MEFinderApi.withFetch(()=> (input,init)=>{
    const effective=new Request(input,init);
    assert.equal(effective.method,'HEAD');assert.equal(effective.signal.aborted,false);
    calls++;
    return calls===1?Promise.reject(new TypeError('Load failed')):Promise.resolve({ok:true});
  });
  await client.fetch(req,{method:'head',signal});
  assert.equal(calls,2);
}
for (const init of [{}, {signal:undefined}]) {
  let calls=0;
  const get=new Request('http://127.0.0.1/api/x',{signal:ctrl.signal});
  const client=MEFinderApi.withFetch(()=>()=>{calls++;return Promise.reject(new TypeError('Load failed'));});
  await assert.rejects(client.fetch(get,init),TypeError);
  assert.equal(calls,1);
}
""")

    def test_abort_error_named_type_error_is_not_retried(self):
        self.run_script(r"""
let calls=0;
const error=new TypeError('cancel');error.name='AbortError';
const client=MEFinderApi.withFetch(()=>()=>{calls++;return Promise.reject(error);});
await assert.rejects(client.fetch('/api/x'), e=>e===error);
assert.equal(calls,1);
""")

    def test_json_body_stream_failure_is_not_success_or_replayed(self):
        self.run_script(r"""
for (const method of ['GET','POST']) {
  for (const error of [new TypeError('terminated'),new Error('stream failed'),new DOMException('cancel','AbortError')]) {
    let calls=0;
    const client=MEFinderApi.withFetch(()=>()=>{
      calls++;
      return Promise.resolve(new Response(new ReadableStream({start(c){c.error(error);}})));
    });
    await assert.rejects(client.requestJSON('/api/x',{method}), e=>e===error);
    assert.equal(calls,1);
  }
}
""")

    def test_json_parse_fallback_and_http_status_compatibility(self):
        self.run_script(r"""
for (const response of [new Response(null,{status:204}),new Response('not json')]) {
  const client=MEFinderApi.withFetch(()=>()=>Promise.resolve(response));
  assert.deepEqual(await client.getJSON('/api/x'),{});
}
let calls=0;
const client=MEFinderApi.withFetch(()=>()=>{
  calls++;
  return Promise.resolve(new Response(new ReadableStream({start(c){c.error(new TypeError('terminated'));}}),{status:500}));
});
await assert.rejects(client.getJSON('/api/x'), e=>e.status===500);
assert.equal(calls,1);
""")

    def test_native_loopback_replay_and_truncated_body(self):
        self.run_script(r"""
const http=require('node:http');
let accepted=0, bodies=0, writes=0;
const server=http.createServer((req,res)=>{
  if(req.url==='/retry') {
    if(++accepted===1){req.socket.destroy();return;}
    res.end('{"ok":true}');return;
  }
  if(req.url==='/write') {
    writes++; req.socket.destroy(); return;
  }
  bodies++;
  res.writeHead(200,{'Content-Type':'application/json','Content-Length':40});
  res.write('{"partial":');
  setTimeout(()=>res.destroy(),30);
});
await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
const url='http://127.0.0.1:'+server.address().port;
try {
  let attempts=0;
  const client=MEFinderApi.withFetch(()=> (input,init)=>{attempts++;return fetch(input,init);});
  assert.deepEqual(await client.getJSON(url+'/retry'),{ok:true});
  assert.equal(accepted,2);assert.equal(attempts,2);
  await assert.rejects(client.requestJSON(url+'/body'),TypeError);
  assert.equal(bodies,1);assert.equal(attempts,3);
  await assert.rejects(client.fetch(new Request(url+'/write',{method:'POST'})),TypeError);
  assert.equal(writes,1);assert.equal(attempts,4);
} finally { server.closeAllConnections();await new Promise(resolve=>server.close(resolve)); }
""")

    def test_reader_json_uses_one_retry_budget(self):
        self.run_script(r"""
// Execute the real reader resolver and JSON facade in isolation; no DOM or database.
const path=require('node:path');
const dir=path.resolve(process.argv[1],'../reader');
const core=fs.readFileSync(path.join(dir,'00-core.js'),'utf8');
const context=fs.readFileSync(path.join(dir,'20-work-context.js'),'utf8');
const from=core.indexOf('  function fetchFunction(');
const to=core.indexOf('\n  }',from)+4;
const start=context.indexOf('  var api = global.MEFinderApi.withFetch(');
const end=context.indexOf('\n  /*',start);
assert(from>=0&&to>from&&start>=0&&end>start);
const makeReader=new Function('global','config',core.slice(from,to)
  +'\nvar r={fetchFunction:fetchFunction};\n'+context.slice(start,end)
  +'\nreturn {readJSON:readJSON,postJSON:postJSON};');
const realTimer=setTimeout, realFetch=global.fetch;
let calls=0, delays=[];
const failing=function(){assert.equal(this,global);calls++;return Promise.reject(new TypeError('Load failed'));};
try {
  global.setTimeout=(fn,ms)=>{delays.push(ms);return realTimer(fn,0);};
  global.fetch=failing;
  for (const injected of [null,failing,MEFinderApi.fetch,MEFinderApi.withFetch(()=>failing).fetch]) {
    calls=0;delays=[];
    const reader=makeReader(global,{fetch:injected});
    await assert.rejects(reader.readJSON('/api/x'),TypeError);
    assert.equal(calls,3,'reader must not multiply the transport retry budget');
    assert.deepEqual(delays,[500,2000]);
    calls=0;delays=[];
    await assert.rejects(reader.postJSON('/api/x',{}),TypeError);
    assert.equal(calls,1);assert.deepEqual(delays,[]);
  }
} finally { global.setTimeout=realTimer;global.fetch=realFetch; }
""")

    def test_mutating_init_does_not_turn_retry_into_write(self):
        self.run_script(r"""
const init={method:'GET'};let calls=0;
const client=MEFinderApi.withFetch(()=>()=>{
  calls++;
  if(calls===1)setTimeout(()=>{init.method='POST';},25);
  return Promise.reject(new TypeError('Load failed'));
});
await assert.rejects(client.fetch('/api/x',init),TypeError);
assert.equal(calls,1);
""")

    def test_head_and_raw_response_semantics(self):
        self.run_script(r"""
let calls=0;
const response=new Response(null,{status:200});
const client=MEFinderApi.withFetch(()=> (input,init)=>{
  assert.equal(new Request(input,init).method,'HEAD');
  calls++;
  return calls===1?Promise.reject(new TypeError('Load failed')):Promise.resolve(response);
});
assert.equal(await client.fetch(new Request('http://127.0.0.1/api/x',{method:'HEAD'})),response);
assert.equal(calls,2);
""")
