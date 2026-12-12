// Isolated execution of actual functions, following parser_settings_status_regression.cjs.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {test} = require('node:test');
const root = process.env.MEFINDER_ROOT || path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'src/me_finder/static/js/66-text-translation.js'), 'utf8');
function fn(name) {
  const start = source.search(new RegExp('^  (?:async )?function ' + name + '\\(', 'm'));
  if (start < 0) return '';
  const body = source.slice(start), end = body.search(/^  }$/m);
  assert.notEqual(end, -1, name);
  return body.slice(0, end + 3);
}
const declarations = ('applyTranslationModel load perform saveDraft setDefaultProvider enqueueSave reportSaved '+
  'beginProviderSelection finishProviderSelection reportProviderFailure recoverProviderSelection').split(' ').map(fn).join('\n');
const clone = x => JSON.parse(JSON.stringify(x));
const tick = () => new Promise(resolve => setImmediate(resolve));
function deferred() { let resolve; const promise = new Promise(r => {resolve = r;}); return {promise, resolve}; }
function setup(initial='a', unconfigured=false) {
  const providers = ['a','b'].map(id => ({id, name:id, api_base:'http://127.0.0.1:1/v1', enabled:true,
    model:'vision', text_model:unconfigured && id === 'a' ? '' : id+'-old', text_configured:!(unconfigured && id==='a'), custom_models:[]}));
  const disk = {provider_id:initial, mode:'bound', enabled:true, target_lang:'zh-CN', prompt:'old',show_materials:true,show_search:true};
  const registry = () => ({providers:clone(providers)});
  const snapshot = () => ({...clone(disk), configured:!!providers.find(p=>p.id===disk.provider_id && p.enabled && p.text_configured)?.text_model,
    model:providers.find(p=>p.id===disk.provider_id && p.enabled && p.text_configured)?.text_model || '', providers:providers.filter(p=>p.text_configured).map(p=>({id:p.id,name:p.name,model:p.text_model})), cache_count:0});
  const posts=[], gets=[], fields=new Map();
  const field=id=>{if(!fields.has(id))fields.set(id,{textContent:'',checked:false,disabled:false});return fields.get(id);};
  const api={beforePost:async()=>{}, beforeGet:async()=>{}};
  const parserStore={visionConfig:registry()};
  const c=vm.createContext({parserStore, global:{MEFinder:{visionProviders:{render(){}}}}, endpoint:'/api/text-translation',
    byId:field, form:{setAttribute(){},removeAttribute(){}},
    async postJSON(url,p){p=clone(p);posts.push([url,p]);await api.beforePost(url,p);
      if(url==='/api/vision-providers'){const i=providers.findIndex(x=>x.id===p.provider.id);Object.assign(providers[i],p.provider,{text_configured:!api.unavailable});return registry();}
      assert.equal(url,'/api/text-translation');Object.assign(disk,p);return snapshot();},
    async getJSON(url){gets.push(url);const snap=url==='/api/vision-providers'?registry():snapshot();await api.beforeGet(url);return snap;},
    fullProviderOf(id){return parserStore.visionConfig.providers.find(p=>p.id===id);},
    renderCurrentProvider(){}, status(text='',failed=false,id='status'){field(id).textContent=text;field(id).failed=failed;},
    snapshot:snapshot(), values:{prompt:'edited',target_lang:'de',show_materials:false,show_search:true},
    data(){return clone(c.values);}
  });
  vm.runInContext(`let saved=snapshot, revision=0, busy=false, dirty=false, draftProviderId='';
    let saveChain=Promise.resolve(), writeRevision=0,draftRevision=0,providerRevision=0,providerFailure='';
    function accept(config,populate){saved=config;}
    ${declarations}
    globalThis.run={applyTranslationModel,setDefaultProvider,saveDraft,load,perform,
      state:()=>({saved,dirty,draftProviderId}),draft:id=>{draftProviderId=id;},settle:()=>saveChain};`,c);
  return {run:c.run,api,disk,providers,parserStore,posts,gets,field,provider:id=>clone(parserStore.visionConfig.providers.find(p=>p.id===id))};
}

test('delayed A model cannot overwrite later B binding',async()=>{
  const f=setup(), gate=deferred();f.api.beforePost=async(url)=>{if(url==='/api/vision-providers')await gate.promise;};
  const a=f.run.applyTranslationModel(f.provider('a'),'a-new');await tick();
  const b=f.run.setDefaultProvider('b');await tick();gate.resolve();await Promise.all([a,b]);
  assert.equal(f.disk.provider_id,'b');assert.equal(f.run.state().saved.provider_id,'b');assert.equal(f.providers[0].text_model,'a-new');
  await f.run.load();assert.equal(f.run.state().saved.provider_id,'b');
});
test('rapid model picks save both custom models and the last selection',async()=>{
  const f=setup(),gate=deferred();f.api.beforePost=async(url)=>{if(url==='/api/vision-providers')await gate.promise;};
  const a=f.run.applyTranslationModel(f.provider('a'),'one');await tick();const b=f.run.applyTranslationModel(f.provider('a'),'two');
  gate.resolve();await Promise.all([a,b]);assert.equal(f.providers[0].text_model,'two');assert.deepEqual(f.providers[0].custom_models,['one','two']);
});
test('draft save and provider change both commit, dirty is cleared',async()=>{
  const f=setup(),gate=deferred();f.api.beforePost=async(url,p)=>{if('prompt' in p)await gate.promise;};
  f.run.saveDraft();await tick();const b=f.run.setDefaultProvider('b');gate.resolve();await b;await f.run.settle();
  assert.equal(f.disk.prompt,'edited');assert.equal(f.disk.target_lang,'de');assert.equal(f.disk.provider_id,'b');assert.equal(f.run.state().dirty,false);
});
test('partial failure refreshes persisted state without rollback',async()=>{
  const f=setup('b',true);f.run.draft('a');f.api.beforePost=async(url,p)=>{if(url==='/api/text-translation' && p.provider_id==='a')throw Error('fixture binding failed');};
  await assert.rejects(f.run.applyTranslationModel(f.provider('a'),'a-new'),/默认接口切换失败/);assert.equal(f.providers[0].text_model,'a-new');assert.equal(f.disk.provider_id,'b');
  assert.equal(f.run.state().saved.provider_id,'b');assert.equal(f.run.state().draftProviderId,'');assert.equal(f.field('status').failed,true);
  assert.match(f.field('status').textContent,/翻译模型已保存，但默认接口切换失败/);assert.ok(f.gets.includes('/api/vision-providers'));assert.ok(f.gets.includes('/api/text-translation'));
  f.api.beforePost=async()=>{};await f.run.setDefaultProvider('a');assert.equal(f.disk.provider_id,'a');assert.equal(f.run.state().saved.model,'a-new');
});
test('late read cannot replace a completed model save',async()=>{
  const f=setup(),gate=deferred();f.api.beforeGet=async()=>gate.promise;
  const read=f.run.load();await tick();await f.run.applyTranslationModel(f.provider('a'),'a-new');gate.resolve();await read;
  assert.equal(f.run.state().saved.model,'a-new');assert.equal(f.providers[0].text_model,'a-new');
});
test('first write failure does not bind and subsequent saves still run',async()=>{
  const f=setup('b');f.api.beforePost=async(url)=>{if(url==='/api/vision-providers')throw Error('fixture registry failed');};
  await assert.rejects(f.run.applyTranslationModel(f.provider('a'),'a-new'),/保存翻译模型失败/);assert.equal(f.disk.provider_id,'b');assert.equal(f.providers[0].text_model,'a-old');assert.equal(f.posts.length,1);
  assert.equal(f.field('status').failed,true);f.api.beforePost=async()=>{};await f.run.setDefaultProvider('a');assert.equal(f.disk.provider_id,'a');
});
test('failed draft is not reported saved by a later provider selection',async()=>{
  const f=setup();f.api.beforePost=async(url,p)=>{if('prompt' in p)throw Error('fixture draft failed');};
  f.run.saveDraft();await f.run.setDefaultProvider('b');await f.run.settle();assert.equal(f.disk.prompt,'old');assert.equal(f.disk.provider_id,'b');
  assert.equal(f.run.state().dirty,true);assert.equal(f.field('status').failed,true);
});

test('unavailable saved model must not replace a usable binding',async()=>{
  const f=setup('b');f.api.unavailable=true;
  await assert.rejects(f.run.applyTranslationModel(f.provider('a'),'a-new'),/模型尚不可用/);assert.equal(f.disk.provider_id,'b');assert.equal(f.providers[0].text_model,'a-new');assert.equal(f.posts.length,1);assert.equal(f.field('status').failed,true);
});
test('later preference success cannot hide an unresolved partial provider failure',async()=>{
  const f=setup('b'),gate=deferred();f.api.beforePost=async(url,p)=>{if(url==='/api/vision-providers')await gate.promise;if(p.provider_id==='a')throw Error('fixture binding failed');};
  const a=assert.rejects(f.run.applyTranslationModel(f.provider('a'),'a-new'),/默认接口切换失败/);await tick();f.run.saveDraft();gate.resolve();await a;await f.run.settle();
  assert.equal(f.disk.provider_id,'b');assert.equal(f.disk.prompt,'edited');assert.match(f.field('status').textContent,/翻译模型已保存，但默认接口切换失败/);assert.equal(f.field('status').failed,true);
});

test('parser entry enables an already saved model without rewriting the provider',async()=>{
  const f=setup();
  f.disk.enabled=false;
  await f.run.applyTranslationModel(f.provider('b'),'b-old',{enable:true});
  assert.equal(f.disk.enabled,true);
  assert.equal(f.disk.provider_id,'b');
  assert.deepEqual(f.posts,[['/api/text-translation',{mode:'bound',provider_id:'b',enabled:true}]]);
});

test('parser pool selection does not add a custom model',async()=>{
  const f=setup();
  await f.run.applyTranslationModel(f.provider('b'),'b-next',{enable:true});
  assert.equal(f.providers[1].text_model,'b-next');
  assert.deepEqual(f.providers[1].custom_models,[]);
});
