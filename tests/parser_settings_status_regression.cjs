// Isolated execution of the repository's actual named functions, with a minimal
// DOM and a fake local settings API. No real network or credentials.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {test} = require('node:test');
const root = process.env.MEFINDER_ROOT || path.resolve(__dirname, '..');
const dir = path.join(root, 'src', 'me_finder', 'static', 'js');
const read = file => fs.readFileSync(path.join(dir, file), 'utf8');
function fn(file, name) {
  const src = read(file);
  const start = src.search(new RegExp('^  (?:async )?function ' + name + '\\(', 'm'));
  assert.notEqual(start, -1, name);
  const body = src.slice(start);
  const end = body.search(/^  }$/m);
  assert.notEqual(end, -1, name);
  return body.slice(0, end + 3);
}
const declarations = [
  ['60-settings.js', 'updateApiSettingsStatus markSettingsSectionDirty'],
  ['70-vision.js', 'loadMineruConfig cancelEditMineruService saveMineruConfig toggleMineruAccountEnabled'],
  ['71-vision-providers.js', 'populateProviderForm closeVisionProviderEditor saveVisionConfiguration loadVisionProviders saveVisionProvider visionDraftHasUsableKey'],
].flatMap(([file, names]) => names.split(' ').map(name => fn(file, name))).join('\n');
const init = read('90-init.js');
const listenerStart = init.indexOf('// 需要显式保存的设置区块');
const listenerEnd = init.indexOf('(function initVisionEditor()', listenerStart);
assert.ok(listenerStart >= 0 && listenerEnd > listenerStart);
const listener = init.slice(listenerStart, listenerEnd);
const original = 'https://mineru.net';
const draft = 'https://draft.invalid';
const savedProvider = {id:'p', name:'old', api_base:'https://provider.invalid/v1', model:'v', text_model:'t', enabled:false, has_api_key:true};
const account = {account_id:'a', display_name:'old account', enabled:false, configured:true};
const clone = x => JSON.parse(JSON.stringify(x));
function deferred() { let resolve, reject; const promise = new Promise((a,b) => {resolve=a;reject=b;}); return {promise,resolve,reject}; }
function setup() {
  const fields = new Map(), listeners = [], posts = [];
  const node = id => {
    if (!fields.has(id)) fields.set(id, {id, value:'', textContent:'', className:'', hidden:false, dataset:{},
      classList:{remove(){}}, setAttribute(){}, focus(){}, contains(){return false;}, closest(){return {};}});
    return fields.get(id);
  };
  const store = {mineruConfigLoaded:true, visionConfigLoaded:true, mineruConfigError:false, visionConfigError:false,
    mineruAccounts:[clone(account)], mineruProbeResults:{}, visionTestResults:{}, visionConfig:{providers:[clone(savedProvider)]}};
  const backend = {api_base:original, account:clone(account), provider:clone(savedProvider)};
  const document = {getElementById:node, addEventListener:(type, f) => {if(type==='input') listeners.push(f);}, activeElement:{}, body:{}};
  node('mineru-api-base').value = original;
  node('mineru-service-address').textContent = original;
  node('mineru-service-control').hidden = true;
  node('mineru-account-id').value = 'a';
  node('mineru-account-name').value = 'new account name';
  node('vision-editor-card').hidden = false;
  const api = {
    fail:false, pending:[],
    async fetch(url, opts) {
      if (opts?.method === 'POST') {
        assert.equal(url, '/api/mineru-accounts');
        const p = JSON.parse(opts.body); posts.push(p);
        if (api.fail) return {ok:false,json:async()=>({error:'fixture refusal'})};
        if (p.api_base) backend.api_base = p.api_base; // mirrors controller lines 397-401
        backend.account = {...backend.account, ...p};
        return {ok:true,json:async()=>({accounts:[clone(backend.account)],saved_account_id:'a'})};
      }
      assert.equal(url, '/api/mineru-accounts');
      const data = api.mineruGet ? await api.mineruGet.promise : {api_base:backend.api_base, accounts:[clone(backend.account)]};
      return {ok:true,json:async()=>data};
    },
    async postJSON(url,p) {
      assert.equal(url, '/api/vision-providers'); posts.push(clone(p));
      if(api.fail) throw Error('fixture refusal');
      backend.provider = {...backend.provider,...p.provider};
      return {providers:[clone(backend.provider)]};
    },
    async getJSON(url) {assert.equal(url, '/api/vision-providers'); const d=api.pending.shift(); return d ? d.promise : {providers:[clone(backend.provider)]};}
  };
  const c = vm.createContext({document, parserStore:store, MEFinderApi:api, URL,
    rolePickers:[], writePending:false, writeRevision:0, readRevision:0, visionNameAutoValue:'',
    byId:node, valOf:id=>node(id).value.trim(), findProvider:id=>store.visionConfig.providers.find(p=>p.id===id),
    trimSlash:s=>s.replace(/\/$/,''), closeVisionBasePop(){}, updateVisionEditorHead(){},
    findProviderBtn(){return null;}, placeVisionEditor(trigger){node('vision-editor-card').hidden=!trigger;}, focusQuiet(){},
    visionBrandFromBase(){return null;}, visionHostLabel(){return 'fixture';}, providerSig(){return '';},
    showToast(){}, renderMineruLocalSettings(){}, renderMineruAccountList(){},
    renderMineruAccounts(data,status){store.mineruAccounts=clone(data.accounts);status.textContent='account summary';},
    managedMineruRequests:{begin(){return 1;},isCurrent(){return true;}}, loadManagedMineruStatus(){},
    hideMineruEditor(){node('mineru-editor-card').hidden=true;}, mineruDialogError(s){node('mineru-dialog-error').textContent=s;},
    syncImportVisionProviders(){}, renderVisionProviders(){node('vision-config-status').textContent='';c.updateApiSettingsStatus();},
    global:{MEFinder:{updateApiSettingsStatus:()=>c.updateApiSettingsStatus(),textTranslation:{load:async()=>{}},parserRuntime:{loadGeneralModelConfig:async()=>{}}}},
  });
  vm.runInContext(declarations+'\n'+listener,c);
  c.populateProviderForm(savedProvider); c.updateApiSettingsStatus();
  function input(section,id,value){node(id).value=value;listeners.forEach(f=>f({target:{closest:selector=>selector===section?{}:null}}));}
  return {c,node,store,backend,api,posts,input,top:()=>node('api-settings-status').textContent};
}
test('draft edit: top reports read completion, not save; editor shows dirty',()=>{
  const f=setup(); f.input('#vision-editor-card','vision-provider-name','draft name');
  assert.match(f.node('vision-save-hint').textContent,/未保存/);
  assert.equal(f.top(),'配置已读取'); assert.equal(f.posts.length,0);
});
test('cancel: actual vision editor reset clears draft and sends no write',()=>{
  const f=setup(); f.input('#vision-editor-card','vision-provider-name','draft name');
  f.c.closeVisionProviderEditor(true);
  assert.equal(f.node('vision-provider-name').value,''); assert.equal(f.node('vision-save-hint').textContent,'');
  assert.equal(f.node('vision-editor-card').hidden,true); assert.equal(f.posts.length,0); assert.equal(f.backend.provider.name,'old');
});
test('save rejected: draft stays, failure hint, no false success',async()=>{
  const f=setup(); f.input('#vision-editor-card','vision-provider-name','draft name'); f.api.fail=true;
  await f.c.saveVisionProvider();
  assert.match(f.node('vision-save-hint').textContent,/保存失败/); assert.equal(f.node('vision-provider-name').value,'draft name');
  assert.equal(f.node('vision-editor-card').hidden,false); assert.equal(f.backend.provider.name,'old');
  assert.equal(f.top(),'配置已读取');
});
test('edit disabled vision provider: both models and disabled state survive',async()=>{
  const f=setup(); f.input('#vision-editor-card','vision-provider-name','renamed'); await f.c.saveVisionProvider();
  assert.equal(f.posts[0].provider.enabled,false); assert.equal(f.backend.provider.enabled,false);
  assert.equal(f.backend.provider.model,'v'); assert.equal(f.backend.provider.text_model,'t'); assert.equal(f.backend.provider.name,'renamed');
});
test('cancel MinerU address: hidden field resets to saved address',()=>{
  const f=setup(); f.node('mineru-service-control').hidden=false; f.node('mineru-api-base').value=draft; f.c.cancelEditMineruService();
  assert.equal(f.node('mineru-api-base').value,original); assert.equal(f.node('mineru-service-control').hidden,true);
});
test('MinerU toggle after cancel cannot persist unrelated address',async()=>{
  const f=setup(); f.node('mineru-service-control').hidden=false; f.node('mineru-api-base').value=draft; f.c.cancelEditMineruService();
  await f.c.toggleMineruAccountEnabled({dataset:{accountId:'a'},checked:true});
  assert.equal(f.backend.api_base,original); assert.equal(f.backend.account.enabled,true); assert.equal('api_base' in f.posts[0],false);
});
test('MinerU account save during address draft: no cross-save, disabled stays disabled',async()=>{
  const f=setup(); f.node('mineru-service-control').hidden=false; f.node('mineru-api-base').value=draft;
  await f.c.saveMineruConfig();
  assert.equal(f.backend.api_base,original); assert.equal(f.backend.account.enabled,false); assert.equal('api_base' in f.posts[0],false);
});
test('delayed MinerU read preserves open service draft, status describes read only',async()=>{
  const f=setup(); const d=deferred();f.api.mineruGet=d;
  const p=f.c.loadMineruConfig();assert.equal(f.top(),'读取中…');
  f.node('mineru-service-control').hidden=false;f.node('mineru-api-base').value=draft;
  d.resolve({api_base:original,accounts:[clone(account)]});await p;
  assert.equal(f.node('mineru-api-base').value,draft);assert.equal(f.top(),'配置已读取');
});
test('late vision read after successful write does not undo new config',async()=>{
  const f=setup();const d=deferred();f.api.pending.push(d);const p=f.c.loadVisionProviders();
  f.input('#vision-editor-card','vision-provider-name','renamed');await f.c.saveVisionProvider();
  d.resolve({providers:[clone(savedProvider)]});await p;
  assert.equal(f.store.visionConfig.providers[0].name,'renamed'); assert.equal(f.backend.provider.enabled,false);
});
test('overlapping vision reads: latest read wins, even if old one returns last',async()=>{
  const f=setup();const a=deferred(),b=deferred();f.api.pending.push(a,b);
  const p=f.c.loadVisionProviders(),q=f.c.loadVisionProviders();
  b.resolve({providers:[{...savedProvider,name:'new snapshot'}]});await q;
  a.resolve({providers:[clone(savedProvider)]});await p;
  assert.equal(f.store.visionConfig.providers[0].name,'new snapshot');
});
test('failed write during pending read must not leave reading status forever',async()=>{
  const f=setup();const d=deferred();f.api.pending.push(d);const p=f.c.loadVisionProviders();
  f.input('#vision-editor-card','vision-provider-name','draft name');f.api.fail=true;
  await f.c.saveVisionProvider(); d.resolve({providers:[clone(savedProvider)]}); await p;
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(f.store.visionConfigLoaded,true);assert.match(f.node('vision-save-hint').textContent,/保存失败/);
  assert.equal(f.node('vision-provider-name').value,'draft name');assert.equal(f.top(),'配置已读取');
});
test('read failure is not converted into successful save',async()=>{
  const f=setup(); const d=deferred();f.api.pending.push(d);const p=f.c.loadVisionProviders();d.reject(Error('fixture read failure'));await p;
  assert.equal(f.top(),'读取失败');assert.equal(f.store.visionConfigError,true);
});
