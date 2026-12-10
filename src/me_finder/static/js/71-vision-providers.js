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
  const MONO_DARK = {'openai.svg': 'a2-mono-dark', 'grok.svg': 'a2-mono-dark', 'groq.svg': 'a2-mono-dark', 'mineru.svg': 'a2-mono-dark'};
  const AVATAR_CLS = {...MONO_DARK, 'magpie.png': 'a2-magpie'};
  const BADGE_CLS = {...MONO_DARK, 'kimi-color.svg': 'a2-kimi', 'openrouter-color.svg': 'a2-openrouter'};
  const ROLE_LABELS = {vision: '视觉解析', translation: '文本翻译'};
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const basePop = {open: false, active: -1, flat: [], showAll: false};
  const rolePickers = [];
  let gatewayRules = [], importQuery = '', writePending = false, writeRevision = 0, readRevision = 0, visionNameAutoValue = '';
  let activeModalCancel = null;
  let activeModalBack = null;
  let activeModalEnter = null;
  let activeModalRestoreFocus = null;
  let activePopoverClose = null;
  let activeProviderSave = null;
  let activeChainSerial = 0;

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
    const brand = provider.managed
      ? {name: provider.name || 'Magpie', icon: 'magpie.png'}
      : visionBrandFromBase(provider.api_base);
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

  function isLoopbackBase(apiBase) {
    try { return ['localhost', '127.0.0.1', '[::1]'].includes(new URL(apiBase).hostname); } catch { return false; }
  }

  function defaultVisionProviderName(apiBase, currentName, autoNameValue) {
    const clean = String(currentName || '').trim();
    if (clean && clean !== autoNameValue) return clean;
    return visionBrandFromBase(apiBase)?.name || visionHostLabel(apiBase) || '自定义接口';
  }

  function brandAvatarNode(provider, small = false) {
    if (provider && provider.isMineru) {
      return el('span', small ? 'mini-brand' : 'brand-avatar', null, null, brandImg('mineru.svg', 'a2-mono-dark'));
    }
    const managed = !!(provider && provider.managed);
    const brand = managed
      ? {name: provider.name || 'Magpie', icon: 'magpie.png', iconBg: ''}
      : visionBrandFromBase(provider?.api_base || '');
    if (small) {
      if (brand?.icon) {
        const extra = BADGE_CLS[brand.icon] ? ' ' + BADGE_CLS[brand.icon] : '';
        return el('span', 'mini-brand' + extra, null, null, brandImg(brand.icon, BADGE_CLS[brand.icon] || ''));
      }
      const ch = ((provider?.name || brand?.name || '?').trim()[0] || '?').toUpperCase();
      return el('span', 'mini-brand', ch, {style: `background:${brand?.color || colorOf(ch)};color:var(--accent-contrast);font-size:10px;font-weight:700`});
    }
    if (brand?.icon) {
      const darkPlate = brand.iconBg ? ' is-dark-plate' : '';
      return el('span', 'brand-avatar' + darkPlate, null, brand.iconBg ? {style: `background:${brand.iconBg}`} : null,
        brandImg(brand.icon, AVATAR_CLS[brand.icon] || ''));
    }
    const name = (provider?.name || brand?.name || '').trim();
    const ch = (name[0] || '?').toUpperCase();
    return el('span', 'brand-avatar', ch, {style: `background:${brand?.color || colorOf(name || '?')};color:var(--accent-contrast)`});
  }

  function statusPillNode(label, tone = '') {
    return el('span', 'status-pill' + (tone ? ' ' + tone : ''), null, null,
      el('span', 'status-dot', null, {attrs: {'aria-hidden': 'true'}}),
      label);
  }

  function eyeToggleButton(inputId, btnId) {
    const eyeOn = svgEl([
      'M1.5 10s3.2-5 8.5-5 8.5 5 8.5 5-3.2 5-8.5 5-8.5-5-8.5-5Z',
      'M10 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z'
    ], 'icon-eye');
    const eyeOff = svgEl([
      'm3 3 14 14',
      'M8.5 5.2A8.8 8.8 0 0 1 10 5c5.3 0 8.5 5 8.5 5a14.4 14.4 0 0 1-3 3.4',
      'M6.2 6.5C3.5 8 1.5 10 1.5 10s3.2 5 8.5 5c1.5 0 2.9-.3 4-.9'
    ], 'icon-eye-off');
    const btn = el('button', 'action-btn sm settings-secret-toggle', null, {
      id: btnId, type: 'button', attrs: {'aria-label': '显示'}
    }, eyeOn, eyeOff);
    btn.addEventListener('click', () => {
      const inp = byId(inputId);
      if (!inp) return;
      const visible = inp.type === 'text';
      inp.type = visible ? 'password' : 'text';
      btn.classList.toggle('is-visible', !visible);
      btn.setAttribute('aria-label', visible ? '显示' : '隐藏');
    });
    return btn;
  }

  /* ── Shared Modal Host (#api-config-modal) & Radio Pick-List ── */
  function openSheetModal(options) {
    const modal = byId('api-config-modal');
    if (!modal) return null;
    const wasHidden = modal.hidden !== false;
    if (wasHidden) {
      activeModalRestoreFocus = options.restoreFocus !== undefined ? options.restoreFocus : document.activeElement;
      modal.classList.add('is-entering');
    } else {
      modal.classList.remove('is-entering');
    }
    activeModalCancel = options.onClose || null;
    activeModalBack = options.onBack || null;
    activeModalEnter = options.onEnter || null;
    activePopoverClose = options.closePopovers || null;

    const titleId = options.titleId || 'api-modal-title';
    const backBtn = options.onBack
      ? el('button', 'sheet-back-btn', null, {id: 'p-ed-back', type: 'button', attrs: {'aria-label': '返回上一步'}},
          svgEl(['m12 5-5 5 5 5', 'M7 10h8']))
      : null;
    if (backBtn) backBtn.addEventListener('click', () => { if (!writePending) options.onBack(); });

    const closeBtn = el('button', 'sheet-close', null, {type: 'button', attrs: {'aria-label': '关闭'}},
      svgEl(['m5 5 10 10', 'M15 5 5 15']));
    closeBtn.addEventListener('click', () => { if (!writePending && options.onClose) options.onClose(); });

    const titleRow = el('div', 'sheet-head-title-row', null, null,
      el('strong', '', options.title || '', {id: titleId}),
      options.badge && el('span', options.badge.cls || 'tier-badge', options.badge.text));

    const headCopy = el('div', 'entity-copy', null, null,
      titleRow,
      options.subtitle && el('div', 'entity-meta-line', options.subtitle));

    const head = el('div', 'sheet-head', null, null,
      el('div', 'sheet-head-id', null, null, backBtn, options.avatar, headCopy),
      closeBtn);

    const body = el('div', 'sheet-body', null, null, ...(options.bodyNodes || []).filter(Boolean));
    const hasFooter = (options.footerLeft && options.footerLeft.length) || (options.footerRight && options.footerRight.length);
    const footer = hasFooter
      ? el('div', 'sheet-footer', null, null,
          el('div', 'sheet-footer-left', null, null, ...(options.footerLeft || []).filter(Boolean)),
          el('div', 'sheet-footer-right', null, null, ...(options.footerRight || []).filter(Boolean)))
      : null;

    const box = el('div', 'sheet-box' + (options.compact ? ' is-compact' : ''), null, {
      attrs: {role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': titleId}
    }, head, body, footer);

    modal.replaceChildren(box);
    modal.hidden = false;
    if (options.initialFocus) setTimeout(() => focusQuiet(options.initialFocus), 0);
    return box;
  }

  function closeSheetModal(options = {}) {
    activeChainSerial += 1;
    const modal = byId('api-config-modal');
    if (modal) {
      modal.hidden = true;
      modal.classList.remove('is-entering');
      modal.replaceChildren();
    }
    const target = activeModalRestoreFocus;
    activeModalCancel = null;
    activeModalBack = null;
    activeModalEnter = null;
    activeModalRestoreFocus = null;
    activePopoverClose = null;
    activeProviderSave = null;
    if (options.restoreFocus !== false && target && document.body.contains(target)) {
      focusQuiet(target);
    }
  }

  function handleModalEscape() {
    if (activePopoverClose && activePopoverClose()) return true;
    if (writePending) return true;
    if (activeModalBack) { activeModalBack(); return true; }
    if (activeModalCancel) { activeModalCancel(); return true; }
    closeSheetModal({restoreFocus: true});
    return true;
  }

  const modalHostEl = typeof document !== 'undefined' ? byId('api-config-modal') : null;
  if (modalHostEl) {
    modalHostEl.addEventListener('click', e => {
      if (e.target === modalHostEl && !writePending) {
        if (activePopoverClose && activePopoverClose()) return;
        handleModalEscape();
        return;
      }
      if (!e.target.closest('.preset-wrap, #chain-provider-select, .vision-model-combo')) {
        if (activePopoverClose) activePopoverClose();
      }
    });
    modalHostEl.addEventListener('keydown', e => {
      if (e.isComposing || e.defaultPrevented) return;
      if (e.key === 'Enter' && activeModalEnter) activeModalEnter(e);
    });
  }

  function catalogCacheEntry(providerId, apiBase) {
    const cache = parserStore.visionModelCatalogs || (parserStore.visionModelCatalogs = {});
    const entry = cache[providerId];
    const sig = trimSlash(apiBase || '');
    return entry && entry.sig === sig ? entry : null;
  }

  async function ensureProviderCatalog(p, onUpdated) {
    if (!p || !p.id || !p.api_base) return null;
    if (!p.managed && !isLoopbackBase(p.api_base)) return null;
    const sig = trimSlash(p.api_base);
    const cache = parserStore.visionModelCatalogs || (parserStore.visionModelCatalogs = {});
    const existing = cache[p.id];
    if (existing && existing.sig === sig && (existing.loading || existing.fetchedOnce)) return existing;
    const entry = {sig, models: existing?.sig === sig ? existing.models : [], loading: true, error: '', fetchedOnce: false};
    cache[p.id] = entry;
    try {
      const resp = await MEFinderApi.fetch('/api/vision-providers/models', jsonPost({
        provider: {id: p.id, name: p.name, api_base: p.api_base}
      }));
      const data = await resp.json();
      if (!resp.ok || data.error) throw new Error(data.error || '读取模型失败');
      entry.models = (data.models || []).filter(m => m && typeof m.id === 'string' && m.id.trim())
        .sort((a, b) => a.id.localeCompare(b.id, undefined, {sensitivity: 'base'}));
      entry.error = '';
    } catch (err) {
      entry.error = err.message || '读取失败';
    } finally {
      entry.loading = false;
      entry.fetchedOnce = true;
      if (typeof onUpdated === 'function') onUpdated(entry);
    }
    return entry;
  }

  function collectProviderModels(p, role, extraCustomModels = []) {
    if (!p) return [];
    const seen = new Set();
    const out = [];
    const primarySaved = role === 'vision' ? (p.model || '') : (p.text_model || '');
    const catalog = catalogCacheEntry(p.id, p.api_base);
    const catMap = new Map((catalog?.models || []).map(m => [m.id, m]));

    const pushId = (id, tagOverride) => {
      const clean = String(id || '').trim();
      if (!clean || seen.has(clean)) return;
      const meta = catMap.get(clean);
      if (role === 'vision' && meta && meta.supports_images === false) return;
      seen.add(clean);
      let tag = tagOverride || '';
      if (!tag && clean === primarySaved) tag = '当前';
      if (!tag && role === 'translation' && meta && meta.supports_images === false) tag = '仅文本';
      out.push({id: clean, tag, supports_images: meta ? meta.supports_images : undefined});
    };

    if (primarySaved) pushId(primarySaved, '当前');
    if (Array.isArray(p.custom_models)) p.custom_models.forEach(m => pushId(m));
    if (Array.isArray(extraCustomModels)) extraCustomModels.forEach(m => pushId(m));
    if (catalog?.models) catalog.models.forEach(m => pushId(m.id));
    return out;
  }

  function buildPickList(cfg) {
    const wrap = el('div', 'pick-wrap');
    const items = Array.isArray(cfg.models) ? cfg.models : [];
    const list = el('div', 'pick-list', null, {attrs: {role: 'radiogroup', 'aria-label': cfg.ariaLabel || '模型列表'}});
    if (!items.length) {
      const msg = cfg.loading ? '正在读取可用模型…'
        : cfg.fetchError ? `未能读取模型列表（${cfg.fetchError}）`
        : (cfg.emptyText || '暂无可选模型');
      list.appendChild(el('div', 'pick-empty', msg));
    } else {
      items.forEach(item => {
        const selected = item.id === cfg.selected;
        const opt = el('button', 'pick-option' + (selected ? ' is-selected' : ''), null, {
          type: 'button',
          data: {model: item.id},
          attrs: {role: 'radio', 'aria-checked': String(selected)}
        },
          el('span', 'pick-radio', null, {attrs: {'aria-hidden': 'true'}}),
          el('span', 'pick-name', item.id),
          item.tag && el('span', 'pick-tag', item.tag));
        opt.addEventListener('click', () => cfg.onSelect && cfg.onSelect(item.id));
        opt.addEventListener('keydown', e => {
          if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
          e.preventDefault();
          const all = Array.from(list.querySelectorAll('.pick-option'));
          const idx = all.indexOf(opt);
          const next = all[wrapIndex(idx, e.key === 'ArrowDown' ? 1 : -1, all.length)];
          if (next) {
            focusQuiet(next);
            cfg.onSelect && cfg.onSelect(next.dataset.model);
          }
        });
        list.appendChild(opt);
      });
    }
    wrap.appendChild(list);

    if (cfg.allowManual !== false) {
      const bar = el('div', 'pick-manual-bar');
      let manualOpen = !!cfg.manualOpen;
      const toggle = el('button', 'pick-manual-toggle', manualOpen ? '收起手动输入' : '手动输入模型名', {type: 'button'});
      const row = el('div', 'pick-manual', null, {hidden: !manualOpen});
      const input = el('input', 'settings-input settings-input--mono', null, {
        type: 'text', placeholder: cfg.manualPlaceholder || '输入模型 ID（如 qwen-vl-max / gpt-4o）',
        attrs: {spellcheck: 'false', 'aria-label': '手动输入模型名'}
      });
      const applyBtn = el('button', 'action-btn sm', '应用', {type: 'button'});
      const submitManual = () => {
        const v = input.value.trim();
        if (!v) { focusQuiet(input); return; }
        input.value = '';
        manualOpen = false;
        row.hidden = true;
        toggle.textContent = '手动输入模型名';
        if (cfg.onApplyManual) cfg.onApplyManual(v);
      };
      toggle.addEventListener('click', () => {
        manualOpen = !manualOpen;
        row.hidden = !manualOpen;
        toggle.textContent = manualOpen ? '收起手动输入' : '手动输入模型名';
        if (manualOpen) focusQuiet(input);
      });
      applyBtn.addEventListener('click', submitManual);
      input.addEventListener('keydown', e => {
        if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); e.stopPropagation(); submitManual(); }
      });
      row.append(input, applyBtn);
      bar.append(toggle, row);
      wrap.appendChild(bar);
    }
    return wrap;
  }

  /* ── Layer 2 Base URL 常见服务商悬浮层 ── */
  function presetItemIcon(rule) {
    if (rule.gateway && !rule.icon) {
      return el('span', 'brand-avatar', 'CC', {style: 'font-size:11px'});
    }
    return brandAvatarNode({name: rule.name, api_base: rule.base, managed: rule.icon === 'magpie.png'});
  }

  function renderPresetPopover(pop, input, onPick) {
    const q = (input.value || '').trim().toLowerCase();
    const presets = gatewayRules.concat(VISION_BRAND_RULES.filter(r => r.base));
    pop.replaceChildren();
    let curGroup = '';
    presets.forEach(rule => {
      const label = rule.gateway ? '本机网关' : '常见服务商';
      if (label !== curGroup) {
        curGroup = label;
        pop.appendChild(el('div', 'preset-group-label', label));
      }
      const btn = el('button', 'preset-option' + (trimSlash(rule.base).toLowerCase() === q ? ' is-selected' : ''), null, {
        type: 'button', data: {base: rule.base}, attrs: {role: 'option'}
      },
        presetItemIcon(rule),
        el('span', 'preset-name', rule.name),
        el('span', 'preset-url', rule.gateway ? rule.base : stripScheme(rule.base)));
      btn.addEventListener('click', () => onPick(rule.base));
      pop.appendChild(btn);
    });
  }

  function toggleVisionBaseList(event) {
    event?.stopPropagation();
    const toggle = byId('vision-base-toggle'), pop = byId('vision-base-pop'), input = byId('vision-api-base');
    if (!toggle || !pop || !input || input.readOnly) return;
    const willOpen = pop.hidden;
    if (willOpen) renderPresetPopover(pop, input, base => {
      input.value = base || '';
      pop.hidden = true;
      setToggle(toggle, false);
      input.dispatchEvent(new Event('input', {bubbles: true}));
      input.dispatchEvent(new Event('change', {bubbles: true}));
      focusQuiet(input);
    });
    pop.hidden = !willOpen;
    setToggle(toggle, willOpen);
  }

  /* ── Layer 2 角色模型选择器（视觉解析 / 文本翻译） ── */
  function bindRoleModelPicker(fields, getDraftProvider, onDirty) {
    const visual = fields.dataset.modelRole === 'vision';
    const roleLabel = visual ? ROLE_LABELS.vision : ROLE_LABELS.translation;
    const input = fields.querySelector('[role=combobox]');
    const menu = fields.querySelector('[role=listbox]');
    const arrow = fields.querySelector('.combo-toggle');
    const refresh = fields.querySelector('.settings-model-fetch');
    const refreshLabel = refresh.querySelector('.settings-model-fetch-label') || refresh;
    const hint = fields.querySelector('[role=status]');
    let catalog = [], matches = [], active = -1, serial = 0, wantsMenu = false;

    const existingCached = (() => {
      const draft = getDraftProvider();
      return draft.id ? catalogCacheEntry(draft.id, draft.api_base) : null;
    })();
    if (existingCached?.models?.length) catalog = existingCached.models.slice();

    const feedback = (msg, tone = '') => { hint.textContent = msg; hint.className = 'vision-model-hint' + (tone ? ' ' + tone : ''); };
    const setOpen = open => { menu.hidden = !open; input.setAttribute('aria-expanded', String(open)); setToggle(arrow, open); };
    const setBusy = busy => { refresh.disabled = busy; refreshLabel.textContent = busy ? '获取中…' : '获取模型'; };
    const close = () => { wantsMenu = false; active = -1; setOpen(false); input.removeAttribute('aria-activedescendant'); menu.replaceChildren(); };
    const pick = id => { input.value = id; focusQuiet(input); close(); if (onDirty) onDirty(); };
    const reset = msg => { ++serial; catalog = []; close(); setBusy(false); feedback(msg); };

    function render(query = '') {
      if (fields.hidden) return;
      const basePopEl = byId('vision-base-pop'), baseToggle = byId('vision-base-toggle');
      if (basePopEl && !basePopEl.hidden) { basePopEl.hidden = true; setToggle(baseToggle, false); }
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
      const provider = getDraftProvider();
      const managed = !!provider.managed;
      reset('');
      if (managed && !provider.api_base) return feedback('Magpie 已断开，请重新接入后再获取模型', 'is-error');
      if (!provider.api_base || !visionDraftHasUsableKey(provider)) {
        return feedback(!provider.api_base ? '请先填写 API 地址' : '请先填写 API Key', 'is-error');
      }
      const req = serial;
      focusQuiet(input);
      wantsMenu = true;
      setBusy(true);
      feedback('正在读取接口可用模型…');
      try {
        const resp = await MEFinderApi.fetch('/api/vision-providers/models', jsonPost({provider}));
        const data = await resp.json();
        if (req !== serial) return;
        if (!resp.ok || data.error) throw new Error(data.error || '获取模型失败');
        catalog = (data.models || []).filter(m => m && typeof m.id === 'string' && m.id.trim())
          .sort((a, b) => a.id.localeCompare(b.id, undefined, {sensitivity: 'base'}));
        if (provider.id) {
          const cache = parserStore.visionModelCatalogs || (parserStore.visionModelCatalogs = {});
          cache[provider.id] = {sig: trimSlash(provider.api_base), models: catalog.slice(), loading: false, error: '', fetchedOnce: true};
        }
        feedback(catalog.length ? `已获取 ${catalog.length} 个模型` : '接口未返回模型，可手动填写模型名');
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
      if (!catalog.length) { if (!refresh.disabled) fetchModels(); return; }
      focusQuiet(input);
      render();
    });
    input.addEventListener('focus', () => catalog.length && render());
    input.addEventListener('input', () => render(input.value));
    input.addEventListener('keydown', e => {
      if (e.isComposing) return;
      if (e.key === 'Escape' && wantsMenu) { e.preventDefault(); e.stopPropagation(); return close(); }
      if (e.key === 'Enter' && !menu.hidden) { e.preventDefault(); e.stopPropagation(); return active !== -1 ? pick(matches[active].id) : close(); }
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
      e.preventDefault();
      if (!catalog.length) { if (!refresh.disabled) fetchModels(); return; }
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
    menu.addEventListener('mousedown', e => e.preventDefault());
    menu.addEventListener('click', e => { const opt = e.target.closest('[role=option]'); if (opt) pick(opt.dataset.model); });
    return {reset, close, isOpen: () => !menu.hidden};
  }

  function visionDraftHasUsableKey(provider) {
    if (isLoopbackBase(provider.api_base)) return true;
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
      job?.retryProviderId || parserStore.visionConfig.selected_provider_id || parserStore.visionConfig.default_provider_id || '',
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
      VISION_SELECT, providers, parserStore.visionConfig.selected_provider_id || parserStore.visionConfig.default_provider_id || '',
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
    return res.ok ? {label: '已连通', tone: ' is-ready'} : {label: '连接失败', tone: ' is-danger'};
  }

  function preferredVisionProvider() {
    const configured = configuredVisionProviders();
    if (!configured.length) return null;
    const cfg = parserStore.visionConfig || {};
    const wanted = cfg.selected_provider_id || cfg['default' + '_provider_id'] || '';
    return configured.find(p => p.id === wanted) || configured[0];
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
      if (payload.action === 'delete_provider' && id && parserStore.visionModelCatalogs) {
        delete parserStore.visionModelCatalogs[id];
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
    renderActiveChain();
    const translation = global.MEFinder.textTranslation;
    const selected = translation?.currentProvider?.() || '';
    document.querySelectorAll('#vision-provider-list [data-translation-provider]').forEach(chip => {
      const current = chip.dataset.translationProvider === selected;
      chip.classList.toggle('is-current', current);
      const badge = chip.querySelector('[data-current-label]');
      if (badge) badge.hidden = !current;
    });
    const current = byId('api-translation-current');
    if (current) {
      const provider = selected ? findProvider(selected) : null;
      current.textContent = provider
        ? '当前：' + provider.name + (provider.text_model ? ' · ' + provider.text_model : '')
        : '';
    }
  }

  /* ── Active Pipeline Hero Card (当前生效链路) ── */
  function renderActiveChain() {
    const card = byId('active-chain-card');
    if (!card) return;
    const pdfMode = typeof settingsStore !== 'undefined' ? settingsStore.currentPdfParseMode : 'auto';
    const mineruReady = (parserStore.mineruAccounts || []).filter(a => a.enabled && a.configured);
    const configuredVis = configuredVisionProviders();
    const visionProv = preferredVisionProvider();
    const fallbackProv = visionProv || configuredVis[0] || null;
    const fallbackEnabled = !!(parserStore.visionConfig.auto_fallback_from_mineru && fallbackProv);
    const tr = global.MEFinder.textTranslation?.summary?.() || {
      enabled: false, configured: false, mode: 'bound',
      provider_id: global.MEFinder.textTranslation?.currentProvider?.() || ''
    };
    const trProv = tr.provider_id ? findProvider(tr.provider_id) : null;
    const pdfIsCustom = pdfMode === 'vision' && !!visionProv;
    const pdfIsLocal = ['mineru-local', 'paddleocr-local', 'general-local-model'].includes(pdfMode);
    const chainReady = pdfIsCustom ? true : pdfIsLocal ? true : mineruReady.length > 0;

    // Head
    const head = el('div', 'chain-head', null, null,
      el('span', 'chain-head-title', '当前生效链路'),
      statusPillNode(chainReady ? '链路就绪' : '待配置解析服务', chainReady ? 'is-ready' : 'is-warning'));

    // 3-step pipeline bar
    const step1 = el('div', 'chain-step', null, null,
      el('span', 'chain-node-icon is-active', '1'),
      el('div', 'chain-step-copy', null, null,
        el('div', 'chain-step-title', '原生快速解析'),
        el('div', 'chain-step-sub', null, null, el('span', '', '本机完成，不上传'))));

    let step2Cls = '';
    let step2TitleKids = [];
    let step2SubKids = [];
    if (pdfIsCustom) {
      step2Cls = ' is-ready-accent';
      step2TitleKids = [el('span', '', visionProv.name)];
      step2SubKids = [brandAvatarNode(visionProv, true), el('span', '', visionProv.model || stripScheme(visionProv.api_base))];
    } else if (pdfIsLocal) {
      step2Cls = ' is-ready-accent';
      const localName = pdfMode === 'mineru-local' ? 'MinerU 本地部署' : pdfMode === 'paddleocr-local' ? 'PaddleOCR 本地' : '通用本地模型';
      step2TitleKids = [el('span', '', localName)];
      step2SubKids = [el('span', '', '已设为导入默认')];
    } else {
      if (mineruReady.length) step2Cls = ' is-ready-accent';
      step2TitleKids = [el('span', '', 'MinerU 云解析'), el('span', 'tier-badge is-free', '免费')];
      step2SubKids = [el('span', '', mineruReady.length ? `${mineruReady.length} 个账号已启用` : '未配置账号')];
    }
    const step2 = el('div', 'chain-step', null, null,
      el('span', 'chain-node-icon' + step2Cls, '2'),
      el('div', 'chain-step-copy', null, null,
        el('div', 'chain-step-title', null, null, ...step2TitleKids),
        el('div', 'chain-step-sub', null, null, ...step2SubKids)));

    const step3 = el('div', 'chain-step', null, null,
      el('span', 'chain-node-icon' + (fallbackEnabled ? ' is-ready-accent' : ''), '3'),
      el('div', 'chain-step-copy', null, null,
        el('div', 'chain-step-title', fallbackEnabled ? fallbackProv.name : '视觉兜底'),
        el('div', 'chain-step-sub', null, null, ...(fallbackEnabled
          ? [brandAvatarNode(fallbackProv, true), el('span', '', fallbackProv.model || stripScheme(fallbackProv.api_base))]
          : [el('span', '', configuredVis.length ? '自动切换已关闭' : '未配置视觉接口')]))));

    const stepsBar = el('div', 'chain-steps', null, null,
      step1, el('div', 'chain-connector', null, {attrs: {'aria-hidden': 'true'}}),
      step2, el('div', 'chain-connector', null, {attrs: {'aria-hidden': 'true'}}),
      step3);

    // Route Rows
    const pdfValNodes = pdfIsCustom
      ? [
          brandAvatarNode(visionProv, true),
          el('strong', '', visionProv.name),
          visionProv.model && el('code', '', visionProv.model),
          el('span', 'chain-host', stripScheme(visionProv.api_base))
        ]
      : mineruReady.length
      ? [
          brandAvatarNode({isMineru: true}, true),
          el('strong', '', 'MinerU 云解析'),
          el('span', 'tier-badge is-free', '免费'),
          el('span', 'chain-host', `${mineruReady.length} 个账号可用 · 默认优先`)
        ]
      : configuredVis.length
      ? [
          brandAvatarNode({isMineru: true}, true),
          el('strong', '', 'MinerU 云解析'),
          el('span', 'tier-badge is-free', '免费'),
          statusPillNode('尚未配置 MinerU 账号', 'is-warning')
        ]
      : [statusPillNode('未配置视觉模型或 MinerU 账号', 'is-warning')];

    const pdfBtn = el('button', 'chain-link-btn', (mineruReady.length || configuredVis.length) ? '更改' : '去配置', {
      type: 'button', attrs: {'aria-label': '更改 PDF 视觉解析'}
    });
    pdfBtn.addEventListener('click', () => openChainModal('pdf', null, pdfBtn));

    const trReady = !!(trProv && trProv.enabled && trProv.text_configured);
    const trValNodes = trReady
      ? [
          brandAvatarNode(trProv, true),
          el('strong', '', trProv.name),
          trProv.text_model && el('code', '', trProv.text_model),
          el('span', 'chain-host', stripScheme(trProv.api_base)),
          !tr.enabled && statusPillNode('已关闭开关', '')
        ]
      : trProv && !trProv.enabled
      ? [statusPillNode(`${trProv.name} 已停用`, 'is-warning')]
      : [statusPillNode('未配置翻译模型', 'is-warning')];

    const trBtn = el('button', 'chain-link-btn', trReady ? '更改' : '去配置', {
      type: 'button', attrs: {'aria-label': '更改文本翻译接口与模型'}
    });
    trBtn.addEventListener('click', () => openChainModal('translation', null, trBtn));

    const fbValNodes = !configuredVis.length
      ? [statusPillNode('未配置视觉接口', '')]
      : fallbackEnabled
      ? [
          brandAvatarNode(fallbackProv, true),
          el('strong', '', fallbackProv.name),
          fallbackProv.model && el('code', '', fallbackProv.model),
          el('span', 'chain-host', 'MinerU 失败后自动切换')
        ]
      : [statusPillNode('已关闭（可在右侧快速开启）', '')];

    const fbBtn = el('button', 'chain-link-btn', configuredVis.length ? '更改' : '去配置', {
      type: 'button', attrs: {'aria-label': '更改失败后自动切换'}
    });
    fbBtn.addEventListener('click', () => openChainModal('fallback', null, fbBtn));

    const fbSwitch = el('label', 'ui-switch', null, {title: fallbackEnabled ? '关闭自动切换' : '开启自动切换'},
      el('input', '', null, {
        id: 'vision-auto-fallback', type: 'checkbox', checked: !!parserStore.visionConfig.auto_fallback_from_mineru && !!configuredVis.length,
        disabled: !configuredVis.length,
        data: {actionChange: 'toggleHeroFallback'},
        attrs: {role: 'switch', 'aria-label': 'MinerU 失败后自动切换视觉接口'}
      }),
      el('span', 'ui-switch-track', null, {attrs: {'aria-hidden': 'true'}}));

    const rows = el('div', 'chain-rows', null, null,
      el('div', 'chain-row', null, null,
        el('div', 'chain-row-label', 'PDF 视觉解析'),
        el('div', 'chain-row-val', null, null, ...pdfValNodes.filter(Boolean)),
        el('div', 'chain-row-action', null, null, pdfBtn)),
      el('div', 'chain-row', null, null,
        el('div', 'chain-row-label', '文本翻译'),
        el('div', 'chain-row-val', null, null, ...trValNodes.filter(Boolean)),
        el('div', 'chain-row-action', null, null, trBtn)),
      el('div', 'chain-row', null, null,
        el('div', 'chain-row-label', '失败后自动切换'),
        el('div', 'chain-row-val', null, null, ...fbValNodes.filter(Boolean)),
        el('div', 'chain-row-action chain-action-row', null, null, fbBtn, fbSwitch)));

    card.replaceChildren(head, stepsBar, rows);
  }

  /* ── Custom Select Widget inside Route Modal (pure DOM) ── */
  function buildChainProviderSelect(providers, selectedId, onChange) {
    const cur = providers.find(p => p.id === selectedId) || providers[0] || null;
    let open = false;
    const host = el('div', 'app-select', null, {id: 'chain-provider-select', data: {value: cur ? cur.id : ''}});
    const valKids = cur
      ? [brandAvatarNode(cur, true), el('span', 'app-select-opt-name', cur.name), el('code', '', stripScheme(cur.api_base))]
      : [el('span', '', '暂无可用接口')];
    const trigger = el('button', 'app-select-trigger', null, {
      id: 'chain-provider-trigger', type: 'button', disabled: !providers.length,
      attrs: {'aria-haspopup': 'listbox', 'aria-expanded': 'false'}
    },
      el('span', 'app-select-value', null, null, ...valKids),
      svgEl(['m6 8 4 4 4-4'], 'caret'));

    const menu = el('div', 'app-select-menu', null, {attrs: {role: 'listbox', 'aria-label': '选择接口'}});
    providers.forEach(p => {
      const sel = !!(cur && cur.id === p.id);
      const opt = el('button', 'app-select-option' + (sel ? ' is-selected' : ''), null, {
        type: 'button', data: {value: p.id}, attrs: {role: 'option', 'aria-selected': String(sel)}
      },
        brandAvatarNode(p, true),
        el('span', 'app-select-opt-name', p.name),
        el('span', 'app-select-opt-url', stripScheme(p.api_base)));
      opt.addEventListener('click', () => {
        setMenuOpen(false);
        if (onChange && p.id !== cur?.id) onChange(p.id);
      });
      menu.appendChild(opt);
    });

    const setMenuOpen = next => {
      open = next;
      host.classList.toggle('is-open', next);
      trigger.setAttribute('aria-expanded', String(next));
    };

    trigger.addEventListener('click', e => {
      e.stopPropagation();
      setMenuOpen(!open);
    });
    trigger.addEventListener('keydown', e => {
      if (e.key === 'Escape' && open) { e.preventDefault(); e.stopPropagation(); setMenuOpen(false); }
    });
    host.append(trigger, menu);
    return {
      node: host,
      isOpen: () => open,
      close: () => { if (open) { setMenuOpen(false); return true; } return false; }
    };
  }

  /* ── Layer 1 Route Modals ("只选不编" — radio pick-list + jump links) ── */
  function openChainModal(kind, restoreDraft, triggerEl) {
    if (writePending) return;
    const serial = ++activeChainSerial;
    const mineruReady = (parserStore.mineruAccounts || []).filter(a => a.enabled && a.configured);
    const providers = allProviders();
    const usableProviders = providers.filter(p => p.enabled && (p.api_base || p.managed));
    const currentVision = preferredVisionProvider() || configuredVisionProviders()[0] || usableProviders[0] || providers[0] || null;
    const tr = global.MEFinder.textTranslation?.summary?.() || {};
    const pdfModePref = typeof settingsStore !== 'undefined' ? settingsStore.currentPdfParseMode : 'auto';

    let draft;
    if (restoreDraft && restoreDraft.kind === kind) {
      draft = {
        kind,
        pdfMode: restoreDraft.pdfMode || (pdfModePref === 'vision' ? 'vision' : 'mineru'),
        providerId: restoreDraft.providerId || '',
        model: restoreDraft.model || '',
        fallbackEnabled: restoreDraft.fallbackEnabled !== undefined ? !!restoreDraft.fallbackEnabled : !!parserStore.visionConfig.auto_fallback_from_mineru,
        addedCustomModels: Array.isArray(restoreDraft.addedCustomModels) ? restoreDraft.addedCustomModels.slice() : [],
        error: ''
      };
    } else if (kind === 'pdf') {
      const defP = pdfModePref === 'vision' ? (currentVision || usableProviders[0]) : (currentVision || usableProviders[0] || null);
      draft = {
        kind: 'pdf',
        pdfMode: pdfModePref === 'vision' && defP ? 'vision' : 'mineru',
        providerId: defP?.id || '',
        model: defP?.model || '',
        addedCustomModels: [],
        error: ''
      };
    } else if (kind === 'translation') {
      const defP = (tr.provider_id && findProvider(tr.provider_id))
        || usableProviders.find(p => p.text_configured) || usableProviders[0] || providers[0] || null;
      draft = {
        kind: 'translation',
        providerId: defP?.id || '',
        model: defP?.text_model || '',
        addedCustomModels: [],
        error: ''
      };
    } else {
      const defP = currentVision || usableProviders[0] || providers[0] || null;
      draft = {
        kind: 'fallback',
        providerId: defP?.id || '',
        model: defP?.model || '',
        fallbackEnabled: !!parserStore.visionConfig.auto_fallback_from_mineru,
        addedCustomModels: [],
        error: ''
      };
    }

    const selectChoices = usableProviders.length ? usableProviders : providers;
    if (draft.providerId && !selectChoices.some(p => p.id === draft.providerId)) {
      draft.providerId = selectChoices[0]?.id || '';
    }
    if (!draft.providerId && selectChoices.length) draft.providerId = selectChoices[0].id;

    const triggerCatalogFetch = () => {
      const sp = findProvider(draft.providerId);
      if (!sp) return;
      ensureProviderCatalog(sp, () => {
        if (serial !== activeChainSerial) return;
        const models = collectProviderModels(sp, kind === 'translation' ? 'translation' : 'vision', draft.addedCustomModels);
        if (!draft.model && models.length) draft.model = models[0].id;
        renderModal();
      });
    };

    const snapshotDraft = () => ({
      kind: draft.kind,
      pdfMode: draft.pdfMode,
      providerId: draft.providerId,
      model: draft.model,
      fallbackEnabled: draft.fallbackEnabled,
      addedCustomModels: draft.addedCustomModels.slice()
    });

    const openEmptyOrEditProvider = (pid) => {
      openProviderModal(pid, {pendingChain: snapshotDraft(), restoreFocus: triggerEl});
    };

    const openAddAccountFromChain = () => {
      global.MEFinder.parserRuntime?.openMineruAccountModal?.(null, {pendingChain: snapshotDraft(), focusName: true});
    };

    let activeSelect = null;

    function renderModal() {
      const sp = draft.providerId ? findProvider(draft.providerId) : null;
      const role = kind === 'translation' ? 'translation' : 'vision';
      const bodyNodes = [];
      let title = '切换 PDF 视觉解析';
      let subtitle = '选择优先使用的解析服务与模型';
      let avatar = brandAvatarNode(draft.pdfMode === 'mineru' ? {isMineru: true} : (sp || {isMineru: true}));

      const renderProviderSection = sectionLabel => {
        const providerField = el('div', 'field-group');
        const addBtn = el('button', 'field-link', '+ 添加新接口', {type: 'button'});
        addBtn.addEventListener('click', () => openEmptyOrEditProvider(''));
        providerField.appendChild(el('div', 'field-label', null, null,
          el('span', 'field-label-left', sectionLabel),
          addBtn));

        if (!selectChoices.length) {
          providerField.appendChild(el('div', 'ledger-card', null, null,
            el('div', 'ledger-empty', null, null,
              el('div', 'ledger-empty-copy', null, null,
                el('strong', '', '尚未添加可用接口'),
                el('small', '', '先添加一个云端或本机 OpenAI 兼容接口')),
              (() => {
                const b = el('button', 'action-btn sm primary', '+ 添加新接口', {type: 'button'});
                b.addEventListener('click', () => openEmptyOrEditProvider(''));
                return b;
              })())));
          return [providerField];
        }

        activeSelect = buildChainProviderSelect(selectChoices, sp?.id || '', nextId => {
          draft.providerId = nextId;
          const np = findProvider(nextId);
          draft.model = np ? (role === 'translation' ? (np.text_model || '') : (np.model || '')) : '';
          draft.addedCustomModels = [];
          draft.error = '';
          renderModal();
          triggerCatalogFetch();
        });
        providerField.appendChild(activeSelect.node);

        const nodes = [providerField];
        if (sp) {
          const cat = catalogCacheEntry(sp.id, sp.api_base);
          const models = collectProviderModels(sp, role, draft.addedCustomModels);
          if (!draft.model && models.length) draft.model = models[0].id;
          const savedRoleModel = role === 'translation' ? (sp.text_model || '') : (sp.model || '');

          const modelField = el('div', 'field-group');
          modelField.appendChild(el('div', 'field-label', null, null,
            el('span', 'field-label-left', role === 'translation' ? '翻译模型' : '视觉模型')));
          modelField.appendChild(buildPickList({
            ariaLabel: role === 'translation' ? '选择翻译模型' : '选择视觉模型',
            models,
            selected: draft.model,
            savedRoleModel,
            allowManual: !sp.managed,
            loading: !!cat?.loading,
            fetchError: cat?.error || '',
            emptyText: sp.managed ? 'Magpie 暂未返回可用模型，请确认服务或插件已开启' : '暂无已记录模型，可在下方手动输入模型名',
            onSelect: id => { draft.model = id; draft.error = ''; renderModal(); },
            onApplyManual: id => {
              if (!draft.addedCustomModels.includes(id)) draft.addedCustomModels.push(id);
              draft.model = id;
              draft.error = '';
              renderModal();
            }
          }));
          nodes.push(modelField);

          const st = visionProviderStatus(sp);
          const editLink = el('button', 'field-link', '编辑此接口 ↗', {type: 'button'});
          editLink.addEventListener('click', () => openEmptyOrEditProvider(sp.id));
          nodes.push(el('div', 'modal-test-row', null, null,
            el('div', 'modal-test-copy', null, null,
              el('span', 'modal-test-title', '连接状态'),
              statusPillNode(st.label, st.tone)),
            editLink));
        }
        return nodes;
      };

      if (kind === 'pdf') {
        title = '切换 PDF 视觉解析';
        subtitle = '默认推荐免费的 MinerU 云解析；也可切换为自定义视觉接口';
        const mineruCardAside = !mineruReady.length
          ? (() => {
              const btn = el('button', 'action-btn sm', '添加账号', {type: 'button'});
              btn.addEventListener('click', e => { e.stopPropagation(); openAddAccountFromChain(); });
              return el('div', 'choice-card-aside', null, null, btn);
            })()
          : null;

        const c1 = el('div', 'choice-card' + (draft.pdfMode === 'mineru' ? ' is-selected' : ''), null, {
          attrs: {role: 'radio', tabindex: '0', 'aria-checked': String(draft.pdfMode === 'mineru')}
        },
          el('div', 'choice-card-main', null, null,
            el('span', 'choice-radio', null, {attrs: {'aria-hidden': 'true'}}),
            brandAvatarNode({isMineru: true}, true),
            el('div', 'choice-card-copy', null, null,
              el('div', 'choice-card-title', null, null, 'MinerU 云解析', el('span', 'tier-badge is-free', '免费')),
              el('div', 'choice-card-sub', null, null,
                el('span', '', mineruReady.length ? `${mineruReady.length} 个账号已启用（免费高性价比，优先推荐）` : '尚未配置可用 MinerU 账号，可点击右侧添加')))),
          mineruCardAside);

        const c2 = el('div', 'choice-card' + (draft.pdfMode === 'vision' ? ' is-selected' : ''), null, {
          attrs: {role: 'radio', tabindex: '0', 'aria-checked': String(draft.pdfMode === 'vision')}
        },
          el('div', 'choice-card-main', null, null,
            el('span', 'choice-radio', null, {attrs: {'aria-hidden': 'true'}}),
            sp ? brandAvatarNode(sp, true) : null,
            el('div', 'choice-card-copy', null, null,
              el('div', 'choice-card-title', '自定义 OpenAI 兼容接口'),
              el('div', 'choice-card-sub', null, null,
                el('span', '', sp ? `${sp.name}${sp.model ? ' · ' + sp.model : ''}` : '调用云端或本机多模态网关逐页转写')))));

        const pickMode = m => { draft.pdfMode = m; draft.error = ''; renderModal(); if (m === 'vision') triggerCatalogFetch(); };
        c1.addEventListener('click', () => pickMode('mineru'));
        c2.addEventListener('click', () => pickMode('vision'));
        c1.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pickMode('mineru'); } });
        c2.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pickMode('vision'); } });

        bodyNodes.push(el('div', 'choice-list', null, {attrs: {role: 'radiogroup', 'aria-label': 'PDF 视觉解析方式'}}, c1, c2));
        if (draft.pdfMode === 'vision') {
          bodyNodes.push(el('div', 'chain-flat-stack', null, null, ...renderProviderSection('视觉解析接口')));
        }
      } else if (kind === 'translation') {
        title = '切换文本翻译接口';
        subtitle = '选定后会同步更新「文本翻译」页面的默认接口与模型';
        avatar = sp ? brandAvatarNode(sp) : brandAvatarNode({name: '译', api_base: ''});
        bodyNodes.push(...renderProviderSection('翻译接口'));
      } else {
        title = '设置视觉兜底';
        subtitle = '当 MinerU 云解析连续失败或不可用时，自动切换至指定视觉接口';
        avatar = sp ? brandAvatarNode(sp) : brandAvatarNode({name: '兜', api_base: ''});
        const toggleInput = el('input', '', null, {type: 'checkbox', checked: !!draft.fallbackEnabled, attrs: {role: 'switch'}});
        toggleInput.addEventListener('change', () => { draft.fallbackEnabled = toggleInput.checked; });
        const toggleBar = el('label', 'modal-toggle-bar', null, null,
          el('div', 'entity-copy', null, null,
            el('strong', '', 'MinerU 失败后自动切换'),
            el('div', 'entity-meta-line', '无需手动干预，失败时自动接管剩余页面')),
          el('label', 'ui-switch', null, null,
            toggleInput,
            el('span', 'ui-switch-track', null, {attrs: {'aria-hidden': 'true'}})));
        bodyNodes.push(toggleBar, el('div', 'chain-flat-stack', null, null, ...renderProviderSection('兜底视觉接口')));
      }

      if (draft.error) {
        bodyNodes.push(el('div', 'field-hint is-error', draft.error, {attrs: {role: 'alert'}}));
      }

      const cancelBtn = el('button', 'action-btn sm', '取消', {type: 'button'});
      cancelBtn.addEventListener('click', () => closeSheetModal({restoreFocus: true}));

      const saveBtn = el('button', 'action-btn sm primary', '应用设置', {id: 'chain-modal-save', type: 'button'});
      saveBtn.addEventListener('click', async () => {
        if (writePending) return;
        draft.error = '';
        if (kind === 'pdf' && draft.pdfMode === 'mineru') {
          saveBtn.disabled = true; saveBtn.textContent = '应用中…';
          try {
            await MEFinderApi.postJSON('/api/preferences', {pdf_parse_mode: 'auto'});
            if (typeof settingsStore !== 'undefined') settingsStore.currentPdfParseMode = 'auto';
            global.MEFinder.imports?.renderPdfParseMode?.();
            renderVisionProviders();
            closeSheetModal({restoreFocus: true});
            showToast('已将 PDF 解析切回 MinerU 云解析', 'success');
          } catch (err) {
            draft.error = err.message;
            renderModal();
          }
          return;
        }

        const spNow = draft.providerId ? findProvider(draft.providerId) : null;
        if (!spNow) {
          if (kind === 'fallback' && !draft.fallbackEnabled) {
            await saveVisionConfiguration({action: 'save_policy', auto_fallback_from_mineru: false});
            renderVisionProviders();
            closeSheetModal({restoreFocus: true});
            return;
          }
          draft.error = '请先添加并选择一个接口';
          renderModal();
          return;
        }
        const needModel = kind !== 'fallback' || draft.fallbackEnabled;
        if (needModel && !draft.model) {
          draft.error = kind === 'translation' ? '请选择或手动输入翻译模型' : '请选择或手动输入视觉模型';
          renderModal();
          return;
        }

        saveBtn.disabled = true; saveBtn.textContent = '保存中…';
        try {
          const roleKey = kind === 'translation' ? 'text_model' : 'model';
          const currentSavedModel = roleKey === 'text_model' ? (spNow.text_model || '') : (spNow.model || '');
          const modelChanged = draft.model && draft.model !== currentSavedModel;
          const hasNewCustom = !spNow.managed && draft.addedCustomModels.length > 0;
          if (modelChanged || hasNewCustom || !spNow.enabled) {
            const payloadProvider = {
              id: spNow.id, name: spNow.name, api_base: spNow.api_base, api_key: '',
              model: roleKey === 'model' ? draft.model : (spNow.model || ''),
              text_model: roleKey === 'text_model' ? draft.model : (spNow.text_model || ''),
              enabled: true
            };
            if (!spNow.managed) {
              const merged = [...(spNow.custom_models || []), ...draft.addedCustomModels];
              if (draft.model && !merged.includes(draft.model)) merged.push(draft.model);
              payloadProvider.custom_models = merged;
            }
            await saveVisionConfiguration({action: 'save_provider', provider: payloadProvider});
          }

          if (kind === 'pdf') {
            await saveVisionConfiguration({action: 'save_policy', provider_id: spNow.id});
            await MEFinderApi.postJSON('/api/preferences', {pdf_parse_mode: 'vision'});
            if (typeof settingsStore !== 'undefined') settingsStore.currentPdfParseMode = 'vision';
            global.MEFinder.imports?.renderPdfParseMode?.();
            showToast(`已将「${spNow.name}」设为默认 PDF 视觉解析`, 'success');
          } else if (kind === 'translation') {
            await MEFinderApi.postJSON('/api/text-translation', {enabled: true, mode: 'bound', provider_id: spNow.id});
            await global.MEFinder.textTranslation?.load?.();
            showToast(`已将「${spNow.name}」设为文本翻译接口`, 'success');
          } else {
            await saveVisionConfiguration({
              action: 'save_policy',
              auto_fallback_from_mineru: !!draft.fallbackEnabled,
              provider_id: spNow.id
            });
            showToast(draft.fallbackEnabled ? `已开启失败自动切换 → ${spNow.name}` : '已关闭自动切换', 'success');
          }
          renderVisionProviders();
          closeSheetModal({restoreFocus: true});
        } catch (err) {
          draft.error = err.message || '保存失败';
          renderModal();
        }
      });

      openSheetModal({
        compact: true,
        avatar,
        title,
        titleId: 'chain-modal-title',
        subtitle,
        restoreFocus: triggerEl || document.activeElement,
        onClose: () => closeSheetModal({restoreFocus: true}),
        closePopovers: () => activeSelect ? activeSelect.close() : false,
        bodyNodes,
        footerLeft: [],
        footerRight: [cancelBtn, saveBtn]
      });
    }

    renderModal();
    triggerCatalogFetch();
  }

  /* ── Layer 2 Connection Modal (Spacious 1-col form + Test above Footer) ── */
  function openProviderModal(providerId, options = {}) {
    if (writePending) return;
    const p = providerId ? findProvider(providerId) : null;
    const editing = !!p;
    const managed = !!p?.managed;
    const pendingChain = options.pendingChain || null;
    visionNameAutoValue = '';

    const returnOrClose = (savedProvider) => {
      if (pendingChain) {
        const nextChain = {...pendingChain};
        if (savedProvider) {
          nextChain.providerId = savedProvider.id;
          const m = nextChain.kind === 'translation' ? savedProvider.text_model : savedProvider.model;
          if (m) nextChain.model = m;
        }
        openChainModal(nextChain.kind, nextChain, options.restoreFocus);
        return true;
      }
      closeSheetModal({restoreFocus: true});
      return false;
    };

    const hiddenId = el('input', '', null, {id: 'vision-provider-id', type: 'hidden', value: p?.id || ''});
    const baseInput = el('input', 'settings-input settings-input--mono', null, {
      id: 'vision-api-base', type: 'url', value: p?.api_base || '',
      readOnly: managed, placeholder: 'https://api.example.com/v1',
      attrs: {spellcheck: 'false', autocomplete: 'off'}
    });
    const baseToggle = el('button', 'field-link', '常用服务商 ▾', {
      id: 'vision-base-toggle', type: 'button', hidden: managed,
      attrs: {'aria-haspopup': 'listbox', 'aria-expanded': 'false', 'aria-label': '常用服务商预设'}
    });
    const basePopEl = el('div', 'preset-pop', null, {id: 'vision-base-pop', hidden: true, attrs: {role: 'listbox'}});
    baseToggle.addEventListener('click', toggleVisionBaseList);

    const managedHint = el('div', 'field-hint', '由本机 Magpie 托管接入；API 地址与密钥由 Magpie 统一管理', {
      id: 'vision-managed', hidden: !managed
    });

    const baseGroup = el('div', 'field-group', null, null,
      el('div', 'field-label', null, null,
        el('span', 'field-label-left', 'API 地址', el('span', 'field-req', '*')),
        el('div', 'preset-wrap', null, null, baseToggle, basePopEl)),
      baseInput,
      managedHint);

    const nameInput = el('input', 'settings-input', null, {
      id: 'vision-provider-name', type: 'text', value: p?.name || '',
      placeholder: '例如：通义千问 / 本机网关'
    });
    const nameGroup = el('div', 'field-group', null, null,
      el('label', 'field-label', null, {attrs: {for: 'vision-provider-name'}},
        el('span', 'field-label-left', '显示名称', el('span', 'field-optional', '(可选)'))),
      nameInput);

    const keyInput = el('input', 'settings-input settings-input--mono', null, {
      id: 'vision-api-key', type: 'password', value: '',
      placeholder: p?.has_api_key ? '留空则沿用当前已保存的 API Key' : 'sk-...（本机网关可留空）',
      attrs: {spellcheck: 'false', autocomplete: 'off'}
    });
    const keyToggle = eyeToggleButton('vision-api-key', 'vision-key-toggle');
    const keyGroup = el('div', 'field-group', null, {hidden: managed},
      el('label', 'field-label', null, {attrs: {for: 'vision-api-key'}},
        el('span', 'field-label-left', 'API Key')),
      el('div', 'secret-wrap', null, null, keyInput, keyToggle));

    // Role checkboxes + Model combobox rows
    const initVisChecked = editing ? !!p.model : pendingChain?.kind !== 'translation';
    const initTrChecked = editing ? !!p.text_model : pendingChain?.kind === 'translation';

    const visCheck = el('input', '', null, {id: 'role-vision-enabled', type: 'checkbox', checked: initVisChecked});
    const visInput = el('input', 'settings-input settings-input--mono', null, {
      id: 'vision-model', type: 'text', value: p?.model || '',
      placeholder: '选择或输入支持图像的模型 ID',
      attrs: {role: 'combobox', 'aria-autocomplete': 'list', 'aria-expanded': 'false', 'aria-controls': 'vision-model-pop', spellcheck: 'false', autocomplete: 'off'}
    });
    const visArrow = el('button', 'combo-toggle', null, {type: 'button', attrs: {'aria-label': '展开模型列表', 'aria-expanded': 'false'}},
      svgEl(['m6 8 4 4 4-4']));
    const visPop = el('div', 'vision-model-pop', null, {id: 'vision-model-pop', hidden: true, attrs: {role: 'listbox'}});
    const visFetch = el('button', 'action-btn settings-model-fetch', null, {id: 'vision-model-refresh', type: 'button'},
      el('span', 'settings-model-fetch-label', '获取模型'));
    const visHint = el('p', 'vision-model-hint', '', {id: 'vision-model-hint', attrs: {role: 'status'}});
    const visControls = el('div', 'role-model-controls', null, null,
      el('div', 'vision-model-combo', null, null, visInput, visArrow, visPop),
      visFetch);
    const visFields = el('div', '', null, {hidden: !initVisChecked, data: {modelRole: 'vision'}}, visControls, visHint);
    const markModalDirty = () => { global.markSettingsSectionDirty?.('vision-save-hint'); };
    visCheck.addEventListener('change', () => { visFields.hidden = !visCheck.checked; markModalDirty(); });

    const trCheck = el('input', '', null, {id: 'role-translation-enabled', type: 'checkbox', checked: initTrChecked});
    const trInput = el('input', 'settings-input settings-input--mono', null, {
      id: 'vision-text-model', type: 'text', value: p?.text_model || '',
      placeholder: '选择或输入用于翻译的模型 ID',
      attrs: {role: 'combobox', 'aria-autocomplete': 'list', 'aria-expanded': 'false', 'aria-controls': 'vision-text-options', spellcheck: 'false', autocomplete: 'off'}
    });
    const trArrow = el('button', 'combo-toggle', null, {type: 'button', attrs: {'aria-label': '展开模型列表', 'aria-expanded': 'false'}},
      svgEl(['m6 8 4 4 4-4']));
    const trPop = el('div', 'vision-model-pop', null, {id: 'vision-text-options', hidden: true, attrs: {role: 'listbox'}});
    const trFetch = el('button', 'action-btn settings-model-fetch', null, {id: 'vision-fetch-text', type: 'button'},
      el('span', 'settings-model-fetch-label', '获取模型'));
    const trHint = el('p', 'vision-model-hint', '', {id: 'vision-text-hint', attrs: {role: 'status'}});
    const trControls = el('div', 'role-model-controls', null, null,
      el('div', 'vision-model-combo', null, null, trInput, trArrow, trPop),
      trFetch);
    const trFields = el('div', '', null, {hidden: !initTrChecked, data: {modelRole: 'translation'}}, trControls, trHint);
    trCheck.addEventListener('change', () => { trFields.hidden = !trCheck.checked; markModalDirty(); });

    const roleGroup = el('div', 'field-group', null, null,
      el('div', 'field-label', null, null,
        el('span', 'field-label-left', '绑定用途与模型'),
        el('span', 'field-optional', '可勾选一项或两项')),
      el('div', 'role-stack', null, null,
        el('div', 'role-item', null, null,
          el('label', 'role-head', null, null, visCheck, '用于 PDF 视觉解析'),
          visFields),
        el('div', 'role-item', null, null,
          el('label', 'role-head', null, null, trCheck, '用于文本翻译'),
          trFields)));

    // Inline test row ABOVE footer
    const initConn = editing ? visionProviderStatus(p) : {label: '待配置', tone: ''};
    const testPill = statusPillNode(initConn.label, initConn.tone);
    testPill.id = 'p-ed-test-pill';
    const testBtn = el('button', 'action-btn sm', '测试连接', {id: 'p-ed-test', type: 'button'});
    const testRow = el('div', 'modal-test-row', null, null,
      el('div', 'modal-test-copy', null, null,
        el('span', 'modal-test-title', '接口测试'),
        testPill),
      testBtn);

    const saveHint = el('div', 'field-hint is-error', '', {id: 'vision-save-hint', hidden: true, attrs: {role: 'alert'}});
    const showErr = (msg, target) => {
      saveHint.className = 'field-hint is-error';
      saveHint.textContent = msg;
      saveHint.hidden = false;
      if (target) focusQuiet(target);
    };

    const getDraftPayload = () => ({
      id: hiddenId.value.trim(),
      name: nameInput.value.trim(),
      api_base: baseInput.value.trim(),
      api_key: keyInput.value.trim(),
      managed,
      model: visCheck.checked ? visInput.value.trim() : '',
      text_model: trCheck.checked ? trInput.value.trim() : '',
      enabled: editing ? !!p.enabled : true
    });

    const visPicker = bindRoleModelPicker(visFields, getDraftPayload, markModalDirty);
    const trPicker = bindRoleModelPicker(trFields, getDraftPayload, markModalDirty);
    const resetPickers = () => { visPicker.reset(''); trPicker.reset(''); };

    baseInput.addEventListener('input', () => {
      const cur = nameInput.value.trim();
      if (!cur || cur === visionNameAutoValue) {
        visionNameAutoValue = visionBrandFromBase(baseInput.value.trim())?.name || '';
        nameInput.value = visionNameAutoValue;
      }
      refreshHeaderVisual();
    });
    baseInput.addEventListener('change', resetPickers);
    keyInput.addEventListener('change', resetPickers);
    nameInput.addEventListener('input', refreshHeaderVisual);

    const setModalTestState = (label, tone) => {
      const dot = el('span', 'status-dot', null, {attrs: {'aria-hidden': 'true'}});
      testPill.className = 'status-pill' + (tone ? ' ' + tone : '');
      testPill.replaceChildren(dot, label);
    };

    testBtn.addEventListener('click', async () => {
      const draft = getDraftPayload();
      saveHint.hidden = true;
      if (!managed && !draft.api_base) return showErr('请先填写 API 地址', baseInput);
      if (!managed && !visionDraftHasUsableKey(draft)) return showErr('请先填写 API Key 再测试连接', keyInput);
      if (!draft.model && !draft.text_model) return showErr('请至少启用一个用途并填写模型名');
      testBtn.disabled = true; testBtn.textContent = '测试中…';
      setModalTestState('测试中…', '');
      try {
        const matchesSaved = !!(editing && !draft.api_key
          && trimSlash(draft.api_base) === trimSlash(p.api_base)
          && draft.model === (p.model || '')
          && draft.text_model === (p.text_model || ''));
        const resp = await MEFinderApi.fetch('/api/vision-providers/test',
          jsonPost(matchesSaved ? {provider_id: p.id} : {provider: draft}));
        const data = await resp.json();
        const checks = Object.entries(data.checks || {}), roleName = r => r === 'vision' ? ROLE_LABELS.vision : ROLE_LABELS.translation;
        if (!resp.ok || !data.ok) {
          throw new Error(checks.map(([r, c]) => roleName(r) + (c.ok ? '成功' : '失败：' + c.error)).join('；') || data.error || '测试失败');
        }
        setModalTestState(`已连通 · ${data.latency_ms} ms`, 'is-ready');
        if (matchesSaved) {
          parserStore.visionTestResults[p.id] = {sig: providerSig(p), ok: true};
          renderVisionProviders();
        }
      } catch (err) {
        setModalTestState(`连接失败 · ${err.message}`, 'is-danger');
        if (editing && !draft.api_key && trimSlash(draft.api_base) === trimSlash(p.api_base)) {
          parserStore.visionTestResults[p.id] = {sig: providerSig(p), ok: false};
          renderVisionProviders();
        }
      } finally {
        if (document.body.contains(testBtn)) { testBtn.disabled = false; testBtn.textContent = '测试连接'; }
      }
    });

    const footerLeft = [];
    if (editing) {
      const delBtn = el('button', 'action-btn sm danger-quiet', '删除接口', {id: 'p-ed-del', type: 'button', data: {providerId: p.id}});
      delBtn.addEventListener('click', () => deleteVisionProvider(delBtn, returnOrClose));
      footerLeft.push(delBtn);
    }

    const cancelBtn = el('button', 'action-btn sm', pendingChain ? '返回上一步' : '取消', {id: 'p-ed-cancel', type: 'button'});
    cancelBtn.addEventListener('click', () => returnOrClose(null));

    const saveBtn = el('button', 'action-btn sm primary', editing ? '保存修改' : '保存接口', {id: 'vision-save-provider', type: 'button'});
    const doSave = async () => {
      if (writePending) return;
      saveHint.hidden = true;
      const draft = getDraftPayload();
      if (!managed && !draft.api_base) return showErr('请先填写 API 地址', baseInput);
      if (!managed && !visionDraftHasUsableKey(draft)) return showErr('请填写 API Key', keyInput);
      if (!draft.model && !draft.text_model) {
        return showErr('请至少勾选一种用途并填写对应模型', visCheck.checked ? visInput : trInput);
      }
      draft.name = defaultVisionProviderName(draft.api_base, draft.name, visionNameAutoValue);
      nameInput.value = draft.name;
      const payloadProvider = {
        id: draft.id, name: draft.name, api_base: draft.api_base,
        model: draft.model, text_model: draft.text_model, api_key: draft.api_key, enabled: draft.enabled
      };
      if (!managed) {
        const mergedCustom = [...(p?.custom_models || [])];
        if (draft.model && !mergedCustom.includes(draft.model)) mergedCustom.push(draft.model);
        if (draft.text_model && !mergedCustom.includes(draft.text_model)) mergedCustom.push(draft.text_model);
        payloadProvider.custom_models = mergedCustom;
      }

      saveBtn.disabled = true; saveBtn.textContent = '保存中…';
      try {
        const beforeIds = new Set(allProviders().map(x => x.id));
        await saveVisionConfiguration({action: 'save_provider', provider: payloadProvider});
        const saved = (draft.id && findProvider(draft.id))
          || allProviders().find(x => !beforeIds.has(x.id))
          || allProviders().find(x => trimSlash(x.api_base) === trimSlash(draft.api_base))
          || null;
        if (saved && trimSlash(saved.api_base) !== trimSlash(p?.api_base || '') && parserStore.visionModelCatalogs) {
          delete parserStore.visionModelCatalogs[saved.id];
        }
        renderVisionProviders();
        showToast(editing ? '接口配置已更新' : '自定义接口已添加', 'success');
        if (!returnOrClose(saved)) {
          focusQuiet((saved && findProviderBtn(saved.id, 'editVisionProvider')) || byId('vision-add-provider'));
        }
      } catch (err) {
        showErr('保存失败：' + err.message);
      } finally {
        if (document.body.contains(saveBtn)) { saveBtn.disabled = false; saveBtn.textContent = editing ? '保存修改' : '保存接口'; }
      }
    };
    saveBtn.addEventListener('click', doSave);
    activeProviderSave = doSave;

    const avatarEl = brandAvatarNode(p || {name: '', api_base: ''});
    function refreshHeaderVisual() {
      const titleEl = byId('vision-editor-title');
      const curName = nameInput.value.trim(), curBase = baseInput.value.trim();
      if (titleEl) titleEl.textContent = editing ? `配置接口 · ${curName || p.name}` : '添加 OpenAI 兼容接口';
      const nextAv = brandAvatarNode({name: curName, api_base: curBase, managed});
      avatarEl.className = nextAv.className;
      avatarEl.style.cssText = nextAv.style.cssText;
      avatarEl.replaceChildren(...nextAv.childNodes);
    }

    openSheetModal({
      compact: false,
      avatar: avatarEl,
      title: editing ? `配置接口 · ${p.name}` : '添加 OpenAI 兼容接口',
      titleId: 'vision-editor-title',
      subtitle: managed ? '本机 Magpie 网关服务 · 只保存在本机' : '支持云端服务商与本机 OpenAI 兼容网关',
      restoreFocus: options.restoreFocus || document.activeElement,
      onBack: pendingChain ? () => returnOrClose(null) : null,
      onClose: () => { if (pendingChain) returnOrClose(null); else closeSheetModal({restoreFocus: true}); },
      onEnter: e => {
        if (e.target && e.target.matches('input') && !e.target.closest('.pick-manual') && e.target.type !== 'checkbox') {
          e.preventDefault();
          doSave();
        }
      },
      closePopovers: () => {
        if (!basePopEl.hidden) { basePopEl.hidden = true; setToggle(baseToggle, false); return true; }
        if (visPicker.isOpen()) { visPicker.close(); return true; }
        if (trPicker.isOpen()) { trPicker.close(); return true; }
        return false;
      },
      bodyNodes: [hiddenId, baseGroup, nameGroup, keyGroup, roleGroup, testRow, saveHint],
      footerLeft,
      footerRight: [cancelBtn, saveBtn],
      initialFocus: managed ? nameInput : baseInput
    });
  }

  /* ── Provider Ledger List Rendering ── */
  function renderProviderRow(p) {
    const conn = visionProviderStatus(p);
    const host = stripScheme(p.api_base);
    const metaDesc = p.managed
      ? (host ? 'Magpie 本机接入' : 'Magpie 本机接入（当前未连接）')
      : (p.has_api_key ? '已保存密钥' : isLoopbackBase(p.api_base) ? '本机免密接入' : '未填写密钥');

    const pdfMode = typeof settingsStore !== 'undefined' ? settingsStore.currentPdfParseMode : 'auto';
    const currentVisionId = pdfMode === 'vision' ? (preferredVisionProvider()?.id || '') : '';
    const tr = global.MEFinder.textTranslation?.summary?.();
    const trCurrentId = (tr?.enabled && tr?.configured) ? (tr.provider_id || '') : (global.MEFinder.textTranslation?.currentProvider?.() || '');

    const roleChips = [];
    if (p.model) {
      const curVis = p.id === currentVisionId;
      roleChips.push(el('span', 'role-chip' + (curVis ? ' is-current' : ''), null, null,
        el('span', 'role-chip-label', '视觉解析'),
        el('code', '', p.model),
        curVis && el('span', 'role-badge', '当前')));
    }
    if (p.text_model) {
      const curTr = p.id === trCurrentId;
      roleChips.push(el('span', 'role-chip' + (curTr ? ' is-current' : ''), null, {data: {translationProvider: p.id}},
        el('span', 'role-chip-label', '文本翻译'),
        el('code', '', p.text_model),
        el('span', 'role-badge', '当前', {hidden: !curTr, data: {currentLabel: ''}})));
    }

    const switchInput = el('input', '', null, {
      type: 'checkbox', checked: !!p.enabled,
      data: {actionChange: 'quickToggleVisionProvider', providerId: p.id},
      attrs: {role: 'switch', 'aria-label': `${p.enabled ? '停用' : '启用'} ${p.name}`}
    });

    return el('div', 'settings-provider-row' + (p.enabled ? '' : ' is-paused'), null, {data: {providerId: p.id}},
      el('div', 'entity-main', null, null,
        brandAvatarNode(p, false),
        el('div', 'entity-copy', null, null,
          el('div', 'entity-title-line', null, null,
            el('strong', '', p.name),
            statusPillNode(conn.label, conn.tone)),
          el('div', 'entity-meta-line', null, null,
            host ? el('code', '', host) : null,
            (host && metaDesc ? ' · ' : '') + metaDesc),
          roleChips.length ? el('div', 'entity-roles', null, null, ...roleChips) : null)),
      el('div', 'entity-controls', null, null,
        el('button', 'action-btn sm quiet', '检测', {
          type: 'button', data: {action: 'testVisionProvider', providerId: p.id},
          attrs: {'aria-label': '检测 ' + p.name}
        }),
        el('button', 'action-btn sm', '配置接口', {
          type: 'button', data: {action: 'editVisionProvider', providerId: p.id},
          attrs: {'aria-label': '配置接口 ' + p.name}
        }),
        el('span', 'controls-divider', null, {attrs: {'aria-hidden': 'true'}}),
        el('label', 'ui-switch', null, {title: p.enabled ? '停用这个接口' : '启用这个接口'},
          switchInput,
          el('span', 'ui-switch-track', null, {attrs: {'aria-hidden': 'true'}}))));
  }

  function renderVisionProviders() {
    const list = byId('vision-provider-list'), count = byId('vision-provider-count');
    const status = byId('vision-config-status');
    const ready = configuredVisionProviders(), providers = allProviders();
    const readyText = providers.filter(p => p.enabled && p.text_configured).length;
    if (count) {
      count.className = 'settings-subhead-meta' + (ready.length || readyText ? ' is-ready' : '');
      count.textContent = providers.length ? `已配置 ${providers.length} 个` : '尚未配置';
    }
    if (status) { status.className = 'settings-subhead-meta'; status.textContent = ''; }
    if (list) {
      if (!providers.length) {
        const addEmpty = el('button', 'action-btn sm primary', '+ 添加接口', {type: 'button', data: {action: 'templateClick143'}});
        list.replaceChildren(el('div', 'ledger-empty', null, null,
          el('div', 'ledger-empty-copy', null, null,
            el('strong', '', '尚未添加自定义 API'),
            el('small', '', 'MinerU 会继续作为默认解析服务；点击右侧「+ 添加接口」可绑定自定义视觉或文本翻译模型')),
          addEmpty));
      } else {
        list.replaceChildren(...providers.map(p => renderProviderRow(p)));
      }
      syncTranslationBadge();
      global.MEFinder.textTranslation?.renderCurrentProvider?.();
    }
    renderActiveChain();
    global.MEFinder.updateApiSettingsStatus?.();
    syncImportVisionProviders();
    global.MEFinder.imports?.renderQueue?.();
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
      renderActiveChain();
      showToast('读取自定义 API 配置失败：' + e.message);
    }
  }

  function startAddVisionProvider() {
    if (writePending) return;
    setSettingsSection('api-settings', true);
    openProviderModal(null, {restoreFocus: byId('vision-add-provider') || document.activeElement});
  }

  function editVisionProvider(trigger) {
    const p = findProvider(trigger?.dataset?.providerId);
    if (!p || writePending) return;
    openProviderModal(p.id, {restoreFocus: trigger});
  }

  /* ── 增删改查 & 测连 & 自动回退 ── */
  async function quickToggleVisionProvider(toggle) {
    const p = findProvider(toggle.dataset.providerId);
    if (!p) return;
    if (writePending) { toggle.checked = !!p.enabled; return; }
    const enabled = toggle.checked;
    toggle.disabled = true;
    try {
      await saveVisionConfiguration({
        action: 'save_provider',
        provider: {id: p.id, name: p.name, api_base: p.api_base, model: p.model, text_model: p.text_model || '', enabled}
      });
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
    if (activeProviderSave) return activeProviderSave();
    const btn = byId('vision-save-provider');
    if (btn) btn.click();
  }

  async function deleteVisionProvider(button, onDeletedCallback) {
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
      renderVisionProviders();
      if (typeof onDeletedCallback === 'function') {
        onDeletedCallback(null);
      } else {
        closeSheetModal({restoreFocus: false});
        focusQuiet(byId('vision-add-provider'));
      }
      showToast(`已删除「${p.name}」`, 'success');
    } catch (e) {
      showToast('删除接口失败：' + e.message, 'danger');
    } finally {
      if (document.body.contains(button)) {
        button.removeAttribute('aria-disabled');
        button.textContent = '删除接口';
      }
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
    const provider = preferredVisionProvider() || providers[0] || null;
    const previous = !!parserStore.visionConfig.auto_fallback_from_mineru;
    if (writePending) { if (toggle) toggle.checked = previous; return; }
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
      const tpl = byId('local-gateway-presets');
      gatewayRules = tpl ? Array.from(tpl.content.querySelectorAll('button'), opt => ({
        base: opt.dataset.value, name: opt.textContent.trim(),
        icon: opt.textContent.includes('Magpie') ? 'magpie.png' : '', gateway: true
      })) : [];
    },
    load: loadVisionProviders, render: renderVisionProviders, renderActiveChain, syncTranslationBadge,
    brandIconForId: brandIconInfo, brandAvatarNode, statusPillNode,
    isLoopbackBase, catalogCacheEntry, ensureProviderCatalog, collectProviderModels, buildPickList,
    openSheetModal, closeSheetModal, handleModalEscape, openChainModal, openProviderModal,
    configured: configuredVisionProviders,
    selectedRecoveryProviderId: () => byId(RECOVERY_SELECT)?.dataset.value || '',
    syncRecoveryProvider: syncImportRecoveryProvider, positionImportMenu: positionImportVisionMenu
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
  MEFinderActions.register('toggleHeroFallback', (e, t) => setVisionAutoFallback(t.checked));

  global.toggleVisionBaseList = toggleVisionBaseList;
  global.toggleImportRecoveryProvider = toggleImportRecoveryProvider;
  global.toggleImportVisionProvider = toggleImportVisionProvider;
  global.importVisionTriggerKeydown = importVisionTriggerKeydown;
  global.startAddVisionProvider = startAddVisionProvider;
  global.saveVisionProvider = saveVisionProvider;
  global.setVisionAutoFallback = setVisionAutoFallback;

  if (typeof module !== 'undefined' && module.exports) {
    Object.assign(module.exports, {
      defaultVisionProviderName,
      collectProviderModels,
      isLoopbackBase,
      setVisionNameAutoValue: v => { visionNameAutoValue = v; }
    });
  }
}(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this)));
