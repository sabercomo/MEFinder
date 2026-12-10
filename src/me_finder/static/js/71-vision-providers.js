/* IIFE 包裹：远程视觉供应商与导入页供应商选择保持私有。
   模块间调用统一走 MEFinder.visionProviders；只有内联处理器显式挂到全局。 */
(function (global) {  // module: 71-vision-providers.js
  /* ═══ Optional OpenAI-compatible vision providers ═══ */
  var VISION_BRAND_RULES = [
    {re: /dashscope|aliyuncs/i, name: '通义千问', color: '#615CED', icon: 'qwen-color.svg', base: 'https://dashscope.aliyuncs.com/compatible-mode/v1'},
    {re: /moonshot/i, name: '月之暗面 Kimi', color: '#1E1F24', icon: 'kimi-color.svg', iconBg: '#101319', base: 'https://api.moonshot.cn/v1'},
    {re: /deepseek/i, name: '深度求索 DeepSeek', color: '#4D6BFE', icon: 'deepseek-color.svg', base: 'https://api.deepseek.com'},
    {re: /bigmodel|zhipu/i, name: '智谱 GLM', color: '#3859FF', icon: 'zhipu-color.svg', base: 'https://open.bigmodel.cn/api/paas/v4'},
    {re: /siliconflow/i, name: '硅基流动', color: '#7C3AED', icon: 'siliconcloud-color.svg', base: 'https://api.siliconflow.cn/v1'},
    {re: /volces|volcengine|doubao/i, name: '火山方舟（豆包）', color: '#3370FF', icon: 'doubao-color.svg', base: 'https://ark.cn-beijing.volces.com/api/v3'},
    {re: /hunyuan/i, name: '腾讯混元', color: '#0052D9', icon: 'hunyuan-color.svg', base: 'https://api.hunyuan.cloud.tencent.com/v1'},
    {re: /baidubce|qianfan/i, name: '百度千帆', color: '#2932E1', icon: 'wenxin-color.svg', base: 'https://qianfan.baidubce.com/v2'},
    {re: /stepfun/i, name: '阶跃星辰', color: '#0057FF', icon: 'stepfun-color.svg', base: 'https://api.stepfun.com/v1'},
    {re: /minimax/i, name: 'MiniMax', color: '#F23F5D', icon: 'minimax-color.svg', base: 'https://api.minimaxi.com/v1'},
    {re: /openrouter/i, name: 'OpenRouter', iconBg: '#18202A', color: '#8B5CF6', icon: 'openrouter-color.svg', base: 'https://openrouter.ai/api/v1'},
    {re: /openai\.com/i, name: 'OpenAI', color: '#10A37F', icon: 'openai.svg', base: 'https://api.openai.com/v1'},
    {re: /googleapis|gemini/i, name: 'Gemini', color: '#4285F4', icon: 'gemini-color.svg', base: 'https://generativelanguage.googleapis.com/v1beta/openai'},
    {re: /anthropic/i, name: 'Claude', color: '#D97757', icon: 'claude-color.svg', base: 'https://api.anthropic.com/v1'},
    {re: /(^|\W)x\.ai|grok/i, name: 'Grok', color: '#1D1F23', icon: 'grok.svg', base: 'https://api.x.ai/v1'},
    {re: /mistral/i, name: 'Mistral', color: '#FA520F', icon: 'mistral-color.svg', base: 'https://api.mistral.ai/v1'},
    {re: /groq/i, name: 'Groq', color: '#F55036', icon: 'groq.svg', base: 'https://api.groq.com/openai/v1'},
    {re: /together/i, name: 'Together', color: '#0F6FFF', icon: 'together-color.svg', base: 'https://api.together.xyz/v1'}
  ];
  const PALETTE = ['#1677FF', '#7B5EC7', '#C9446A', '#B85C2B', '#637A50', '#0E8A8A', '#B0499B', '#4D6BFE'];
  const MODEL_ICONS = [
    ['kimi', 'kimi-color.svg'], ['qwen', 'qwen-color.svg'], ['deepseek', 'deepseek-color.svg'],
    ['glm', 'zhipu-color.svg'], ['gpt', 'openai.svg'], ['gemini', 'gemini-color.svg'],
    ['claude', 'claude-color.svg'], ['grok', 'grok.svg'], ['groq', 'groq.svg']
  ];
  const MONO_DARK = {'openai.svg': 'a2-mono-dark', 'grok.svg': 'a2-mono-dark', 'groq.svg': 'a2-mono-dark'};
  const AVATAR_CLS = {...MONO_DARK, 'magpie.png': 'a2-magpie'};
  const BADGE_CLS = {...MONO_DARK, 'kimi-color.svg': 'a2-kimi', 'openrouter-color.svg': 'a2-openrouter'};
  const ROLE_LABELS = {vision: '视觉解析', translation: '文本翻译'};
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const basePop = {open: false, active: -1, flat: [], showAll: false};
  const rolePickers = [];
  let gatewayRules = [], importQuery = '', writePending = false, writeRevision = 0, readRevision = 0, visionNameAutoValue = '';

  const byId = id => document.getElementById(id);
  const valOf = id => byId(id).value.trim();
  const trimSlash = s => (s || '').replace(/\/+$/, '');
  const stripScheme = s => (s || '').replace(/^https?:\/\//, '');
  const allProviders = () => parserStore.visionConfig.providers || [];
  const findProvider = id => allProviders().find(p => p.id === id);
  const configuredVisionProviders = () => allProviders().filter(p => p.enabled && p.configured);
  const providerTitle = p => p.name + ' · ' + (p.model || '未选择模型');
  const wrapIndex = (i, d, n) => (i + d + n) % n;
  const focusQuiet = node => node?.focus({preventScroll: true});
  const colorOf = seed => PALETTE[visionHash(seed) % PALETTE.length];
  const brandImg = (icon, cls) => el('img', cls || '', null, {src: '/static/brands/' + icon, alt: ''});
  const jsonPost = body => ({method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  const setToggle = (node, open) => {
    if (node) { node.classList.toggle('is-open', open); node.setAttribute('aria-expanded', String(open)); }
  };

  function el(tag, cls, text, props, ...kids) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = String(text);
    if (props) {
      for (const [k, v] of Object.entries(props)) {
        if (k === 'data') Object.entries(v).forEach(([dk, dv]) => { if (dv != null) node.dataset[dk] = dv; });
        else if (k === 'attrs') Object.entries(v).forEach(([ak, av]) => { if (av != null) node.setAttribute(ak, String(av)); });
        else if (v !== undefined) node[k] = v;
      }
    }
    kids.forEach(c => c && node.append(c));
    return node;
  }

  function svgTag(name, attrs) {
    const node = document.createElementNS(SVG_NS, name);
    Object.entries(attrs).forEach(([k, v]) => v != null && node.setAttribute(k, String(v)));
    return node;
  }

  function svgEl(paths, cls, viewBox = '0 0 20 20') {
    const svg = svgTag('svg', {
      class: cls || null, viewBox, fill: 'none', stroke: 'currentColor',
      'stroke-width': '1.8', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true'
    });
    paths.forEach(d => svg.appendChild(svgTag('path', {d})));
    return svg;
  }

  function visionBrandFromBase(apiBase) {
    if (!apiBase) return null;
    const norm = trimSlash(apiBase);
    const hit = gatewayRules.find(r => r.base === norm) || VISION_BRAND_RULES.find(r => r.re.test(apiBase));
    if (hit) return hit;
    let host = '';
    try { host = new URL(apiBase.includes('://') ? apiBase : 'https://' + apiBase).hostname; } catch { return null; }
    const parts = host.split('.').filter(Boolean);
    let label = parts.length > 1 ? parts[parts.length - 2] : parts[0];
    if ((label === 'api' || !label) && parts.length) label = parts[0];
    return label ? {name: label[0].toUpperCase() + label.slice(1), color: colorOf(host)} : null;
  }

  function applyAvatar(node, provider, iconClsMap) {
    const brand = visionBrandFromBase(provider.api_base);
    if (brand?.icon) {
      node.classList.add('has-icon');
      node.style.background = brand.iconBg || '';
      node.replaceChildren(brandImg(brand.icon, iconClsMap?.[brand.icon]));
    } else {
      const name = (provider.name || brand?.name || '').trim();
      node.classList.remove('has-icon');
      node.style.background = brand?.color || colorOf(name || '?');
      node.textContent = (name[0] || '?').toUpperCase();
    }
    return node;
  }

  const visionAvatarNode = (provider, extra) =>
    applyAvatar(el('span', 'vision-avatar' + (extra ? ' ' + extra : '')), provider, AVATAR_CLS);

  function brandIconInfo(providerId) {
    const p = findProvider(providerId);
    if (!p) return null;
    if (p.managed) return {src: '/static/brands/magpie.png', cls: 'a2-magpie'};
    const icon = visionBrandFromBase(p.api_base)?.icon;
    return icon ? {src: '/static/brands/' + icon, cls: BADGE_CLS[icon] || ''} : null;
  }

  /* ── Base URL 常见服务商下拉 ── */
  function hideVisionPop(pop, input) {
    pop.hidden = true;
    pop.replaceChildren();
    if (input) input.setAttribute('aria-expanded', 'false');
  }

  function revealVisionPop(pop, input) {
    pop.hidden = false;
    if (input) input.setAttribute('aria-expanded', 'true');
    pop.querySelector('.vision-model-item.active')?.scrollIntoView({block: 'nearest'});
  }

  function renderVisionBasePop() {
    const pop = byId('vision-base-pop'), input = byId('vision-api-base'), toggle = byId('vision-base-toggle');
    if (!pop) return;
    const q = input ? input.value.trim().toLowerCase() : '';
    const presets = gatewayRules.concat(VISION_BRAND_RULES.filter(r => r.base));
    basePop.flat = (!q || basePop.showAll || presets.some(r => r.base.toLowerCase() === q))
      ? presets : presets.filter(r => r.name.toLowerCase().includes(q) || r.base.toLowerCase().includes(q));
    if (!basePop.open || !basePop.flat.length) {
      hideVisionPop(pop, input);
      input?.removeAttribute('aria-activedescendant');
      return setToggle(toggle, false);
    }
    setToggle(toggle, true);
    pop.replaceChildren();
    let group;
    const current = input.value.trim();
    basePop.flat.forEach((rule, i) => {
      const label = rule.gateway ? '本机网关' : '常见服务商';
      if (!group || group.getAttribute('aria-label') !== label) {
        group = el('div', '', null, {attrs: {role: 'group', 'aria-label': label}},
          el('div', 'vision-model-group', label, {attrs: {'aria-hidden': 'true'}}));
        pop.appendChild(group);
      }
      const cls = `vision-model-item vision-base-item${i === basePop.active ? ' active' : ''}${rule.gateway ? ' vision-gateway-item' : ''}`;
      group.appendChild(el('div', cls, null, {
        id: 'vision-base-option-' + i, data: {base: rule.base},
        attrs: {role: 'option', 'aria-selected': rule.base === current}
      },
        (!rule.gateway || rule.icon) && visionAvatarNode({api_base: rule.base, name: rule.name}, 'vision-avatar-sm'),
        el('span', 'vision-base-name', rule.name),
        el('span', 'vision-base-url', rule.gateway ? rule.base : stripScheme(rule.base))));
    });
    if (basePop.active >= 0) input.setAttribute('aria-activedescendant', 'vision-base-option-' + basePop.active);
    else input.removeAttribute('aria-activedescendant');
    revealVisionPop(pop, input);
  }

  function openVisionBasePop() {
    if (byId('vision-api-base').readOnly) return;
    rolePickers.forEach(p => p.close());
    basePop.open = true;
    renderVisionBasePop();
  }

  function closeVisionBasePop() {
    if (!basePop.open) return;
    Object.assign(basePop, {open: false, active: -1, showAll: false});
    renderVisionBasePop();
  }

  function toggleVisionBaseList(event) {
    event?.stopPropagation();
    if (basePop.open && basePop.showAll) return closeVisionBasePop();
    Object.assign(basePop, {showAll: true, active: -1});
    openVisionBasePop();
    byId('vision-api-base')?.focus();
  }

  function pickVisionBase(base) {
    const input = byId('vision-api-base');
    if (input) input.value = base || '';
    closeVisionBasePop();
    invalidateVisionModels();
    markSettingsSectionDirty('vision-save-hint');
    input?.focus();
  }

  function visionBaseKeydown(event) {
    if (event.key === 'Escape' && basePop.open) { event.preventDefault(); return closeVisionBasePop(); }
    if (byId('vision-api-base').readOnly) return;
    if (!basePop.open) {
      if (event.key === 'ArrowDown') { event.preventDefault(); openVisionBasePop(); }
      return;
    }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      if (!basePop.flat.length) return;
      basePop.active = wrapIndex(basePop.active, event.key === 'ArrowDown' ? 1 : -1, basePop.flat.length);
      renderVisionBasePop();
    } else if (event.key === 'Enter' && basePop.active >= 0 && basePop.active < basePop.flat.length) {
      event.preventDefault();
      pickVisionBase(basePop.flat[basePop.active].base);
    }
  }

  /* ── 角色模型选择器（视觉解析 / 文本翻译） ── */
  function bindRoleModelPicker(fields) {
    const visual = fields.dataset.modelRole === 'vision';
    const roleLabel = visual ? ROLE_LABELS.vision : ROLE_LABELS.translation;
    const input = fields.querySelector('[role=combobox]');
    const menu = fields.querySelector('[role=listbox]');
    const arrow = fields.querySelector('.combo-toggle');
    const refresh = fields.querySelector('.settings-model-fetch');
    const refreshLabel = refresh.querySelector('.settings-model-fetch-label') || refresh;
    const hint = fields.querySelector('[role=status]');
    let catalog = [], matches = [], active = -1, serial = 0, wantsMenu = false;

    const feedback = (msg, tone = '') => { hint.textContent = msg; hint.className = 'vision-model-hint settings-role-hint' + (tone ? ' ' + tone : ''); };
    const setOpen = open => { menu.hidden = !open; input.setAttribute('aria-expanded', String(open)); setToggle(arrow, open); };
    const setBusy = busy => { refresh.disabled = busy; refreshLabel.textContent = busy ? '获取中…' : '获取模型'; };
    const close = () => { wantsMenu = false; active = -1; setOpen(false); input.removeAttribute('aria-activedescendant'); menu.replaceChildren(); };
    const pick = id => { input.value = id; focusQuiet(input); close(); markSettingsSectionDirty('vision-save-hint'); };
    const reset = msg => { ++serial; catalog = []; close(); setBusy(false); feedback(msg); };
    const ensureFetch = () => { if (!refresh.disabled) fetchModels(); };

    function render(query = '') {
      if (fields.hidden) return;
      closeVisionBasePop();
      wantsMenu = true;
      active = -1;
      input.removeAttribute('aria-activedescendant');
      const eligible = visual ? catalog.filter(m => m.supports_images !== false) : catalog;
      const term = query.trim().toLowerCase();
      matches = eligible.filter(m => !term || m.id.toLowerCase().includes(term) || String(m.owned_by || '').toLowerCase().includes(term));
      if (catalog.length) {
        feedback(!eligible.length ? `已获取 ${catalog.length} 个模型，均未声明支持图像输入`
          : !matches.length ? `没有匹配当前输入的${roleLabel}模型，可清空输入或重新获取`
          : `已获取 ${catalog.length} 个模型，${roleLabel}可选 ${eligible.length} 个`);
      }
      menu.replaceChildren(...matches.map((item, i) => {
        const icon = MODEL_ICONS.find(([k]) => (item.id + ' ' + (item.owned_by || '')).toLowerCase().includes(k));
        return el('div', 'vision-model-item', null, {
          id: `${menu.id}-${i}`, data: {model: item.id}, attrs: {role: 'option', 'aria-selected': input.value === item.id}
        },
          icon && brandImg(icon[1], 'a2-model-icon a2-' + icon[0]),
          el('span', 'vision-model-id', item.id),
          !visual && item.supports_images === false && el('small', 'a2-model-kind', '仅文本'));
      }));
      setOpen(matches.length > 0);
    }

    async function fetchModels() {
      const provider = {id: valOf('vision-provider-id'), name: valOf('vision-provider-name'), api_base: valOf('vision-api-base'), api_key: valOf('vision-api-key')};
      const managed = byId('vision-api-base').readOnly;
      reset('');
      if (managed && !provider.api_base) return feedback('Magpie 已断开，请重新接入后再获取模型', 'is-error');
      if (!provider.api_base || !visionDraftHasUsableKey(provider)) {
        return feedback(!provider.api_base ? '请先填写 API 地址' : '请先填写 API Key', 'is-error');
      }
      const req = serial;
      focusQuiet(input); // Disabling a focused refresh button would blur the picker.
      wantsMenu = true;
      setBusy(true);
      feedback('正在读取接口可用模型…', 'is-loading');
      try {
        const resp = await MEFinderApi.fetch('/api/vision-providers/models', jsonPost({provider}));
        const data = await resp.json();
        if (req !== serial) return;
        if (!resp.ok || data.error) throw new Error(data.error || '获取模型失败');
        catalog = (data.models || []).filter(m => m && typeof m.id === 'string' && m.id.trim())
          .sort((a, b) => a.id.localeCompare(b.id, undefined, {sensitivity: 'base'}));
        feedback(catalog.length ? `已获取 ${catalog.length} 个模型` : '接口未返回模型，请手动填写模型名');
        if (wantsMenu && catalog.length && !fields.hidden) { focusQuiet(input); render(); }
      } catch (err) {
        if (req === serial) feedback(err.message + '；仍可手动填写模型名称', 'is-error');
      } finally {
        if (req === serial) setBusy(false);
      }
    }

    refresh.addEventListener('click', fetchModels);
    arrow.addEventListener('mousedown', e => e.preventDefault());
    arrow.addEventListener('click', () => {
      if (!menu.hidden) return close();
      if (!catalog.length) return ensureFetch();
      focusQuiet(input);
      render();
    });
    input.addEventListener('focus', () => catalog.length && render());
    input.addEventListener('input', () => render(input.value));
    input.addEventListener('keydown', e => {
      if (e.isComposing) return;
      if (e.key === 'Escape' && wantsMenu) { e.preventDefault(); return close(); }
      if (e.key === 'Enter' && !menu.hidden) { e.preventDefault(); return active !== -1 ? pick(matches[active].id) : close(); }
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
      e.preventDefault();
      if (!catalog.length) return ensureFetch();
      if (menu.hidden) render();
      if (!matches.length) return;
      if (active !== -1) menu.children[active].classList.remove('active');
      const down = e.key === 'ArrowDown';
      active = active === -1 ? (down ? 0 : matches.length - 1) : wrapIndex(active, down ? 1 : -1, matches.length);
      const opt = menu.children[active];
      opt.classList.add('active');
      input.setAttribute('aria-activedescendant', opt.id);
      opt.scrollIntoView({block: 'nearest'});
    });
    menu.addEventListener('mousedown', e => e.preventDefault()); // WKWebView: keep input focus until click.
    menu.addEventListener('click', e => { const opt = e.target.closest('[role=option]'); if (opt) pick(opt.dataset.model); });
    document.addEventListener('pointerdown', e => !fields.contains(e.target) && close());
    fields.addEventListener('focusout', e => !fields.contains(e.relatedTarget) && close());
    return {reset, close};
  }

  const invalidateVisionModels = () => rolePickers.forEach(p => p.reset(''));

  function visionDraftHasUsableKey(provider) {
    try { if (['localhost', '127.0.0.1', '[::1]'].includes(new URL(provider.api_base).hostname)) return true; } catch {}
    if (provider.api_key) return true;
    const saved = provider.id && findProvider(provider.id);
    return !!(saved?.has_api_key && saved.api_base === trimSlash(provider.api_base));
  }

  /* ── 导入页 & 失败恢复页 供应商下拉 ── */
  const RECOVERY_SELECT = 'import-recovery-provider';
  const VISION_SELECT = 'import-vision-provider';
  const visibleImportOptions = () => Array.from(document.querySelectorAll('#import-vision-provider-list .import-vision-option'));

  function updateProviderSelectLabel(prefix) {
    const container = byId(prefix), label = byId(prefix + '-label');
    if (!container || !label) return;
    const providers = configuredVisionProviders();
    const provider = providers.find(p => p.id === (container.dataset.value || ''));
    if (!provider) { label.textContent = providers.length ? '选择解析接口' : '请先在设置中配置'; return; }
    label.replaceChildren(visionAvatarNode(provider, 'vision-avatar-sm'), el('span', 'import-vision-name', providerTitle(provider)));
  }

  function syncProviderSelect(prefix, providers, preferred, forcePreferred, renderOptions) {
    const container = byId(prefix);
    const has = id => providers.some(p => p.id === id);
    const cur = container.dataset.value || '';
    container.dataset.value = !providers.length ? ''
      : (forcePreferred && has(preferred)) ? preferred
      : has(cur) ? cur : (has(preferred) ? preferred : providers[0].id);
    const trigger = container.querySelector('.app-select-trigger');
    if (trigger) trigger.disabled = !providers.length;
    container.classList.toggle('is-disabled', !providers.length);
    renderOptions();
    updateProviderSelectLabel(prefix);
  }

  function selectProviderDropdown(event, prefix, providerId, isRecovery) {
    event?.stopPropagation();
    const container = byId(prefix);
    if (container) {
      container.dataset.value = providerId;
      if (isRecovery) container.dataset.userSelected = 'true';
    }
    if (!isRecovery) importQuery = '';
    updateProviderSelectLabel(prefix);
    closeAppSelects();
    (isRecovery ? renderImportRecoveryProviderOptions : renderImportVisionProviderOptions)();
    global.MEFinder.imports.renderQueue();
  }

  function providerOptionNode(provider, selected, action, keydownAction) {
    const check = selected ? svgEl(['m5 10 3 3 7-7'], 'app-select-check') : null;
    if (check) check.setAttribute('stroke-width', '2');
    return el('button', 'app-select-option import-vision-option' + (selected ? ' is-selected' : ''), null, {
      type: 'button',
      data: {value: provider.id, action, actionKeydown: keydownAction || null},
      attrs: {role: 'option', 'aria-selected': selected}
    },
      visionAvatarNode(provider, 'vision-avatar-sm'),
      el('span', 'import-vision-opt', null, null,
        el('span', 'import-vision-opt-name', providerTitle(provider)),
        el('span', 'import-vision-opt-model', visionHostLabel(provider.api_base))),
      check);
  }

  function renderImportRecoveryProviderOptions() {
    const list = byId('import-recovery-provider-list'), container = byId(RECOVERY_SELECT);
    if (!list || !container) return;
    const providers = configuredVisionProviders(), current = container.dataset.value || '';
    list.replaceChildren(...(providers.length
      ? providers.map(p => providerOptionNode(p, p.id === current, 'selectImportRecoveryProvider'))
      : [el('div', 'document-options-empty', '请先在设置中配置')]));
  }

  function syncImportRecoveryProvider() {
    const container = byId(RECOVERY_SELECT);
    if (!container) return;
    const job = global.MEFinder.importJobs.snapshot().find(
      j => j && j.status === 'error' && j.type === 'pdf' && j.failureStage !== 'index' && j.retryProviderId
    );
    const panel = byId('import-recovery-panel');
    const preferFailed = !!(panel && !panel.hidden && container.dataset.userSelected !== 'true');
    syncProviderSelect(
      RECOVERY_SELECT, configuredVisionProviders(),
      job?.retryProviderId || parserStore.visionConfig.default_provider_id || '',
      preferFailed, renderImportRecoveryProviderOptions
    );
  }

  function renderImportVisionProviderOptions() {
    const menu = byId('import-vision-provider-options'), container = byId(VISION_SELECT);
    if (!menu || !container) return;
    const providers = configuredVisionProviders(), current = container.dataset.value || '';
    const q = importQuery.trim().toLowerCase();
    const filtered = q ? providers.filter(p =>
      [p.name, p.model, p.api_base, visionHostLabel(p.api_base)].some(v => String(v || '').toLowerCase().includes(q))
    ) : providers;
    let searchWrap = null;
    if (providers.length > 8) {
      const icon = svgEl(['m13 13 4 4']);
      icon.setAttribute('stroke-width', '1.7');
      icon.removeAttribute('stroke-linejoin');
      icon.insertBefore(svgTag('circle', {cx: '8.5', cy: '8.5', r: '5.5'}), icon.firstChild);
      searchWrap = el('div', 'import-vision-search-wrap', null, null, icon,
        el('input', 'import-vision-search', null, {
          id: 'import-vision-provider-filter', type: 'search', autocomplete: 'off',
          placeholder: '搜索 API、模型或 endpoint…', value: importQuery,
          data: {actionInput: 'filterImportVisionProviders', actionKeydown: 'importVisionSearchKeydown'},
          attrs: {'aria-label': '搜索 API 或模型'}
        }));
    }
    const emptyMsg = !providers.length ? '请先在设置中配置' : (!filtered.length ? '没有匹配的 API 或模型' : '');
    const list = el('div', 'import-vision-option-list', null, {
      id: 'import-vision-provider-list', attrs: {role: 'listbox', 'aria-label': '已配置的 API 与模型'}
    },
      emptyMsg && el('div', 'document-options-empty', emptyMsg),
      ...filtered.map(p => providerOptionNode(p, p.id === current, 'selectImportVisionProvider', 'importVisionOptionKeydown')));
    menu.replaceChildren(...(searchWrap ? [searchWrap, list] : [list]));
    positionImportVisionMenu();
  }

  function syncImportVisionProviders() {
    const container = byId(VISION_SELECT);
    if (!container || !byId('import-vision-provider-options')) return;
    const providers = configuredVisionProviders();
    const configLink = byId('vision-parse-config-link');
    container.hidden = providers.length === 0;
    if (configLink) configLink.hidden = providers.length > 0;
    syncProviderSelect(
      VISION_SELECT, providers, parserStore.visionConfig.default_provider_id || '',
      false, renderImportVisionProviderOptions
    );
    syncImportRecoveryProvider();
  }

  function toggleImportRecoveryProvider(event) {
    toggleAppSelect(event, RECOVERY_SELECT);
    renderImportRecoveryProviderOptions();
  }

  async function toggleImportVisionProvider(event) {
    await toggleAppSelect(event, VISION_SELECT);
    if (!byId(VISION_SELECT)?.classList.contains('is-open')) return;
    importQuery = '';
    renderImportVisionProviderOptions();
    requestAnimationFrame(() => {
      positionImportVisionMenu();
      if (configuredVisionProviders().length > 8) byId('import-vision-provider-filter')?.focus();
    });
  }

  function filterImportVisionProviders(value) {
    importQuery = String(value || '');
    renderImportVisionProviderOptions();
    const input = byId('import-vision-provider-filter');
    if (input) { input.focus(); input.setSelectionRange(input.value.length, input.value.length); }
  }

  function focusImportOption(index) {
    const options = visibleImportOptions();
    if (!options.length) return;
    const target = options[wrapIndex(index, 0, options.length)];
    target.focus();
    target.scrollIntoView({block: 'nearest'});
  }

  function closeImportMenu(event) {
    event.preventDefault();
    event.stopPropagation();
    closeAppSelects();
    document.querySelector('#import-vision-provider .app-select-trigger')?.focus();
  }

  async function importVisionTriggerKeydown(event) {
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    event.preventDefault();
    event.stopPropagation();
    if (!byId(VISION_SELECT)?.classList.contains('is-open')) await toggleImportVisionProvider(event);
    if (configuredVisionProviders().length > 8) return;
    const options = visibleImportOptions(), sel = options.findIndex(o => o.classList.contains('is-selected'));
    focusImportOption(event.key === 'ArrowUp' ? (sel >= 0 ? sel : options.length) - 1 : (sel >= 0 ? sel : 0));
  }

  function importVisionSearchKeydown(event) {
    if (event.key === 'Escape') return closeImportMenu(event);
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      focusImportOption(event.key === 'ArrowDown' ? 0 : visibleImportOptions().length - 1);
    }
  }

  function importVisionOptionKeydown(event) {
    if (event.key === 'Escape') return closeImportMenu(event);
    const options = visibleImportOptions(), i = options.indexOf(event.currentTarget);
    const next = {ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: options.length - 1}[event.key];
    if (next !== undefined) { event.preventDefault(); focusImportOption(next); }
  }

  function positionImportVisionMenu() {
    const container = byId(VISION_SELECT), menu = byId('import-vision-provider-options');
    const trigger = container?.querySelector('.app-select-trigger');
    if (!container || !menu || !trigger || !container.classList.contains('is-open')) return;
    const rect = trigger.getBoundingClientRect();
    const vw = window.innerWidth, vh = window.innerHeight, m = 12, gap = 7, maxW = vw - m * 2;
    const w = Math.min(720, Math.max(rect.width, Math.min(440, maxW)), maxW);
    const h = Math.min(menu.scrollHeight, 360, vh - m * 2);
    const below = vh - rect.bottom - gap - m, above = rect.top - gap - m, up = below < h && above > below;
    const top = up ? Math.max(m, rect.top - gap - h) : Math.min(rect.bottom + gap, vh - m - h);
    Object.assign(menu.style, {
      width: Math.max(0, w) + 'px',
      left: Math.max(m, Math.min(rect.left, vw - m - w)) + 'px',
      top: Math.max(m, top) + 'px'
    });
    menu.dataset.placement = up ? 'top' : 'bottom';
  }

  /* ── 状态与配置读写 ── */
  const providerSig = p => JSON.stringify([p.api_base, p.model, p.text_model, p.has_api_key, p.configured, p.text_configured]);
  const findProviderBtn = (id, action) =>
    Array.from(document.querySelectorAll(`#vision-provider-list [data-action="${action}"]`)).find(b => b.dataset.providerId === id);

  function visionProviderStatus(p) {
    if (!p.enabled) return {label: '已停用', tone: ''};
    if (p.managed && !p.api_base) return {label: '待接入', tone: ' is-warning'};
    if (p.managed && ((p.model && !p.configured) || (p.text_model && !p.text_configured))) {
      return {label: p.configured || p.text_configured ? '部分模型不可用' : '模型不可用', tone: ' is-warning'};
    }
    if (!p.configured && !p.text_configured) return {label: '待配置', tone: ' is-warning'};
    const res = parserStore.visionTestResults[p.id];
    if (!res || res.sig !== providerSig(p)) return {label: '连接未检测', tone: ''};
    return res.ok ? {label: '已连通', tone: ' is-ready'} : {label: '连接失败', tone: ' is-warning'};
  }

  async function saveVisionConfiguration(payload) {
    writePending = true;
    writeRevision += 1;
    try {
      const data = await MEFinderApi.postJSON('/api/vision-providers', payload);
      parserStore.visionConfig = data;
      parserStore.visionConfigLoaded = true;
      parserStore.visionConfigError = false;
      const id = payload.provider?.id || payload.provider_id;
      const tested = parserStore.visionTestResults[id], current = data.providers.find(p => p.id === id);
      if (tested && (!current || payload.provider?.api_key || tested.sig !== providerSig(current))) {
        delete parserStore.visionTestResults[id];
      }
      await global.MEFinder.textTranslation.load();
      await global.MEFinder.parserRuntime.loadGeneralModelConfig();
    } finally {
      writePending = false;
      // 写入失败时，此前被 writeRevision 作废的读取不能再结束读取状态。
      // 重新读取已保存配置，保留编辑器中的草稿和失败提示。
      if (readRevision > 0 && parserStore.visionConfigLoaded === false &&
          parserStore.visionConfigError === false) void loadVisionProviders();
    }
  }

  function syncTranslationBadge() {
    const translation = global.MEFinder.textTranslation;
    const selected = translation?.currentProvider();
    document.querySelectorAll('#vision-provider-list [data-translation-provider]').forEach(chip => {
      const current = chip.dataset.translationProvider === selected;
      chip.classList.toggle('is-current', current);
      chip.querySelector('[data-current-label]').hidden = !current;
    });
    const binding = translation?.binding?.();
    const options = document.querySelectorAll('#vision-provider-list [data-action="setDefaultTranslationProvider"]');
    for (const button of options) {
      button.hidden = !binding || (binding.mode === 'bound' && (
        (binding.configured && binding.id === button.dataset.providerId) || (options.length === 1 && !binding.id)
      ));
    }
    const current = byId('api-translation-current');
    if (current) {
      const provider = selected ? findProvider(selected) : null;
      current.textContent = provider
        ? '当前：' + provider.name + (provider.text_model ? ' · ' + provider.text_model : '')
        : '';
    }
  }

  async function setDefaultTranslationProvider(button) {
    if (writePending || button.disabled) return;
    const p = findProvider(button.dataset.providerId);
    if (!p?.enabled || !p.text_configured) return;
    button.disabled = true;
    try {
      await global.MEFinder.textTranslation.setDefaultProvider(p.id);
      if (button.hidden) focusQuiet(findProviderBtn(p.id, 'editVisionProvider'));
      showToast('已将「' + p.name + '」设为默认翻译接口', 'success');
    } catch (err) {
      showToast('默认翻译接口保存失败：' + err.message, 'danger');
    } finally {
      button.disabled = false;
    }
  }

  /* ── 设置页列表渲染与加载 ── */
  function renderProviderRow(p, card, editingId) {
    const conn = visionProviderStatus(p), editing = !card.hidden && editingId === p.id;
    const host = stripScheme(p.api_base);
    const meta = p.managed ? (host ? 'Magpie 本机接入' : 'Magpie 本机接入（当前未连接）') : (p.has_api_key ? '已保存密钥' : '');
    const uses = [[p.model, ROLE_LABELS.vision], [p.text_model, ROLE_LABELS.translation]].filter(([m]) => m)
      .map(([m, role]) => {
        const translation = role === ROLE_LABELS.translation;
        return el('span', 'settings-provider-use', null,
          translation ? {data: {translationProvider: p.id}} : null,
          el('span', 'settings-use-label', role),
          el('code', 'settings-mono', m),
          translation && el('em', 'settings-current', '当前', {hidden: true, data: {currentLabel: ''}}));
      });
    const toggle = el('label', 'ui-switch', null, {title: p.enabled ? '停用这个接口' : '启用这个接口'},
      el('input', '', null, {type: 'checkbox', checked: !!p.enabled, data: {actionChange: 'quickToggleVisionProvider', providerId: p.id}, attrs: {role: 'switch'}}),
      el('span', 'ui-switch-track', null, {attrs: {'aria-hidden': 'true'}}),
      el('span', 'visually-hidden', `${p.enabled ? '停用' : '启用'} ${p.name}`));
    const actions = el('span', 'settings-row-actions', null, null, ...[
      ['检测', 'testVisionProvider', 'action-btn quiet'],
      ['编辑', 'editVisionProvider', 'action-btn quiet'],
      ['删除', 'deleteVisionProvider', 'action-btn quiet']
    ].map(([text, action, cls]) => {
      const isEdit = action === 'editVisionProvider';
      return el('button', cls, isEdit && editing ? '收起' : text, {
        type: 'button', data: {action, providerId: p.id},
        attrs: {'aria-label': text + p.name, 'aria-controls': isEdit ? card.id : null, 'aria-expanded': isEdit ? editing : null}
      });
    }));
    return el('div', 'settings-choice-row settings-provider-row' + (p.enabled ? '' : ' is-paused'), null, {data: {providerId: p.id}},
      el('span', 'settings-choice-copy settings-provider-copy', null, null,
        el('span', 'settings-provider-identity', null, null,
          visionAvatarNode(p, 'settings-provider-avatar'),
          el('span', 'settings-provider-text', null, null,
            el('span', 'settings-provider-name', null, null,
              el('strong', '', p.name),
              el('span', 'settings-provider-status', null, null,
                el('i', 'settings-status-dot' + conn.tone, null, {attrs: {'aria-hidden': 'true'}}),
                conn.label)),
            host && el('small', 'settings-provider-address', null, null,
              el('code', 'settings-mono', host),
              meta && el('span', 'settings-provider-meta', '· ' + meta)),
            uses.length && el('small', 'settings-provider-uses', null, null,
              ...uses,
              p.enabled && p.text_configured && el('button', 'action-btn quiet vision-default-translation',
                '设为默认翻译', {type: 'button', hidden: true, data: {action: 'setDefaultTranslationProvider', providerId: p.id}}))))),
      el('span', 'settings-provider-control', null, null,
        actions,
        el('span', 'settings-provider-toggle', null, null,
          toggle,
          el('span', 'settings-switch-text', p.enabled ? '开启' : '关闭'))),
      editing && card);
  }

  function renderVisionProviders() {
    const list = byId('vision-provider-list'), count = byId('vision-provider-count');
    const status = byId('vision-config-status'), autoFallback = byId('vision-auto-fallback');
    const summary = byId('vision-fallback-summary');
    const ready = configuredVisionProviders(), fallback = ready[0] || null, providers = allProviders();
    const readyText = providers.filter(p => p.enabled && p.text_configured).length;
    if (count) {
      count.className = 'settings-subhead-meta' + (ready.length || readyText ? ' is-ready' : '');
      count.textContent = `${providers.length} 个接口`;
    }
    if (status) { status.className = 'settings-subhead-meta'; status.textContent = ''; }
    if (list) {
      const card = byId('vision-editor-card');
      const prevFocus = card.contains(document.activeElement) ? document.activeElement : null;
      const editingId = byId('vision-provider-id').value;
      if (list.contains(card)) list.after(card);
      if (!providers.length) {
        const icon = svgEl(['M12 3 3 7.5 12 12l9-4.5L12 3z', 'M3 12l9 4.5 9-4.5', 'M3 16.5 12 21l9-4.5'], null, '0 0 24 24');
        icon.setAttribute('stroke-width', '1.5');
        list.replaceChildren(el('div', 'vision-provider-empty', null, null, icon,
          el('strong', null, '尚未添加自定义 API'),
          el('span', null, 'MinerU 会继续作为默认解析服务；点右上角「添加接口」可统一配置视觉解析与文本翻译')));
      } else {
        list.replaceChildren(...providers.map(p => renderProviderRow(p, card, editingId)));
      }
      syncTranslationBadge();
      global.MEFinder.textTranslation?.renderCurrentProvider?.();
      if (prevFocus && prevFocus !== document.activeElement) focusQuiet(prevFocus);
    }
    if (autoFallback) {
      autoFallback.checked = !!parserStore.visionConfig.auto_fallback_from_mineru;
      autoFallback.disabled = !fallback;
      autoFallback.closest('.settings-fallback-row')?.classList.toggle('is-disabled', !fallback);
      const state = byId('vision-fallback-state');
      if (state) state.textContent = autoFallback.checked ? '开启' : '关闭';
    }
    if (summary) {
      summary.textContent = !fallback ? '先在下方为 PDF 视觉解析选择一个模型'
        : parserStore.visionConfig.auto_fallback_from_mineru ? '切换顺序：' + ready.map(p => p.name).join(' → ')
        : '仅在已启用「PDF 视觉解析」的接口间依次切换';
    }
    global.MEFinder.updateApiSettingsStatus?.();
    syncImportVisionProviders();
    global.MEFinder.imports.renderQueue();
  }

  async function loadVisionProviders() {
    if (writePending) return;
    const rev = writeRevision, read = ++readRevision, status = byId('vision-config-status');
    parserStore.visionConfigLoaded = false;
    parserStore.visionConfigError = false;
    if (status) { status.className = 'settings-subhead-meta'; status.textContent = '读取中…'; }
    global.MEFinder.updateApiSettingsStatus?.();
    try {
      const data = await MEFinderApi.getJSON('/api/vision-providers');
      if (rev !== writeRevision || read !== readRevision) return;
      parserStore.visionConfig = data;
      parserStore.visionConfigLoaded = true;
      parserStore.visionConfigError = false;
      renderVisionProviders();
      await global.MEFinder.parserRuntime.loadGeneralModelConfig();
    } catch (e) {
      if (rev !== writeRevision || read !== readRevision) return;
      parserStore.visionConfigLoaded = false;
      parserStore.visionConfigError = true;
      if (status) { status.className = 'settings-subhead-meta is-warning'; status.textContent = '读取失败'; }
      global.MEFinder.updateApiSettingsStatus?.();
      syncImportVisionProviders();
      showToast('读取自定义 API 配置失败：' + e.message);
    }
  }

  /* ── 行内编辑卡 ── */
  function updateVisionEditorHead() {
    const title = byId('vision-editor-title'), avatar = byId('vision-editor-avatar');
    if (!title) return;
    const editing = !!valOf('vision-provider-id'), name = valOf('vision-provider-name'), base = valOf('vision-api-base');
    title.textContent = editing ? `编辑「${name}」` : '添加接口';
    if (!avatar) return;
    if (!name && !base) {
      avatar.classList.remove('has-brand', 'has-icon');
      avatar.style.background = '';
      avatar.replaceChildren(svgEl(['M10 4.5v11M4.5 10h11']));
    } else {
      avatar.classList.add('has-brand');
      applyAvatar(avatar, {name, api_base: base}, null);
    }
  }

  function autoFillVisionName() {
    const input = byId('vision-provider-name');
    if (!input) return;
    const cur = input.value.trim();
    if (!cur || cur === visionNameAutoValue) {
      visionNameAutoValue = visionBrandFromBase(valOf('vision-api-base'))?.name || '';
      input.value = visionNameAutoValue;
    }
    updateVisionEditorHead();
  }

  function populateProviderForm(p) {
    rolePickers.forEach(pk => pk.reset(''));
    closeVisionBasePop();
    const key = byId('vision-api-key'), keyToggle = byId('vision-key-toggle'), managed = !!p?.managed;
    key.type = 'password';
    key.placeholder = p?.has_api_key ? '地址不变时留空沿用原 Key' : '输入 API Key';
    keyToggle.classList.remove('is-visible');
    keyToggle.setAttribute('aria-label', '显示');
    for (const [id, v] of [
      ['vision-provider-id', p?.id], ['vision-provider-name', p?.name], ['vision-api-base', p?.api_base],
      ['vision-model', p?.model], ['vision-text-model', p?.text_model], ['vision-api-key', '']
    ]) { const node = byId(id); if (node) node.value = v || ''; }
    visionNameAutoValue = '';
    byId('vision-managed').hidden = !managed;
    key.closest('.settings-field').hidden = managed;
    byId('vision-api-base').readOnly = managed;
    byId('vision-base-toggle').hidden = managed;
    const hint = byId('vision-save-hint');
    if (hint) hint.textContent = '';
    updateVisionEditorHead();
  }

  function placeVisionEditor(trigger) {
    const card = byId('vision-editor-card');
    document.querySelectorAll('[aria-controls="vision-editor-card"]').forEach(btn => {
      const open = btn === trigger;
      btn.setAttribute('aria-expanded', String(open));
      if (btn.dataset.action === 'editVisionProvider') btn.textContent = open ? '收起' : '编辑';
    });
    if (trigger?.dataset.providerId) trigger.closest('.settings-provider-row').appendChild(card);
    else { const list = byId('vision-provider-list'); if (trigger) list.before(card); else list.after(card); }
    card.hidden = !trigger;
  }

  function closeVisionProviderEditor(restoreFocus) {
    const trigger = findProviderBtn(byId('vision-provider-id').value, 'editVisionProvider') || byId('vision-add-provider');
    placeVisionEditor(null);
    populateProviderForm(null);
    if (restoreFocus) focusQuiet(trigger);
  }

  function startAddVisionProvider() {
    if (writePending) return;
    setSettingsSection('api-settings', true);
    populateProviderForm(null);
    placeVisionEditor(byId('vision-add-provider'));
    byId('vision-api-base').focus();
  }

  function editVisionProvider(trigger) {
    const p = findProvider(trigger.dataset.providerId);
    if (!p || writePending) return;
    const card = byId('vision-editor-card');
    if (card && !card.hidden && byId('vision-provider-id').value === p.id) return closeVisionProviderEditor(true);
    populateProviderForm(p);
    placeVisionEditor(trigger);
    byId('vision-api-base').focus();
  }

  /* ── 增删改查 & 测连 & 自动回退 ── */
  async function quickToggleVisionProvider(toggle) {
    const p = findProvider(toggle.dataset.providerId);
    if (!p) return;
    if (writePending) { toggle.checked = !!p.enabled; return; }
    const enabled = toggle.checked;
    toggle.disabled = true;
    try {
      await saveVisionConfiguration({action: 'save_provider', provider: {id: p.id, name: p.name, api_base: p.api_base, model: p.model, enabled}});
      renderVisionProviders();
      showToast(p.name + (enabled ? ' 已启用' : ' 已停用'));
    } catch (e) {
      toggle.checked = !!p.enabled;
      showToast('切换失败：' + e.message, 'danger');
    } finally {
      toggle.disabled = false;
    }
  }

  async function saveVisionProvider() {
    if (writePending) return;
    const hint = byId('vision-save-hint'), managed = byId('vision-api-base').readOnly;
    const providerId = valOf('vision-provider-id'), existing = providerId ? findProvider(providerId) : undefined;
    const provider = {
      id: providerId, name: valOf('vision-provider-name'),
      api_base: valOf('vision-api-base'), model: valOf('vision-model'),
      api_key: valOf('vision-api-key'), enabled: existing ? !!existing.enabled : true,
      text_model: valOf('vision-text-model')
    };
    const fail = (msg, id) => { showToast(msg); if (id) byId(id).focus(); };
    if (!managed && !provider.api_base) return fail('请先填写 API 地址', 'vision-api-base');
    if (!managed && !visionDraftHasUsableKey(provider)) return fail('请填写 API Key', 'vision-api-key');
    if (!provider.model && !provider.text_model) return fail('请至少为一种用途填写模型', 'vision-model');
    if (!provider.name || provider.name === visionNameAutoValue) {
      provider.name = visionBrandFromBase(provider.api_base)?.name || visionHostLabel(provider.api_base) || '自定义接口';
      byId('vision-provider-name').value = provider.name;
    }
    const card = byId('vision-editor-card'), prevFocus = document.activeElement;
    card.inert = true;
    hint.textContent = '正在保存…';
    try {
      await saveVisionConfiguration({action: 'save_provider', provider});
      closeVisionProviderEditor(false);
      renderVisionProviders();
      focusQuiet(findProviderBtn(provider.id, 'editVisionProvider') || byId('vision-add-provider'));
      showToast('自定义 API 已保存');
    } catch (e) {
      hint.textContent = '保存失败：' + e.message;
    } finally {
      card.inert = false;
      if (!card.hidden && document.activeElement === document.body && card.contains(prevFocus)) focusQuiet(prevFocus);
    }
  }

  async function deleteVisionProvider(button) {
    if (writePending || button.getAttribute('aria-disabled') === 'true') return;
    const id = button.dataset.providerId, p = findProvider(id);
    if (!p) return;
    let message = p.managed ? '将移除此接口的本地用途绑定' : '将移除此接口及本机保存的 API Key';
    button.setAttribute('aria-disabled', 'true');
    try {
      const [tr, gen] = await Promise.all([MEFinderApi.getJSON('/api/text-translation'), MEFinderApi.getJSON('/api/general-model')]);
      const uses = [tr.mode !== 'custom' && tr.provider_id === id && '文本翻译', gen.selected_provider_id === id && '通用本地模型'].filter(Boolean);
      if (uses.length) message += `。${uses.join('、')}已绑定此接口，删除后需重新选择`;
    } catch (err) {
      button.removeAttribute('aria-disabled');
      return showToast('未能核对接口用途，未删除：' + err.message, 'danger');
    }
    focusQuiet(button);
    if (!await showAppConfirm(message, {title: `删除「${p.name}」？`, confirmText: '删除', tone: 'danger', focusCancel: true, compact: true}) || writePending) {
      return button.removeAttribute('aria-disabled');
    }
    button.textContent = '删除中…';
    try {
      await saveVisionConfiguration({action: 'delete_provider', provider_id: id});
      const restore = document.activeElement === button;
      if (byId('vision-provider-id').value === id) closeVisionProviderEditor(false);
      renderVisionProviders();
      if (restore) focusQuiet(document.querySelector('#vision-provider-list [data-action="deleteVisionProvider"]') || byId('vision-add-provider'));
      showToast(`已删除「${p.name}」`, 'success');
    } catch (e) {
      showToast('删除接口失败：' + e.message, 'danger');
    } finally {
      button.removeAttribute('aria-disabled');
      button.textContent = '删除';
    }
  }

  async function testVisionProvider(providerId) {
    const p = findProvider(providerId);
    if (!p) return;
    if (!p.enabled || (!p.configured && !p.text_configured)) return showToast('请先启用接口并绑定可用模型');
    const probes = [p.model && '视觉测试图', p.text_model && '翻译测试句'].filter(Boolean).join('和');
    if (!await showAppConfirm(`向「${p.name}」发送固定${probes}，验证当前绑定是否可用`, {title: '检测接口？', confirmText: '检测'})) return;
    const rev = writeRevision;
    showToast(`正在测试 ${p.name}…`);
    try {
      const resp = await MEFinderApi.fetch('/api/vision-providers/test', jsonPost({provider_id: providerId}));
      const data = await resp.json();
      if (rev !== writeRevision) return;
      const checks = Object.entries(data.checks || {}), roleName = r => r === 'vision' ? ROLE_LABELS.vision : ROLE_LABELS.translation;
      if (!resp.ok || !data.ok) {
        throw new Error(checks.map(([r, c]) => roleName(r) + (c.ok ? '成功' : '失败：' + c.error)).join('；') || data.error || '测试失败');
      }
      parserStore.visionTestResults[p.id] = {sig: providerSig(p), ok: true};
      renderVisionProviders();
      showToast(`${p.name} ${checks.map(([r]) => roleName(r)).join('、')}连接成功 · ${data.latency_ms} ms`);
    } catch (e) {
      if (rev !== writeRevision) return;
      parserStore.visionTestResults[p.id] = {sig: providerSig(p), ok: false};
      renderVisionProviders();
      showToast(`${p.name} 连接失败：${e.message}`);
    }
  }

  async function setVisionAutoFallback(enabled) {
    const toggle = byId('vision-auto-fallback'), providers = configuredVisionProviders();
    const provider = providers[0] || null, previous = !!parserStore.visionConfig.auto_fallback_from_mineru;
    if (writePending) { toggle.checked = previous; return; }
    if (enabled && !provider) { if (toggle) toggle.checked = false; return showToast('请先启用一个可用于 PDF 视觉解析的接口'); }
    if (toggle) toggle.disabled = true;
    try {
      await saveVisionConfiguration({action: 'save_policy', auto_fallback_from_mineru: !!enabled});
      renderVisionProviders();
      showToast(enabled ? '已开启；MinerU 失败后将自动改用 ' + provider.name : '已关闭 MinerU 失败后自动切换');
    } catch (e) {
      if (toggle) { toggle.checked = previous; toggle.disabled = !providers.length; }
      showToast('保存自动切换设置失败：' + e.message);
    }
  }

  /* ── 模块导出与事件登记 ── */
  const visionProvidersAPI = {
    initGatewayPresets() {
      gatewayRules = Array.from(byId('local-gateway-presets').content.querySelectorAll('button'), opt => ({
        base: opt.dataset.value, name: opt.textContent.trim(),
        icon: opt.textContent.includes('Magpie') ? 'magpie.png' : '', gateway: true
      }));
      document.querySelectorAll('[data-model-role]').forEach(f => rolePickers.push(bindRoleModelPicker(f)));
    },
    load: loadVisionProviders, render: renderVisionProviders, syncTranslationBadge,
    brandIconForId: brandIconInfo, configured: configuredVisionProviders,
    selectedRecoveryProviderId: () => byId(RECOVERY_SELECT)?.dataset.value || '',
    syncRecoveryProvider: syncImportRecoveryProvider, positionImportMenu: positionImportVisionMenu,
    handleBaseInput() { autoFillVisionName(); Object.assign(basePop, {active: -1, showAll: false}); openVisionBasePop(); },
    invalidateModels: invalidateVisionModels, openBasePopup: openVisionBasePop,
    closeBasePopup: closeVisionBasePop, baseKeydown: visionBaseKeydown,
    pickBase: pickVisionBase, updateEditorHead: updateVisionEditorHead
  };
  global.MEFinder = global.MEFinder || {};
  global.MEFinder.visionProviders = visionProvidersAPI;

  MEFinderActions.registerInline('selectImportRecoveryProvider', (e, t) => selectProviderDropdown(e, RECOVERY_SELECT, t.dataset.value, true));
  MEFinderActions.registerInline('selectImportVisionProvider', (e, t) => selectProviderDropdown(e, VISION_SELECT, t.dataset.value, false));
  MEFinderActions.registerInline('importVisionSearchKeydown', e => importVisionSearchKeydown(e));
  MEFinderActions.registerInline('importVisionOptionKeydown', e => importVisionOptionKeydown(e));
  MEFinderActions.register('filterImportVisionProviders', (e, t) => filterImportVisionProviders(t.value));
  MEFinderActions.register('quickToggleVisionProvider', (e, t) => quickToggleVisionProvider(t));
  MEFinderActions.register('testVisionProvider', (e, t) => testVisionProvider(t.dataset.providerId));
  MEFinderActions.register('editVisionProvider', (e, t) => editVisionProvider(t));
  MEFinderActions.register('deleteVisionProvider', (e, t) => deleteVisionProvider(t));
  MEFinderActions.register('setDefaultTranslationProvider', (e, t) => setDefaultTranslationProvider(t));
  MEFinderActions.register('closeVisionProviderEditor', () => { if (!writePending) closeVisionProviderEditor(true); });

  global.toggleVisionBaseList = toggleVisionBaseList;
  global.toggleImportRecoveryProvider = toggleImportRecoveryProvider;
  global.toggleImportVisionProvider = toggleImportVisionProvider;
  global.importVisionTriggerKeydown = importVisionTriggerKeydown;
  global.startAddVisionProvider = startAddVisionProvider;
  global.saveVisionProvider = saveVisionProvider;
  global.setVisionAutoFallback = setVisionAutoFallback;

  const editorCard = typeof document !== 'undefined' && byId('vision-editor-card');
  if (editorCard) {
    editorCard.addEventListener('keydown', e => {
      if (e.defaultPrevented || e.isComposing) return;
      if (e.key === 'Escape') { e.stopPropagation(); if (!writePending) closeVisionProviderEditor(true); }
      else if (e.key === 'Enter' && e.target.matches('.settings-input')) { e.preventDefault(); saveVisionProvider(); }
    });
  }

  if (typeof module !== 'undefined' && module.exports) {
    Object.assign(module.exports, {hideVisionPop, revealVisionPop, setVisionNameAutoValue: v => { visionNameAutoValue = v; }});
  }
}(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this)));
