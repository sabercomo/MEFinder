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

  const LANG_LABELS = {'zh-CN': '中文译文', 'zh-TW': '繁體譯文', en: 'English', ja: '日本語訳', de: 'Deutsch'};

  function makeBrandIcon(providerId) {
    const info = global.MEFinder.visionProviders?.brandIconForId?.(providerId);
    if (!info) return null;
    const img = document.createElement('img');
    if (info.cls) img.className = info.cls;
    img.alt = '';
    img.src = info.src;
    return img;
  }

  let draftProviderId = '';

  function availableProviders() {
    const vpList = (typeof parserStore !== 'undefined' && Array.isArray(parserStore.visionConfig?.providers))
      ? parserStore.visionConfig.providers.filter(p => p.enabled && (p.api_base || p.managed))
      : [];
    const seen = new Set(vpList.map(p => p.id));
    const extras = (saved?.providers || []).filter(p => p && !seen.has(p.id));
    return vpList.concat(extras);
  }

  function fullProviderOf(id) {
    if (!id) return null;
    const all = typeof parserStore !== 'undefined' ? (parserStore.visionConfig?.providers || []) : [];
    return all.find(p => p.id === id) || saved?.providers?.find(p => p.id === id) || null;
  }

  function setPickerValue(id, value) {
    const picker = byId(id);
    if (!picker) return;
    let selected;
    for (const option of picker.querySelectorAll('.app-select-option')) {
      const matches = option.dataset.value === value;
      option.classList.toggle('is-selected', matches);
      option.setAttribute('aria-selected', String(matches));
      if (matches) selected = option;
    }
    picker.dataset.value = selected ? value : '';
    const label = picker.querySelector('.app-select-value');
    if (label && selected) label.textContent = selected.textContent;
  }

  async function applyTranslationModel(provider, modelId, {enable = false} = {}) {
    if (!provider || !modelId) return;
    const targetId = provider.id;
    const selection = beginProviderSelection(targetId);
    status('正在更新翻译模型…');
    return enqueueSave(async token => {
      let modelSaved = false;
      try {
        // A preceding queued model save may have added another custom model.
        provider = fullProviderOf(targetId) || provider;
        if (provider.enabled === false) throw new Error('此接口已停用或不可用');
        if (provider.text_model !== modelId || !provider.text_configured) {
          const payloadProvider = {
            id: provider.id,
            name: provider.name,
            api_base: provider.api_base || '',
            model: provider.model || '',
            text_model: modelId,
            api_key: '',
            enabled: true
          };
          // Only the text translation form accepts model names outside the configured pool.
          if (!enable && !provider.managed) {
            payloadProvider.custom_models = [...new Set([...(provider.custom_models || []), modelId])];
          }
          const vpData = await postJSON('/api/vision-providers', {action: 'save_provider', provider: payloadProvider});
          modelSaved = true;
          if (typeof parserStore !== 'undefined') parserStore.visionConfig = vpData;
          if (!vpData.providers?.find(p => p.id === targetId)?.text_configured) {
            throw new Error('模型尚不可用，未切换默认接口');
          }
        }
        const binding = {mode: 'bound', provider_id: targetId};
        if (enable) binding.enabled = true;
        const config = await postJSON(endpoint, binding);
        if (!config.configured || config.provider_id !== targetId || config.model !== modelId) {
          throw new Error('所选接口或模型已不可用');
        }
        finishProviderSelection(selection, config);
        reportSaved(token);
      } catch (failure) {
        const refreshed = await recoverProviderSelection(selection);
        const prefix = modelSaved ? '翻译模型已保存，但默认接口切换失败：' : '保存翻译模型失败：';
        const message = prefix + failure.message;
        reportProviderFailure(selection, token, message, refreshed);
        throw new Error(message);
      }
    });
  }

  function renderModelPicker(activeProv) {
    const host = byId('model-picker');
    const row = byId('model-row');
    if (!host || !row) return;
    if (!activeProv) {
      row.hidden = true;
      host.replaceChildren();
      return;
    }
    row.hidden = false;
    const vp = global.MEFinder.visionProviders;
    if (vp?.ensureProviderCatalog && activeProv.api_base) {
      vp.ensureProviderCatalog(activeProv, () => {
        const stillCur = fullProviderOf(draftProviderId || saved?.provider_id || '');
        if (stillCur && stillCur.id === activeProv.id) renderModelPicker(stillCur);
      });
    }
    const cat = vp?.catalogCacheEntry?.(activeProv.id, activeProv.api_base);
    const models = vp?.collectProviderModels
      ? vp.collectProviderModels(activeProv, 'translation')
      : (activeProv.text_model || activeProv.model ? [{id: activeProv.text_model || activeProv.model, tag: '当前'}] : []);
    const selectedModel = activeProv.text_model || (saved?.provider_id === activeProv.id ? (saved?.model || '') : '') || '';

    if (vp?.buildPickList) {
      const select = id => applyTranslationModel(activeProv, id).catch(() => {});
      host.replaceChildren(vp.buildPickList({
        ariaLabel: '选择翻译模型',
        models,
        selected: selectedModel,
        savedRoleModel: activeProv.text_model || '',
        allowManual: !activeProv.managed,
        loading: !!cat?.loading,
        fetchError: cat?.error || '',
        emptyText: activeProv.managed ? 'Magpie 暂未返回可用模型，请确认服务或插件已开启' : '暂无已保存模型，可在下方手动输入模型名',
        onSelect: select,
        onApplyManual: select
      }));
    } else {
      host.replaceChildren(node('div', 'pick-empty', selectedModel || '请先前往「解析接口」加载模型'));
    }
  }

  function renderCurrentProvider() {
    if (!saved) return;
    const list = availableProviders();
    const activeId = draftProviderId || saved.provider_id || '';
    const activeProv = fullProviderOf(activeId) || (list.length ? fullProviderOf(list[0].id) : null);
    const configured = saved.configured;
    const optionsHost = byId('provider-options');
    if (optionsHost) {
      optionsHost.replaceChildren(...list.map(p => {
        const sel = p.id === (activeProv?.id || '');
        const vp = global.MEFinder.visionProviders;
        const icon = vp?.brandAvatarNode ? vp.brandAvatarNode(p, true) : makeBrandIcon(p.id);
        const btn = node('button', 'app-select-option' + (sel ? ' is-selected' : ''));
        btn.type = 'button';
        btn.dataset.value = p.id;
        btn.setAttribute('role', 'option');
        btn.setAttribute('aria-selected', String(sel));
        if (icon) { icon.setAttribute('aria-hidden', 'true'); btn.append(icon); }
        btn.append(node('span', '', p.name));
        return btn;
      }));
      const picker = byId('provider-picker');
      if (picker) picker.dataset.value = activeProv?.id || '';
    }

    const name = activeProv ? activeProv.name
      : saved.provider_id ? '默认翻译接口不可用' : '选择翻译接口';
    const vp = global.MEFinder.visionProviders;
    const icon = activeProv ? (vp?.brandAvatarNode ? vp.brandAvatarNode(activeProv, true) : makeBrandIcon(activeProv.id)) : null;
    byId('provider-current').replaceChildren(...(icon ? [icon] : []), node('span', '', name));

    const noProvider = !configured && !list.length;
    byId('provider-row').hidden = noProvider;
    byId('provider-empty').hidden = !noProvider;
    if (draftProviderId && activeProv && !activeProv.text_configured) {
      byId('provider-hint').textContent = '请在下方选择一个模型作为此接口的翻译模型。';
    } else if (!configured && !noProvider) {
      byId('provider-hint').textContent = '请选择已绑定的翻译接口，或在下方选择一个翻译模型。';
    } else {
      byId('provider-hint').textContent = '';
    }
    renderModelPicker(noProvider ? null : activeProv);
  }

  function clearEntries() {
    for (const entry of entries.values()) {
      entry.controller?.abort();
    }
    entries.clear();
  }

  function bindPicker(id, pick) {
    const picker = byId(id);
    const trigger = picker.querySelector('.app-select-trigger');
    const isOpen = () => picker.classList.contains('is-open');
    const close = () => {
      closeAppSelects();
      trigger.focus({preventScroll: true});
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
      .some(key => saved[key] !== config[key])) clearEntries();
    saved = config;
    global.MEFinder.visionProviders?.renderActiveChain();
    byId('enabled').checked = config.enabled;
    byId('enabled-label').textContent = config.enabled ? '开启' : '关闭';
    form.hidden = !config.enabled;
    cacheCount(config.cache_count);
    renderCurrentProvider();
    if (populate) {
      setPickerValue('lang', config.target_lang);
      byId('slot-materials').checked = config.show_materials;
      byId('slot-search').checked = config.show_search;
      byId('prompt').value = config.prompt;
    }
    for (const view of Object.values(views)) render(view);
  }

  async function load() {
    let pending;
    do { pending = saveChain; await pending; } while (pending !== saveChain);
    const token = ++revision;
    try {
      const config = await getJSON(endpoint);
      if (token !== revision) return;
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
      target_lang:byId('lang').dataset.value,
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
    try { await enqueueSave(operation); }
    catch (failure) { status(failure.message, true, feedbackId); }
    finally {
      busy = false;
      control.disabled = false;
      form.removeAttribute('aria-busy');
    }
  }

  let saveChain = Promise.resolve();
  let writeRevision = 0, draftRevision = 0, providerRevision = 0;
  let providerFailure = '';

  function enqueueSave(operation) {
    ++revision; // Invalidate reads immediately, including those already in flight.
    const token = ++writeRevision;
    const task = saveChain.then(() => operation(token));
    saveChain = task.catch(() => {});
    return task;
  }

  function reportSaved(token) {
    if (token !== writeRevision) return;
    if (providerFailure) status(providerFailure, true);
    else if (dirty) status('其他翻译设置尚未保存', true);
    else if (draftProviderId) status('请选择翻译模型以完成接口切换');
    else status('已保存');
  }

  function beginProviderSelection(providerId) {
    draftProviderId = providerId;
    return ++providerRevision;
  }

  function finishProviderSelection(selection, config) {
    if (selection === providerRevision) {
      draftProviderId = '';
      providerFailure = '';
    }
    accept(config, !dirty);
    global.MEFinder.visionProviders?.render?.();
  }

  function reportProviderFailure(selection, token, message, refreshed) {
    if (selection !== providerRevision) return;
    providerFailure = message + (refreshed ? '' : '；无法重新读取已保存配置，请重新打开设置');
    if (token === writeRevision) status(providerFailure, true);
  }

  async function recoverProviderSelection(selection) {
    // Two distinct endpoints persist independently. Re-read, never roll back
    // the registry with a stale provider payload after an ambiguous failure.
    if (selection === providerRevision) draftProviderId = '';
    const [registry, translation] = await Promise.allSettled([
      getJSON('/api/vision-providers'), getJSON(endpoint)
    ]);
    if (registry.status === 'fulfilled' && typeof parserStore !== 'undefined') {
      parserStore.visionConfig = registry.value;
    }
    if (translation.status === 'fulfilled') accept(translation.value, !dirty);
    else renderCurrentProvider();
    global.MEFinder.visionProviders?.render?.();
    return registry.status === 'fulfilled' && translation.status === 'fulfilled';
  }

  function saveDraft() {
    const values = data();
    const draft = ++draftRevision;
    dirty = true;
    return enqueueSave(async token => {
      try {
        const config = await postJSON(endpoint, values);
        if (draft === draftRevision) dirty = false;
        accept(config, !dirty);
        reportSaved(token);
      } catch (error) {
        if (token === writeRevision) status(error.message, true);
      }
    });
  }
  function setDefaultProvider(providerId) {
    const selection = beginProviderSelection(providerId);
    return enqueueSave(async token => {
      try {
        const config = await postJSON(endpoint, {mode: 'bound', provider_id: providerId});
        if (!config.configured || config.provider_id !== providerId) throw new Error('此接口已停用或不可用');
        finishProviderSelection(selection, config);
        reportSaved(token);
      } catch (error) {
        const refreshed = await recoverProviderSelection(selection);
        reportProviderFailure(selection, token, error.message, refreshed);
        throw error;
      }
    });
  }
  bindPicker('provider-picker', providerId => {
    const prov = fullProviderOf(providerId);
    if (!prov) return;
    if (prov.text_configured) {
      status('正在切换接口…');
      setDefaultProvider(providerId).catch(() => {});
    } else {
      beginProviderSelection(providerId);
      status('请选择翻译模型以完成接口切换');
    }
    renderCurrentProvider();
  });
  bindPicker('lang', value => {
    setPickerValue('lang', value);
    saveDraft();
  });
  byId('prompt').addEventListener('input', () => { dirty = true; ++draftRevision; });
  for (const id of ['prompt', 'slot-materials', 'slot-search']) {
    byId(id).addEventListener('change', saveDraft);
  }
  form.addEventListener('submit', event => {
    event.preventDefault();
    saveDraft();
  });
  byId('goto-parser').addEventListener('click', openVisionSettings);
  var mergeTranslationLink = document.getElementById('merge-translation-link');
  if (mergeTranslationLink) mergeTranslationLink.addEventListener('click', openSettings);
  byId('switch-custom').addEventListener('click', () => {
    openVisionSettings();
    startAddVisionProvider();
  });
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
    clearEntries();
    cacheCount(result.cache_count);
    for (const view of Object.values(views)) render(view);
    status('已清空本次会话的本机译文缓存');
  }));

  function update(surface) {
    const view = views[surface];
    if (view) render(view);
    return view;
  }

  function cancelTranslate(view) {
    const existing = entries.get(view.key);
    if (!existing || existing.state !== 'loading') return;
    existing.controller?.abort();
    entries.delete(view.key);
    update(view.surface);
  }

  async function translate(view, force = false) {
    const {key, surface, text} = view;
    const existing = entries.get(key);
    if (existing?.state === 'loading') {
      cancelTranslate(view);
      return;
    }
    if (!force && existing?.state === 'done') {
      existing.open = !existing.open;
      update(surface);
      return;
    }
    const controller = typeof AbortController === 'function' ? new AbortController() : null;
    const entry = {state: 'loading', open: true, model: saved.model, controller};
    entries.set(key, entry);
    if (entries.size > 128) entries.delete(entries.keys().next().value);
    update(surface);
    try {
      const opts = controller ? {signal: controller.signal} : undefined;
      const result = await postJSON(endpoint + '/translate', {text, force}, opts);
      if (entries.get(key) !== entry) return;
      Object.assign(entry, result, {state: 'done', controller: null});
      cacheCount(result.cache_count);
    } catch (failure) {
      if (failure?.name === 'AbortError' || entries.get(key) !== entry) return;
      Object.assign(entry, {state: 'failed', code: failure.code, error: failure.message, controller: null});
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
    entryPoint.disabled = false;
    entryPoint.textContent = entry?.state === 'loading' ? '翻译中…' : entry?.state === 'done'
      ? (entry.open ? '隐藏译文' : '显示译文') : '翻译';
    entryPoint.setAttribute('aria-expanded', String(!section.hidden));
    section.replaceChildren();
    if (!entry?.open) return;
    section.dataset.state = entry.state;
    const failed = entry.state === 'failed';
    const head = node('div', 'translation-result-head');
    const heading = failed
      ? '翻译未完成'
      : entry.state === 'loading'
        ? '正在翻译'
        : (LANG_LABELS[entry.target_lang] || '译文');
    head.append(node('strong', '', heading));
    if (!failed && entry.model) {
      head.append(node('span', '', [entry.provider_name, entry.model].filter(Boolean).join(' · ')));
    }
    if (entry.state === 'loading') {
      const headActions = node('span', 'translation-result-actions');
      const cancel = button('取消', 'translation-inline-btn');
      cancel.addEventListener('click', () => cancelTranslate(view));
      headActions.append(cancel);
      head.append(headActions);
      const skeleton = node('div', 'translation-skeleton');
      skeleton.setAttribute('aria-hidden', 'true');
      skeleton.append(
        node('span', 'translation-skel-line'),
        node('span', 'translation-skel-line is-mid'),
        node('span', 'translation-skel-line is-short')
      );
      section.append(head, skeleton);
      return;
    }
    if (failed) {
      section.append(head, node('p', 'translation-result-text', entry.error));
      const actions = node('div', 'translation-form-row');
      const configure = entry.code === 'unconfigured' || entry.code === 'disabled';
      const retry = button(configure ? '前往设置' : '重试');
      retry.addEventListener('click', configure ? openSettings : () => translate(view, true));
      actions.append(retry);
      section.append(actions);
      return;
    }
    const headActions = node('span', 'translation-result-actions');
    const copy = button('复制译文', 'translation-inline-btn');
    copy.setAttribute('aria-label', '复制译文');
    const retry = button('重新翻译', 'translation-inline-btn');
    copy.addEventListener('click', () => navigator.clipboard.writeText(entry.text).then(() => {
      copy.textContent = '✓ 已复制';
      copy.classList.add('is-copied');
      clearTimeout(copy._copiedTimer);
      copy._copiedTimer = setTimeout(() => {
        copy.textContent = '复制译文';
        copy.classList.remove('is-copied');
      }, 1800);
    }, failure => showToast(failure.message, 'danger')));
    retry.addEventListener('click', () => translate(view, true));
    headActions.append(copy, retry);
    head.append(headActions);
    const output = node('p', 'translation-result-text');
    output.lang = entry.target_lang;
    global.MEFinder.appendPassage(output, entry.text);
    section.append(head, output);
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
  global.MEFinder.textTranslation = Object.freeze({
    attach,
    load,
    renderCurrentProvider,
    binding: () => saved && {mode: saved.mode, id: saved.provider_id, configured: saved.configured},
    summary: () => saved ? {
      enabled: !!saved.enabled,
      configured: !!saved.configured,
      mode: saved.mode || 'bound',
      provider_id: saved.provider_id || '',
      model: saved.model || '',
      target_lang: saved.target_lang || 'zh-CN',
      providers: saved.providers || []
    } : null,
    setDefaultProvider,
    applyTranslationModel,
  });
  load();
}(window));
