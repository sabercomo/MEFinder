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