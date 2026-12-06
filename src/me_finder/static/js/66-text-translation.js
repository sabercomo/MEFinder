(function (global) {  // module: 66-text-translation.js
  'use strict';

  const {node, button} = global.MEFinderMaterials;
  const {getJSON, postJSON} = global.MEFinderApi;
  const endpoint = '/api/text-translation';
  const byId = id => document.getElementById('tr-' + id);
  const form = byId('config');
  const tabs = document.getElementById('translation-settings-tab');
  const entries = new Map();
  const views = {};
  let saved, revision = 0, busy = false;
  let dirty = false;

  function pickerOption(value, label) {
    const option = button(label, 'app-select-option');
    option.dataset.value = value;
    return option;
  }

  function setPickerValue(id, value) {
    const picker = byId(id);
    let selected;
    for (const option of picker.querySelectorAll('.app-select-option')) {
      const matches = option.dataset.value === value;
      option.classList.toggle('is-selected', matches);
      option.setAttribute('aria-selected', String(matches));
      if (matches) selected = option;
    }
    picker.dataset.value = selected ? value : '';
    const label = picker.querySelector('.app-select-value');
    if (label) label.textContent = selected?.textContent || '选择已保存接口';
  }

  function bindPicker(id, pick, input) {
    const picker = byId(id);
    const trigger = picker.querySelector('.app-select-trigger');
    const isOpen = () => picker.classList.contains('is-open');
    const close = () => {
      closeAppSelects();
      (input || trigger).focus({preventScroll: true});
    };
    trigger.addEventListener('click', event => {
      if (isOpen()) close();
      else toggleAppSelect(event, picker.id);
    });
    picker.addEventListener('keydown', event => {
      if (event.key === 'Escape' && isOpen()) {
        event.preventDefault();
        event.stopPropagation();
        close();
      } else if (!isOpen() && !trigger.hidden && ['ArrowDown', 'ArrowUp'].includes(event.key)) {
        event.preventDefault();
        toggleAppSelect(event, picker.id);
      }
    });
    picker.addEventListener('focusout', event => {
      if (isOpen() && !picker.contains(event.relatedTarget)) closeAppSelects();
    });
    const menu = picker.querySelector('.app-select-menu');
    // In WKWebView, moving focus on mousedown can dismiss the menu before click.
    menu.addEventListener('mousedown', event => {
      if (event.target.closest('.app-select-option')) event.preventDefault();
    });
    menu.addEventListener('click', event => {
      const option = event.target.closest('.app-select-option');
      if (!option) return;
      pick(option.dataset.value);
      close();
    });
  }

  function status(text = '', failed = false, id = 'status') {
    const feedback = byId(id);
    feedback.textContent = text;
    feedback.classList.toggle('is-error', failed);
  }

  function cacheCount(count) {
    if (saved) saved.cache_count = count;
    byId('cache-count').textContent = '本次会话已缓存 ' + count + ' 条译文';
  }

  function openSettings() {
    navigateTo('settings');
    showSettingsCategory('text-translation-settings');
    load();
  }

  function accept(config, populate) {
    if (saved && ['enabled', 'mode', 'provider_id', 'api_base', 'model', 'target_lang', 'prompt', 'configured']
      .some(key => saved[key] !== config[key])) entries.clear();
    saved = config;
    byId('enabled').checked = config.enabled;
    byId('enabled-label').textContent = config.enabled ? '开启' : '关闭';
    form.hidden = !config.enabled;
    cacheCount(config.cache_count);
    const selectedProvider = populate ? config.provider_id : byId('provider').dataset.value;
    byId('provider-options').replaceChildren(...config.providers.map(item =>
      pickerOption(item.id, item.name + ' · ' + item.model)));
    setPickerValue('provider', selectedProvider);
    if (populate) {
      setPickerValue('lang', config.target_lang);
      byId('slot-materials').checked = config.show_materials;
      byId('slot-search').checked = config.show_search;
      byId('prompt').value = config.prompt;
    }
    byId('provider-row').hidden=!config.providers.length;
    byId('provider-empty').hidden=!!config.providers.length;
    byId('provider-hint').textContent=config.provider_id&&!config.configured?'原接口不可用，请重新选择':'';

    for (const view of Object.values(views)) render(view);
  }

  async function load() {
    await saveChain;
    const token = ++revision;
    try {
      const config = await getJSON(endpoint);
      if (token !== revision || busy) return;
      accept(config, !dirty);
      byId('enabled').disabled = false;
      status('', false, 'switch-status');
      if (!dirty && config.configured && !byId('status').textContent) status('已保存');
    } catch (failure) {
      if (token === revision) status(failure.message, true, 'switch-status');
    }
  }

  function data() {
    const result = {
      mode:'bound', provider_id:byId('provider').dataset.value || saved?.provider_id || '', target_lang:byId('lang').dataset.value,
      show_materials:byId('slot-materials').checked,show_search:byId('slot-search').checked,prompt:byId('prompt').value
    };
    return result;
  }

  async function perform(control, message, operation, feedbackId = 'status') {
    if (busy) return;
    busy = true;
    control.disabled = true;
    form.setAttribute('aria-busy', 'true');
    status(message, false, feedbackId);
    try { await saveChain; await operation(); }
    catch (failure) { status(failure.message, true, feedbackId); }
    finally {
      busy = false;
      control.disabled = false;
      form.removeAttribute('aria-busy');
    }
  }

  let saveChain = Promise.resolve();
  function saveDraft() {
    const values=data(), token=++revision;
    dirty=true;
    saveChain=saveChain.then(async()=>{
      const config=await postJSON(endpoint,values);
      if(token!==revision)return;
      dirty=false; accept(config,true); status('已保存');
    }).catch(error=>status(error.message,true));
  }
  for (const id of ['provider','lang']) bindPicker(id,value=>{setPickerValue(id,value);saveDraft();});
  for (const id of ['prompt','slot-materials','slot-search']) byId(id).addEventListener('change',saveDraft);
  form.addEventListener('submit',event=>{event.preventDefault();saveDraft();});
  byId('goto-parser').addEventListener('click', openVisionSettings);
  byId('switch-custom').addEventListener('click',()=>{openVisionSettings();startAddVisionProvider();});
  byId('enabled').addEventListener('change', () => {
    const checked = byId('enabled').checked;
    if (busy) {
      byId('enabled').checked = saved.enabled;
      return;
    }
    perform(byId('enabled'), '正在保存…', async () => {
      try {
        const config = await postJSON(endpoint, {enabled: checked});
        accept(config, !dirty);
        status('', false, 'switch-status');
        if (!dirty && config.configured && !byId('status').textContent) status('已保存');
      } catch (failure) {
        byId('enabled').checked = saved.enabled;
        throw failure;
      }
    }, 'switch-status');
  });
  byId('clear-cache').addEventListener('click', () => perform(byId('clear-cache'), '正在清空…', async () => {
    const result = await postJSON(endpoint + '/cache/clear');
    entries.clear();
    cacheCount(result.cache_count);
    for (const view of Object.values(views)) render(view);
    status('已清空本次会话的本机译文缓存。');
  }));

  function update(surface) {
    const view = views[surface];
    if (view) render(view);
    return view;
  }

  async function translate(view, force = false) {
    const {key, surface, text} = view;
    const existing = entries.get(key);
    if (existing?.state === 'loading') return;
    if (!force && existing?.state === 'done') {
      existing.open = !existing.open;
      update(surface);
      return;
    }
    const entry = {state: 'loading', open: true, model: saved.model};
    entries.set(key, entry);
    if (entries.size > 128) entries.delete(entries.keys().next().value);
    update(surface);
    try {
      const result = await postJSON(endpoint + '/translate', {text, force});
      if (entries.get(key) !== entry) return;
      Object.assign(entry, result, {state: 'done'});
      cacheCount(result.cache_count);
    } catch (failure) {
      Object.assign(entry, {state: 'failed', code: failure.code, error: failure.message});
    } finally {
      const current = update(surface);
      if (current?.key === key && current.section.offsetHeight && entries.get(key) === entry) {
        const pane = current.section.closest('.detail-scroll, .materials-detail-scroll');
        if (pane && pane.clientHeight && current.section.getBoundingClientRect().top > pane.getBoundingClientRect().bottom - 48) {
          pane.scrollTop += current.section.getBoundingClientRect().top - pane.getBoundingClientRect().top - 12;
        }
      }
    }
  }

  function render(view) {
    const {surface, key, entryPoint, section} = view;
    const enabled = saved?.enabled && saved['show_' + surface];
    entryPoint.hidden = !enabled;
    const entry = enabled && entries.get(key);
    section.hidden = !entry?.open;
    entryPoint.disabled = entry?.state === 'loading';
    entryPoint.textContent = entry?.state === 'loading' ? '翻译中…' : entry?.state === 'done'
      ? (entry.open ? '隐藏译文' : '显示译文') : '翻译';
    entryPoint.setAttribute('aria-expanded', String(!section.hidden));
    section.replaceChildren();
    if (!entry?.open) return;
    section.dataset.state = entry.state;
    const failed = entry.state === 'failed';
    const head = node('div', 'translation-result-head');
    head.append(node('strong', '', failed ? '翻译未完成' : entry.state === 'loading' ? '正在翻译' : '译文'));
    if (!failed && entry.model) head.append(node('span', '', [entry.provider_name,entry.model].filter(Boolean).join(' · ')));
    section.append(head);
    if (entry.state === 'loading') return;
    const actions = node('div', 'translation-form-row');
    if (failed) {
      section.append(node('p', 'translation-result-text', entry.error));
      const configure = entry.code === 'unconfigured' || entry.code === 'disabled';
      const retry = button(configure ? '前往设置' : '重试');
      retry.addEventListener('click', configure ? openSettings : () => translate(view, true));
      actions.append(retry);
    } else {
      const output = node('p', 'translation-result-text');
      output.lang = entry.target_lang;
      global.MEFinder.appendPassage(output, entry.text);
      section.append(output);
      const copy = button('复制译文');
      const retry = button('重新翻译');
      copy.addEventListener('click', () => navigator.clipboard.writeText(entry.text)
        .then(() => showToast('已复制译文', 'success'), failure => showToast(failure.message, 'danger')));
      retry.addEventListener('click', () => translate(view, true));
      actions.append(copy, retry);
    }
    section.append(actions);
  }

  function attach(surface, id, text, inline, actions) {
    if (typeof text !== 'string' || !text.trim()) return;
    const key = JSON.stringify([surface, id, text]);
    const entryPoint = button('翻译', 'action-btn translation-trigger');
    const section = node('section', 'translation-result');
    section.id = surface + '-translation-result';
    section.setAttribute('aria-label', '译文');
    section.setAttribute('aria-live', 'polite');
    entryPoint.setAttribute('aria-controls', section.id);
    const view = {surface, key, text, entryPoint, section};
    entryPoint.addEventListener('click', () => translate(view));
    views[surface] = view;
    actions.append(entryPoint);
    inline.append(section);
    render(view);
  }

  tabs.addEventListener('click', () => {
    showSettingsCategory('text-translation-settings');
    load();
  });
  global.MEFinder.textTranslation = Object.freeze({attach,load,currentProvider:()=>saved?.enabled?saved.provider_id:''});
  load();
}(window));
