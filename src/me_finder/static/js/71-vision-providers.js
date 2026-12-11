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
  const MONO_DARK = Object.fromEntries(['openai.svg', 'grok.svg', 'groq.svg', 'mineru.svg', 'zai.svg', 'xai.svg', 'vercel.svg',
    'nebius.svg', 'longcat.svg', 'mimocode.svg', 'gmicloud.svg', 'kilo.svg', 'opencode.svg', 'ollama.svg',
    'lmstudio.svg', 'omlx.svg', 'llamacpp.svg'].map(name => [name, 'a2-mono-dark']));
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
    const preset = !managed && provider && provider.preset_id
      ? presetList().find(x => x.id === provider.preset_id) : null;
    const brand = managed
      ? {name: provider.name || 'Magpie', icon: 'magpie.png', iconBg: ''}
      : preset
        ? {name: preset.name, icon: preset.icon, iconBg: preset.icon === 'kimi-color.svg' || preset.icon === 'openrouter-color.svg' ? 'var(--brand-dark-plate)' : ''}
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
    if (typeof activeAliasClose === 'function') activeAliasClose();
    if (options.restoreFocus !== false && target && document.body.contains(target)) {
      focusQuiet(target);
    }
  }

  function handleModalEscape() {
    if (typeof activeAliasClose === 'function') { activeAliasClose(); return true; }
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
      const footnote = byId('api-translation-footnote');
      if (footnote) footnote.hidden = !provider;
    }
  }

  /* ── 供应商目录（移植自 Magpie 预设）与模型池 ── */
  function presetList() {
    return Array.isArray(global.MEFinderVisionPresets) ? global.MEFinderVisionPresets : [];
  }

  function presetFor(p) {
    const list = presetList();
    if (!p) return null;
    if (p.preset_id) return list.find(x => x.id === p.preset_id) || null;
    if (p.managed) return list.find(x => x.id === 'magpie') || null;
    const base = trimSlash(p.api_base || '').toLowerCase();
    if (!base) return null;
    return list.find(x => trimSlash(x.base).toLowerCase() === base
      || (x.regions || []).some(r => trimSlash(r.base).toLowerCase() === base)) || null;
  }

  /* 一个服务商对外提供的模型：「仅所选」取勾选项，「全部提供」取整份清单。 */
  function poolModelIds(p) {
    if (!p) return [];
    const picked = Array.isArray(p.enabled_models) && p.enabled_models.length
      ? p.enabled_models : [p.model, p.text_model].filter(Boolean);
    const ids = p.model_mode === 'all' ? [...(p.catalog_models || []), ...picked] : picked;
    return Array.from(new Set(ids.filter(Boolean)));
  }

  const modelLabel = (p, id) => (p && p.model_names && p.model_names[id]) || id;
  const poolProviders = () => allProviders().filter(p => p.enabled && poolModelIds(p).length
    && (p.pool_configured || p.configured || p.text_configured));

  /* ── 本地语种 OCR 状态：决定自动流程里本机步骤在哪、是否亮起 ── */
  const LOCAL_OCR_ENGINES = [
    {id: 'ndlocr-lite', label: '日文 OCR', lang: '日'},
    {id: 'ndlkotenocr-lite', label: '古籍 OCR', lang: '古'}
  ];

  function localOcrState() {
    const cfg = parserStore.localOCRConfig;
    const managed = {};
    ((cfg && cfg.installer && cfg.installer.engines) || []).forEach(e => { managed[e.provider_id] = e; });
    const items = LOCAL_OCR_ENGINES.map(def => {
      const eng = ((cfg && cfg.engines) || []).find(e => e.provider_id === def.id) || {};
      const installed = !!((managed[def.id] && managed[def.id].managed) || eng.configured);
      return {...def, installed, enabled: installed && !!eng.enabled};
    });
    return {
      items,
      on: items.filter(i => i.enabled),
      installedOff: items.filter(i => i.installed && !i.enabled)
    };
  }

  function currentRoutes() {
    const cfg = parserStore.visionConfig || {};
    const pdfMode = typeof settingsStore !== 'undefined' ? settingsStore.currentPdfParseMode : 'auto';
    const mineruReady = (parserStore.mineruAccounts || []).filter(a => a.enabled && a.configured);
    const vp = preferredVisionProvider();
    const pdf = pdfMode === 'vision' && vp && vp.model ? {provider: vp, model: vp.model} : null;
    const fbProvider = cfg.fallback_provider_id ? findProvider(cfg.fallback_provider_id) : null;
    const fbModel = fbProvider ? (cfg.fallback_model || fbProvider.model || '') : '';
    const fb = cfg.auto_fallback_from_mineru && fbProvider && fbModel ? {provider: fbProvider, model: fbModel} : null;
    const tr = global.MEFinder.textTranslation?.summary?.() || {};
    const trProvider = tr.provider_id ? findProvider(tr.provider_id) : null;
    const trans = trProvider && trProvider.enabled && trProvider.text_model
      ? {provider: trProvider, model: trProvider.text_model, off: tr.enabled === false} : null;
    return {pdfMode, mineruReady, pdf, fb, trans};
  }

  function consumerTrigger(kind, route, emptyText, ariaLabel) {
    let kids;
    if (route && route.mineru) {
      kids = [brandAvatarNode({isMineru: true}, true), el('span', 'rt-label', 'MinerU 云解析'),
        el('span', 'tier-badge is-free', '免费')];
    } else if (route) {
      kids = [brandAvatarNode(route.provider, true), el('span', 'rt-label', modelLabel(route.provider, route.model)),
        el('span', 'rt-note', route.provider.name)];
    } else {
      kids = [el('span', 'rt-label', emptyText)];
    }
    const btn = el('button', 'rt-cond', null, {
      type: 'button', data: {consumer: kind},
      attrs: {'aria-haspopup': 'dialog', 'aria-label': ariaLabel}
    }, ...kids, svgEl(['m6 8 4 4 4-4'], 'chev'));
    btn.addEventListener('click', () => openConsumerPop(kind, btn));
    return btn;
  }

  function stepNode(num, mod, title, badge, bodyNodes, opNodes) {
    return el('div', 'step' + (mod ? ' ' + mod : ''), null, null,
      el('span', 'step-num', num),
      el('div', 'step-body', null, null,
        el('div', 'step-top', null, null, el('span', 'step-title', title), badge),
        ...bodyNodes.filter(Boolean)),
      opNodes && opNodes.length ? el('div', 'step-ops', null, null, ...opNodes) : null);
  }

  function openLocalEngines() {
    global.showSettingsCategory?.('local-ocr-settings');
    global.loadLocalOCRConfig?.();
  }

  async function enableInstalledLocalOcr(items, button) {
    if (button) button.disabled = true;
    try {
      for (const item of items) {
        const resp = await MEFinderApi.fetch('/api/local-ocr', jsonPost({action: 'update_engine', provider_id: item.id, enabled: true}));
        const data = await resp.json();
        if (!resp.ok || data.error) throw new Error(data.error || '启用失败');
      }
      await global.loadLocalOCRConfig?.();
      showToast('已启用本地语种 OCR，自动流程已调整', 'success');
    } catch (err) {
      showToast('启用失败：' + err.message, 'danger');
    } finally {
      if (button) button.disabled = false;
      renderActiveChain();
    }
  }

  /* ── 自动解析流程：本机 OCR 启用后自动前移，未启用时作为可选第 4 步 ── */
  function renderActiveChain() {
    const card = byId('active-chain-card');
    if (!card) return;
    const routes = currentRoutes();
    const ocr = localOcrState();
    const localFirst = ocr.on.length > 0;
    const fbOn = !!routes.fb;
    const hasVisionPool = poolProviders().length > 0;
    const ready = !!routes.pdf || routes.mineruReady.length > 0 || localFirst
      || ['mineru-local', 'paddleocr-local', 'general-local-model'].includes(routes.pdfMode);

    const head = el('div', 'section-card-head', null, null,
      el('div', 'section-card-head-copy', null, null,
        el('span', 'settings-section-title', '自动解析流程'),
        el('span', 'settings-section-note', '导入 PDF 时按顺序自动执行，可点任一步的模型直接更换')),
      statusPillNode(ready ? '流程就绪' : '待配置解析服务', ready ? 'is-ready' : 'is-warning'));

    const nativeStep = stepNode('1', 'is-done', '原生文字层', el('span', 'tier-badge is-free', '本机'),
      [el('p', 'step-desc', '有可选中文字的 PDF 直接提取，不上传、不消耗额度。')]);

    const branchChips = ocr.items.filter(i => i.installed).map(i =>
      el('span', 'branch-chip' + (i.enabled ? '' : ' is-muted'), null, null,
        el('span', 'branch-lang', i.lang), i.label + (i.enabled ? '' : '（未启用）')));
    const manageBtn = el('button', 'action-btn link-quiet', '管理', {type: 'button'});
    manageBtn.addEventListener('click', openLocalEngines);
    const localStep = stepNode('2', '', '语种分流', el('span', 'tier-badge is-free', '自动 · 本地优先'), [
      el('p', 'step-desc', '识别文献语种；命中下列语种的扫描件先在本机识别，不上传。'),
      el('div', 'branch', null, null,
        el('div', 'branch-head', '命中即走本机'),
        el('div', 'branch-items', null, null, ...branchChips, manageBtn),
        el('div', 'branch-note', '其余语种，以及本机识别失败的页面，进入下一步。'))
    ]);

    const mainNum = localFirst ? '3' : '2';
    const mainRoute = routes.pdf || {mineru: true};
    const mineruNote = !routes.pdf
      ? el('p', 'step-desc', routes.mineruReady.length ? `${routes.mineruReady.length} 个 MinerU 账号可用，默认优先。` : '尚未配置 MinerU 账号，可在下方添加；也可改选模型服务商的模型。')
      : el('p', 'step-desc', '使用所选模型逐页转写。');
    const mainStep = stepNode(mainNum, '', '在线主力解析', null, [
      mineruNote,
      consumerTrigger('pdf', mainRoute, '选择解析引擎', '更换在线主力解析')
    ]);

    const fbNum = localFirst ? '4' : '3';
    const fbSwitch = el('label', 'ui-switch', null, {title: fbOn ? '关闭自动兜底' : '开启自动兜底'},
      el('input', '', null, {
        id: 'vision-auto-fallback', type: 'checkbox', checked: fbOn, disabled: !hasVisionPool,
        data: {actionChange: 'toggleHeroFallback'},
        attrs: {role: 'switch', 'aria-label': '在线主力失败后自动切换'}
      }),
      el('span', 'ui-switch-track', null, {attrs: {'aria-hidden': 'true'}}));
    const fbStep = stepNode(fbNum, fbOn ? '' : 'is-off', '在线失败兜底', null, [
      fbOn ? consumerTrigger('fallback', routes.fb, '选择兜底模型', '更换失败兜底模型')
        : el('p', 'step-desc', hasVisionPool ? '已关闭 · 主力失败时直接提示，不自动切换。' : '尚未添加模型服务商，添加后可在此启用。')
    ], [fbSwitch]);

    const steps = [nativeStep];
    if (localFirst) steps.push(localStep);
    steps.push(mainStep, fbStep);
    if (!localFirst) {
      const ops = [];
      if (ocr.installedOff.length) {
        const enable = el('button', 'action-btn sm primary', '一键启用', {type: 'button'});
        enable.addEventListener('click', () => enableInstalledLocalOcr(ocr.installedOff, enable));
        ops.push(enable);
      }
      const install = el('button', 'action-btn sm', ocr.installedOff.length ? '管理' : '安装本地引擎', {type: 'button'});
      install.addEventListener('click', openLocalEngines);
      ops.push(install);
      steps.push(stepNode('4', 'is-optional is-dashed', '本地语种解析', el('span', 'badge optional', '可选'), [
        el('p', 'step-desc', ocr.installedOff.length
          ? '已安装本地 OCR，启用后日文、古籍扫描件会先在本机识别。'
          : '日文、古籍扫描件可在本机识别，不上传、不消耗额度；安装并启用后会自动排到在线解析之前。')
      ], ops));
    }

    const trRoute = routes.trans;
    const transRow = el('div', 'pref-row', null, null,
      el('div', 'pref-who', null, null,
        el('span', 'pref-name', '文本翻译'),
        el('span', 'pref-sub', trRoute && trRoute.off ? '翻译开关已关闭，选择模型后自动开启' : '阅读页划词与全文翻译使用')),
      consumerTrigger('translation', trRoute, hasVisionPool ? '选择翻译模型' : '先添加模型服务商', '更换文本翻译模型'));

    const mineruLocalOn = !!(parserStore.mineruLocalConfig && parserStore.mineruLocalConfig.enabled);
    const foot = el('div', 'card-foot', null, null,
      el('span', 'card-foot-left', `导入页手动引擎：本地 MinerU ${mineruLocalOn ? '已启用' : '未启用'} · 自选模型 ${poolProviders().length} 个服务商`),
      (() => {
        const b = el('button', 'action-btn link-quiet', '管理本地引擎 →', {type: 'button'});
        b.addEventListener('click', openLocalEngines);
        return b;
      })());

    card.replaceChildren(head, el('div', 'pipeline', null, null, ...steps), transRow, foot);
    global.MEFinder.syncLocalEnginesNav?.();
  }

  /* ── 浮层选择器：从所有已启用服务商的模型里选一个（Magpie .pop.model-picker） ── */
  let consumerPop = null;

  function closeConsumerPop() {
    if (!consumerPop) return false;
    const {node, trigger, onDoc, onKey} = consumerPop;
    document.removeEventListener('pointerdown', onDoc, true);
    document.removeEventListener('keydown', onKey, true);
    node.remove();
    trigger.classList.remove('open');
    trigger.setAttribute('aria-expanded', 'false');
    consumerPop = null;
    return true;
  }

  function placeConsumerPop(pop, trigger) {
    const r = trigger.getBoundingClientRect();
    const vw = window.innerWidth, vh = window.innerHeight, m = 12;
    const w = Math.min(380, vw - m * 2);
    pop.style.width = w + 'px';
    const h = Math.min(pop.offsetHeight || 400, 400);
    const below = vh - r.bottom - m, above = r.top - m;
    const up = below < Math.min(h, 300) && above > below;
    pop.style.left = Math.max(m, Math.min(r.left, vw - w - m)) + 'px';
    pop.style.maxHeight = Math.max(180, (up ? above : below) - 6) + 'px';
    if (up) { pop.style.top = 'auto'; pop.style.bottom = (vh - r.top + 6) + 'px'; pop.style.transformOrigin = 'bottom left'; }
    else { pop.style.bottom = 'auto'; pop.style.top = (r.bottom + 6) + 'px'; pop.style.transformOrigin = 'top left'; }
  }

  function openConsumerPop(kind, trigger) {
    if (writePending) return;
    const wasOpen = consumerPop && consumerPop.trigger === trigger;
    closeConsumerPop();
    if (wasOpen) return;
    const root = byId('consumer-pop-root');
    if (!root) return;
    const routes = currentRoutes();
    const current = kind === 'pdf' ? routes.pdf : kind === 'fallback' ? routes.fb : routes.trans;
    const input = el('input', '', null, {type: 'search', placeholder: '筛选模型或服务商…', attrs: {'aria-label': '筛选模型', autocomplete: 'off'}});
    const list = el('div', 'pop-list', null, {attrs: {role: 'listbox'}});
    const pop = el('div', 'pop is-entering', null, {attrs: {role: 'dialog', 'aria-label': '选择模型'}},
      el('div', 'pop-search', null, null, input), list);

    const choose = choice => applyConsumerChoice(kind, choice);
    const option = (kids, selected, choice) => {
      const b = el('button', 'pop-opt' + (selected ? ' is-selected' : ''), null, {
        type: 'button', attrs: {role: 'option', 'aria-selected': String(!!selected)}
      }, ...kids);
      b.addEventListener('click', () => choose(choice));
      return b;
    };
    const renderList = () => {
      const q = input.value.trim().toLowerCase();
      const nodes = [];
      if (kind === 'fallback') {
        nodes.push(option([el('span', 'pop-opt-main', '不自动兜底')], !current, {off: true}));
      }
      if (kind === 'pdf' && (!q || 'mineru 云解析 免费'.includes(q))) {
        nodes.push(el('div', 'pop-group', '默认'));
        nodes.push(option([brandAvatarNode({isMineru: true}, true), el('span', 'pop-opt-main', 'MinerU 云解析'),
          el('span', 'pop-opt-note', '免费')], !current, {mineru: true}));
      }
      poolProviders().forEach(p => {
        const rows = poolModelIds(p).filter(id => !q || (id + ' ' + modelLabel(p, id) + ' ' + p.name).toLowerCase().includes(q));
        if (!rows.length) return;
        nodes.push(el('div', 'pop-group', p.name));
        rows.forEach(id => nodes.push(option(
          [brandAvatarNode(p, true), el('span', 'pop-opt-main', modelLabel(p, id))],
          !!current && current.provider.id === p.id && current.model === id, {provider: p, model: id})));
      });
      if (nodes.length <= (kind === 'fallback' ? 1 : 0)) {
        nodes.push(el('div', 'pop-group', poolProviders().length ? '没有匹配的模型' : '还没有可选模型，先在下方「模型服务商」添加并勾选模型'));
      }
      list.replaceChildren(...nodes);
    };
    input.addEventListener('input', renderList);
    renderList();
    root.appendChild(pop);
    placeConsumerPop(pop, trigger);
    trigger.classList.add('open');
    trigger.setAttribute('aria-expanded', 'true');
    const onDoc = e => { if (!pop.contains(e.target) && !trigger.contains(e.target)) closeConsumerPop(); };
    const onKey = e => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closeConsumerPop(); trigger.focus(); } };
    document.addEventListener('pointerdown', onDoc, true);
    document.addEventListener('keydown', onKey, true);
    consumerPop = {node: pop, trigger, onDoc, onKey};
    focusQuiet(input);
  }

  function saveProviderBinding(p, patch) {
    return saveVisionConfiguration({
      action: 'save_provider',
      provider: {
        id: p.id, name: p.name, api_base: p.api_base, api_key: '',
        model: p.model || '', text_model: p.text_model || '', enabled: true, ...patch
      }
    });
  }

  async function applyConsumerChoice(kind, choice) {
    closeConsumerPop();
    if (writePending) return;
    try {
      if (kind === 'pdf') {
        if (choice.mineru) {
          await MEFinderApi.postJSON('/api/preferences', {pdf_parse_mode: 'auto'});
          if (typeof settingsStore !== 'undefined') settingsStore.currentPdfParseMode = 'auto';
        } else {
          const p = choice.provider;
          if (p.model !== choice.model) await saveProviderBinding(p, {model: choice.model});
          await saveVisionConfiguration({action: 'save_policy', provider_id: p.id});
          await MEFinderApi.postJSON('/api/preferences', {pdf_parse_mode: 'vision'});
          if (typeof settingsStore !== 'undefined') settingsStore.currentPdfParseMode = 'vision';
        }
        global.MEFinder.imports?.renderPdfParseMode?.();
      } else if (kind === 'fallback') {
        await saveVisionConfiguration(choice.off
          ? {action: 'save_policy', auto_fallback_from_mineru: false}
          : {action: 'save_policy', auto_fallback_from_mineru: true,
            fallback_provider_id: choice.provider.id, fallback_model: choice.model});
      } else {
        const p = choice.provider;
        if (p.text_model !== choice.model) await saveProviderBinding(p, {text_model: choice.model});
        await MEFinderApi.postJSON('/api/text-translation', {enabled: true, mode: 'bound', provider_id: p.id});
        await global.MEFinder.textTranslation?.load?.();
      }
      renderVisionProviders();
      showToast('已更新', 'success');
    } catch (err) {
      renderVisionProviders();
      showToast('保存失败：' + err.message, 'danger');
    }
  }

  /* 旧入口保留：其他模块（如 MinerU 账号弹窗）仍可按用途唤起浮层选择器。 */
  function openChainModal(kind) {
    const trigger = document.querySelector(`[data-consumer="${kind}"]`);
    if (trigger) openConsumerPop(kind, trigger);
  }

  /* ── 模型设置（显示名）二级弹窗 ── */
  let activeAliasClose = null;

  function openModelAliasModal(ids, names, labelOf, onDone) {
    const host = byId('model-alias-modal');
    if (!host) return;
    const draft = {...names};
    const rows = ids.map(id => {
      const field = el('input', '', null, {
        type: 'text', value: names[id] || '', placeholder: labelOf(id),
        attrs: {'aria-label': '显示名 ' + id, maxlength: '80', spellcheck: 'false'}
      });
      field.addEventListener('input', () => {
        const v = field.value.trim();
        if (v) draft[id] = v; else delete draft[id];
      });
      return el('div', 'mname-card', null, null, el('div', 'mname-top', null, null, el('code', '', id), field));
    });
    const onBackdrop = e => { if (e.target === host) close(); };
    function close() {
      host.removeEventListener('click', onBackdrop);
      host.hidden = true;
      host.replaceChildren();
      activeAliasClose = null;
    }
    const closeBtn = el('button', 'sheet-close', null, {type: 'button', attrs: {'aria-label': '关闭'}}, svgEl(['m5 5 10 10', 'm15 5-10 10']));
    closeBtn.addEventListener('click', close);
    const cancel = el('button', 'action-btn sm', '取消', {type: 'button'});
    cancel.addEventListener('click', close);
    const done = el('button', 'action-btn sm primary', '完成', {type: 'button'});
    done.addEventListener('click', () => { close(); onDone(draft); });
    host.replaceChildren(el('div', 'msheet-box', null, {attrs: {role: 'dialog', 'aria-modal': 'true', 'aria-label': '模型设置'}},
      el('div', 'msheet-head', null, null, el('strong', '', '模型设置'), closeBtn),
      el('div', 'msheet-body', null, null,
        el('p', 'models-hint', '给模型起个好记的显示名；留空则显示原始模型 ID。'),
        ...(rows.length ? rows : [el('p', 'models-hint', '先勾选要启用的模型。')])),
      el('div', 'sheet-footer', null, null, el('span'), el('div', 'sheet-footer-right', null, null, cancel, done))));
    host.hidden = false;
    host.addEventListener('click', onBackdrop);
    activeAliasClose = close;
    focusQuiet(rows.length ? host.querySelector('input') : done);
  }

  /* ── 服务商配置：选择启用哪些模型（Magpie 模型池），不再逐用途填模型 ── */
  function openProviderModal(providerId, options = {}) {
    if (writePending) return;
    const p = providerId ? findProvider(providerId) : null;
    const editing = !!p;
    const managed = !!p?.managed;
    const preset = editing ? presetFor(p)
      : (options.preset ? presetList().find(x => x.id === options.preset) || null : null);
    visionNameAutoValue = '';

    const regions = preset?.regions || [];
    const regionByBase = editing && !p.region_id
      ? regions.find(r => trimSlash(r.base) === trimSlash(p.api_base || ''))?.id : '';
    const st = {
      regionId: (editing ? (p.region_id || regionByBase) : '') || regions[0]?.id || '',
      mode: p?.model_mode === 'all' ? 'all' : 'picked',
      enabled: new Set(),
      catalog: [],
      names: {...(p?.model_names || {})},
      filter: ''
    };
    const regionOf = id => regions.find(r => r.id === id) || null;
    const presetNames = {};
    (preset?.catalog || []).forEach(m => { presetNames[m.id] = m.name; });
    const baseCatalogIds = () => {
      const r = regionOf(st.regionId);
      return r && Array.isArray(r.catalog) ? r.catalog.slice() : (preset?.catalog || []).map(m => m.id);
    };
    if (editing) {
      const seed = p.enabled_models && p.enabled_models.length ? p.enabled_models : [p.model, p.text_model].filter(Boolean);
      seed.forEach(m => st.enabled.add(m));
      st.catalog = Array.from(new Set([...(p.catalog_models || []), ...seed]));
    } else {
      st.catalog = baseCatalogIds();
      if (st.catalog.length) st.enabled.add(st.catalog[0]);
    }
    const allIds = () => Array.from(new Set([...st.catalog, ...st.enabled]));
    const chipLabel = id => st.names[id] || presetNames[id] || id;
    const markDirty = () => { global.markSettingsSectionDirty?.('vision-save-hint'); };

    const initialBase = editing ? (p.api_base || '') : (regionOf(st.regionId)?.base || preset?.base || '');
    const hiddenId = el('input', '', null, {id: 'vision-provider-id', type: 'hidden', value: p?.id || ''});
    const baseInput = el('input', 'settings-input settings-input--mono', null, {
      id: 'vision-api-base', type: 'url', value: initialBase, readOnly: managed,
      placeholder: 'https://api.example.com/v1', attrs: {spellcheck: 'false', autocomplete: 'off'}
    });
    const nameInput = el('input', 'settings-input', null, {
      id: 'vision-provider-name', type: 'text', value: p?.name || preset?.name || '',
      placeholder: '例如：通义千问 / 本机网关'
    });
    if (!editing && preset) visionNameAutoValue = preset.name;
    const keyInput = el('input', 'settings-input settings-input--mono', null, {
      id: 'vision-api-key', type: 'password', value: '',
      placeholder: p?.has_api_key ? '留空则沿用当前已保存的 API Key' : 'sk-...（本机网关可留空）',
      attrs: {spellcheck: 'false', autocomplete: 'off'}
    });

    const segsHost = el('div', 'segs', null, {attrs: {role: 'group', 'aria-label': '节点与套餐'}});
    const renderSegs = () => segsHost.replaceChildren(...regions.map(r => {
      const on = r.id === st.regionId;
      const b = el('button', 'seg-opt' + (on ? ' on' : ''), r.name, {type: 'button', attrs: {'aria-pressed': String(on)}});
      b.addEventListener('click', () => {
        if (on) return;
        st.regionId = r.id;
        baseInput.value = r.base;
        st.catalog = Array.from(new Set([...baseCatalogIds(), ...st.enabled]));
        markDirty();
        renderSegs();
        renderChips();
      });
      return b;
    }));

    const chipHost = el('div', 'mchips', null, {attrs: {role: 'group', 'aria-label': '模型列表'}});
    const modelHint = el('p', 'models-hint', '', {attrs: {role: 'status'}});
    const filterInput = el('input', 'models-filter', null, {type: 'search', placeholder: '筛选模型', attrs: {'aria-label': '筛选模型'}});
    const modeHost = el('div', 'models-seg', null, {attrs: {role: 'group', 'aria-label': '模型范围'}});
    const bulkHost = el('div', 'models-bulk');

    function renderChips() {
      const f = st.filter.trim().toLowerCase();
      const ids = allIds().filter(id => !f || (id + ' ' + chipLabel(id)).toLowerCase().includes(f));
      chipHost.replaceChildren(...(ids.length ? ids.map(id => {
        const on = st.mode === 'all' || st.enabled.has(id);
        const chip = el('button', 'mchip pick' + (on ? ' on' : ''), null, {
          type: 'button', title: id, disabled: st.mode === 'all', attrs: {'aria-pressed': String(on)}
        }, el('span', '', chipLabel(id)));
        chip.addEventListener('click', () => {
          if (st.enabled.has(id)) st.enabled.delete(id); else st.enabled.add(id);
          markDirty();
          renderChips();
        });
        return chip;
      }) : [el('span', 'models-hint', '暂无模型，可在下方添加，或点「重新获取模型」')]));
      modelHint.className = 'models-hint';
      modelHint.textContent = st.mode === 'all' ? `全部提供：共 ${allIds().length} 个模型都会出现在上方选择器里`
        : `已选 ${st.enabled.size} / ${allIds().length} 个；只有勾选的模型会出现在上方选择器里`;
      modeHost.replaceChildren(...[['picked', '仅所选'], ['all', '全部提供']].map(([key, label]) => {
        const b = el('button', st.mode === key ? 'on' : '', label, {type: 'button', attrs: {'aria-pressed': String(st.mode === key)}});
        b.addEventListener('click', () => { if (st.mode !== key) { st.mode = key; markDirty(); renderChips(); } });
        return b;
      }));
      const all = el('button', 'action-btn xs', '全选', {type: 'button', disabled: st.mode === 'all'});
      const none = el('button', 'action-btn xs', '全不选', {type: 'button', disabled: st.mode === 'all'});
      all.addEventListener('click', () => { allIds().forEach(id => st.enabled.add(id)); markDirty(); renderChips(); });
      none.addEventListener('click', () => { st.enabled.clear(); markDirty(); renderChips(); });
      bulkHost.replaceChildren(all, none);
    }
    filterInput.addEventListener('input', () => { st.filter = filterInput.value; renderChips(); });

    const addInput = el('input', '', null, {
      type: 'text', placeholder: '添加模型 ID', attrs: {'aria-label': '添加模型 ID', spellcheck: 'false', autocomplete: 'off'}
    });
    const addBtn = el('button', 'action-btn xs', '添加模型', {type: 'button'});
    const addModel = () => {
      const id = addInput.value.trim();
      if (!id) return focusQuiet(addInput);
      if (id.length > 160) return;
      if (!st.catalog.includes(id)) st.catalog.push(id);
      st.enabled.add(id);
      addInput.value = '';
      markDirty();
      renderChips();
    };
    addBtn.addEventListener('click', addModel);
    addInput.addEventListener('keydown', e => {
      if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); e.stopPropagation(); addModel(); }
    });
    const refetchBtn = el('button', 'action-btn xs', '重新获取模型', {id: 'vision-model-refresh', type: 'button'});
    const aliasBtn = el('button', 'action-btn xs', '模型设置', {type: 'button'});
    const testModelBtn = el('button', 'action-btn xs', '测试模型', {id: 'p-ed-test', type: 'button'});
    aliasBtn.addEventListener('click', () => openModelAliasModal(
      Array.from(st.mode === 'all' ? allIds() : st.enabled), st.names, chipLabel,
      next => { st.names = next; markDirty(); renderChips(); }));
    const mfoot = el('div', 'mfoot', null, null, addInput, addBtn, refetchBtn, testModelBtn, aliasBtn);

    const modelsGroup = el('div', 'field-group', null, null,
      el('div', 'field-label', null, null,
        el('span', 'field-label-left', '启用的模型', el('span', 'field-optional', '勾选后即可在上方各用途里选用'))),
      el('div', 'models-toolbar', null, null, modeHost, bulkHost, filterInput),
      chipHost, modelHint, mfoot);

    const managedHint = el('div', 'field-hint', '由本机 Magpie 托管接入；API 地址与密钥由 Magpie 统一管理', {
      id: 'vision-managed', hidden: !managed
    });
    const baseGroup = el('div', 'field-group', null, null,
      el('label', 'field-label', null, {attrs: {for: 'vision-api-base'}},
        el('span', 'field-label-left', 'API 地址', el('span', 'field-req', '*'))),
      baseInput, managedHint);
    const nameGroup = el('div', 'field-group', null, null,
      el('label', 'field-label', null, {attrs: {for: 'vision-provider-name'}},
        el('span', 'field-label-left', '显示名称', el('span', 'field-optional', '(可选)'))),
      nameInput);
    const keyGroup = el('div', 'field-group', null, {hidden: managed},
      el('label', 'field-label', null, {attrs: {for: 'vision-api-key'}}, el('span', 'field-label-left', 'API Key')),
      el('div', 'secret-wrap', null, null, keyInput, eyeToggleButton('vision-api-key', 'vision-key-toggle')));
    const regionGroup = regions.length > 1
      ? el('div', 'field-group', null, null,
        el('div', 'field-label', null, null, el('span', 'field-label-left', '节点 / 套餐')), segsHost)
      : null;

    const initConn = editing ? visionProviderStatus(p) : {label: '待配置', tone: ''};
    const testPill = statusPillNode(initConn.label, initConn.tone);
    testPill.id = 'p-ed-test-pill';
    const testRow = el('div', 'modal-test-row', null, null,
      el('div', 'modal-test-copy', null, null, el('span', 'modal-test-title', '接口状态'), testPill));
    const saveHint = el('div', 'field-hint is-error', '', {id: 'vision-save-hint', hidden: true, attrs: {role: 'alert'}});
    const showErr = (msg, target) => {
      saveHint.className = 'field-hint is-error';
      saveHint.textContent = msg;
      saveHint.hidden = false;
      if (target) focusQuiet(target);
    };

    const prunedNames = () => {
      const keep = new Set(allIds());
      return Object.fromEntries(Object.entries(st.names).filter(([id, label]) => keep.has(id) && label));
    };
    const getDraftPayload = () => ({
      id: hiddenId.value.trim(),
      name: nameInput.value.trim(),
      api_base: baseInput.value.trim(),
      api_key: keyInput.value.trim(),
      managed,
      model: p?.model || '',
      text_model: p?.text_model || '',
      enabled: editing ? !!p.enabled : true,
      preset_id: preset?.id || p?.preset_id || '',
      region_id: regions.length ? st.regionId : '',
      model_mode: st.mode,
      enabled_models: Array.from(st.enabled),
      catalog_models: allIds(),
      model_names: prunedNames()
    });

    baseInput.addEventListener('input', () => {
      const cur = nameInput.value.trim();
      if (!preset && (!cur || cur === visionNameAutoValue)) {
        visionNameAutoValue = visionBrandFromBase(baseInput.value.trim())?.name || '';
        nameInput.value = visionNameAutoValue;
      }
      markDirty();
      refreshHeaderVisual();
    });
    nameInput.addEventListener('input', () => { markDirty(); refreshHeaderVisual(); });
    keyInput.addEventListener('input', markDirty);

    const setTestState = (label, tone) => {
      testPill.className = 'status-pill' + (tone ? ' ' + tone : '');
      testPill.replaceChildren(el('span', 'status-dot', null, {attrs: {'aria-hidden': 'true'}}), label);
    };
    const setBusy = (btn, busy, idle) => { btn.disabled = busy; btn.textContent = busy ? '请稍候…' : idle; };

    refetchBtn.addEventListener('click', async () => {
      const d = getDraftPayload();
      saveHint.hidden = true;
      if (!managed && !d.api_base) return showErr('请先填写 API 地址', baseInput);
      if (!managed && !visionDraftHasUsableKey(d)) return showErr('请先填写 API Key', keyInput);
      setBusy(refetchBtn, true, '重新获取模型');
      modelHint.className = 'models-hint';
      modelHint.textContent = '正在读取接口可用模型…';
      try {
        const resp = await MEFinderApi.fetch('/api/vision-providers/models', jsonPost({
          provider: {id: d.id, name: d.name, api_base: d.api_base, api_key: d.api_key, managed}
        }));
        const data = await resp.json();
        if (!resp.ok || data.error) throw new Error(data.error || '获取模型失败');
        const ids = (data.models || []).map(m => m && typeof m.id === 'string' ? m.id.trim() : '').filter(Boolean)
          .sort((a, b) => a.localeCompare(b, undefined, {sensitivity: 'base'}));
        st.catalog = Array.from(new Set([...ids, ...st.enabled]));
        renderChips();
        modelHint.textContent = ids.length ? `已获取 ${ids.length} 个模型` : '接口没有返回模型，可手动添加模型 ID';
      } catch (err) {
        modelHint.className = 'models-hint is-error';
        modelHint.textContent = err.message + '；仍可手动添加模型 ID';
      } finally {
        if (document.body.contains(refetchBtn)) setBusy(refetchBtn, false, '重新获取模型');
      }
    });

    testModelBtn.addEventListener('click', async () => {
      const d = getDraftPayload();
      saveHint.hidden = true;
      if (!managed && !d.api_base) return showErr('请先填写 API 地址', baseInput);
      if (!managed && !visionDraftHasUsableKey(d)) return showErr('请先填写 API Key 再测试', keyInput);
      const target = Array.from(st.enabled)[0];
      if (!target) return showErr('请先勾选至少一个模型');
      setBusy(testModelBtn, true, '测试模型');
      setTestState(`正在测试 ${chipLabel(target)}…`, '');
      try {
        const resp = await MEFinderApi.fetch('/api/vision-providers/test', jsonPost({provider: {...d, model: '', text_model: target}}));
        const data = await resp.json();
        if (!resp.ok || !data.ok) {
          const bad = Object.values(data.checks || {}).find(c => !c.ok);
          throw new Error((bad && bad.error) || data.error || '测试失败');
        }
        setTestState(`${chipLabel(target)} 已连通 · ${data.latency_ms} ms`, 'is-ready');
      } catch (err) {
        setTestState(`连接失败 · ${err.message}`, 'is-danger');
      } finally {
        if (document.body.contains(testModelBtn)) setBusy(testModelBtn, false, '测试模型');
      }
    });

    const footerLeft = [];
    if (editing) {
      const delBtn = el('button', 'action-btn sm danger-quiet', '删除服务商', {id: 'p-ed-del', type: 'button', data: {providerId: p.id}});
      delBtn.addEventListener('click', () => deleteVisionProvider(delBtn, () => { closeSheetModal({restoreFocus: true}); return false; }));
      footerLeft.push(delBtn);
    }
    const cancelBtn = el('button', 'action-btn sm', '取消', {id: 'p-ed-cancel', type: 'button'});
    cancelBtn.addEventListener('click', () => closeSheetModal({restoreFocus: true}));

    const saveBtn = el('button', 'action-btn sm primary', editing ? '保存修改' : '保存服务商', {id: 'vision-save-provider', type: 'button'});
    const doSave = async () => {
      if (writePending) return;
      saveHint.hidden = true;
      const draft = getDraftPayload();
      if (!managed && !draft.api_base) return showErr('请先填写 API 地址', baseInput);
      if (!managed && !visionDraftHasUsableKey(draft)) return showErr('请填写 API Key', keyInput);
      if (st.mode === 'all' ? !allIds().length : !draft.enabled_models.length) {
        return showErr(st.mode === 'all' ? '还没有可提供的模型，请先获取或添加模型' : '请至少勾选一个模型');
      }
      draft.name = defaultVisionProviderName(draft.api_base, draft.name, visionNameAutoValue);
      nameInput.value = draft.name;
      const pool = new Set(st.mode === 'all' ? allIds() : draft.enabled_models);
      const model = pool.has(draft.model) ? draft.model : (draft.enabled_models[0] || allIds()[0] || '');
      const textModel = pool.has(draft.text_model) ? draft.text_model : '';
      const payloadProvider = {
        id: draft.id, name: draft.name, api_base: draft.api_base, api_key: draft.api_key,
        model, text_model: textModel, enabled: draft.enabled,
        preset_id: draft.preset_id, region_id: draft.region_id, model_mode: draft.model_mode,
        enabled_models: draft.enabled_models, catalog_models: draft.catalog_models, model_names: draft.model_names
      };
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
        showToast(editing ? '服务商配置已更新' : '服务商已添加', 'success');
        closeSheetModal({restoreFocus: true});
      } catch (err) {
        showErr('保存失败：' + err.message);
      } finally {
        if (document.body.contains(saveBtn)) { saveBtn.disabled = false; saveBtn.textContent = editing ? '保存修改' : '保存服务商'; }
      }
    };
    saveBtn.addEventListener('click', doSave);
    activeProviderSave = doSave;

    const avatarEl = brandAvatarNode(p || {name: preset?.name || '', api_base: initialBase, preset_id: preset?.id});
    function refreshHeaderVisual() {
      const titleEl = byId('vision-editor-title');
      const curName = nameInput.value.trim(), curBase = baseInput.value.trim();
      if (titleEl) titleEl.textContent = editing ? `配置服务商 · ${curName || p.name}` : `添加服务商 · ${curName || '自定义'}`;
      const nextAv = brandAvatarNode({name: curName, api_base: curBase, managed, preset_id: preset?.id || p?.preset_id});
      avatarEl.className = nextAv.className;
      avatarEl.style.cssText = nextAv.style.cssText;
      avatarEl.replaceChildren(...nextAv.childNodes);
    }

    if (regions.length > 1) renderSegs();
    renderChips();
    openSheetModal({
      compact: false,
      avatar: avatarEl,
      title: editing ? `配置服务商 · ${p.name}` : `添加服务商 · ${preset?.name || '自定义'}`,
      titleId: 'vision-editor-title',
      subtitle: managed ? '本机 Magpie 网关 · 只保存在本机' : '勾选要启用的模型；视觉解析、翻译等用途在页面顶部指定',
      restoreFocus: options.restoreFocus || document.activeElement,
      onClose: () => closeSheetModal({restoreFocus: true}),
      onEnter: e => {
        if (e.target === baseInput || e.target === nameInput || e.target === keyInput) {
          e.preventDefault();
          doSave();
        }
      },
      closePopovers: () => false,
      bodyNodes: [hiddenId, regionGroup, baseGroup, nameGroup, keyGroup, modelsGroup, testRow, saveHint].filter(Boolean),
      footerLeft,
      footerRight: [cancelBtn, saveBtn],
      initialFocus: managed ? nameInput : (editing || preset ? keyInput : baseInput)
    });
  }

  /* ── 供应商目录：57 家一页铺开，点击即进入配置 ── */
  const CATALOG_KINDS = [
    ['vendor', '供应商', '官方 API 直连'],
    ['relay', '中转与聚合', '一个密钥调用多家模型'],
    ['local', '本机', 'Ollama、LM Studio、本机网关等']
  ];
  const DARK_PLATE_ICONS = new Set(['kimi-color.svg', 'openrouter-color.svg']);

  function presetAvatar(pr) {
    const cls = ['mini-brand'];
    if (DARK_PLATE_ICONS.has(pr.icon)) cls.push('is-dark-plate');
    const img = brandImg(pr.icon, MONO_DARK[pr.icon] || (pr.icon === 'magpie.png' ? 'a2-magpie' : ''));
    return el('span', cls.join(' '), null, null, img);
  }

  function renderCatalog() {
    const host = byId('catalog-sections');
    if (!host) return;
    const q = (byId('cat-q')?.value || '').trim().toLowerCase();
    const have = new Set(allProviders().map(p => presetFor(p)?.id).filter(Boolean));
    const nodes = [];
    CATALOG_KINDS.forEach(([kind, name, hint]) => {
      const rows = presetList().filter(pr => pr.kind === kind
        && (!q || [pr.name, pr.base, pr.search || ''].join(' ').toLowerCase().includes(q)));
      if (!rows.length) return;
      nodes.push(el('div', 'catalog-kind', null, null, el('b', '', name), el('span', '', hint)));
      nodes.push(el('div', 'catalog-grid', null, null, ...rows.map(pr => {
        const tile = el('button', 'catalog-tile', null, {type: 'button', data: {preset: pr.id}, title: pr.base},
          presetAvatar(pr),
          el('span', 'nm', null, null, el('span', 'n', pr.name), have.has(pr.id) ? el('span', 'have', null, {attrs: {title: '已添加'}}) : null));
        tile.addEventListener('click', () => openPresetProvider(pr.id, tile));
        return tile;
      })));
    });
    host.replaceChildren(...(nodes.length ? nodes
      : [el('div', 'ledger-empty-copy', null, null, el('strong', '', '没有匹配的服务商'), el('small', '', '换个关键词，或点「+ 自定义接口」手动填写地址'))]));
  }

  let catalogTrigger = null;

  /* 「添加服务商」目录默认收起，点按钮后以居中面板打开（原版 Magpie #addSheet）。 */
  function openProviderCatalog(trigger) {
    if (writePending) return;
    const sheet = byId('addSheet');
    if (!sheet) return;
    catalogTrigger = trigger || byId('vision-add-provider') || document.activeElement;
    document.body.classList.add('catalog-open');
    const backdrop = byId('catalog-backdrop');
    if (backdrop) backdrop.hidden = false;
    renderCatalog();
    requestAnimationFrame(() => focusQuiet(byId('cat-q')));
  }

  function closeProviderCatalog() {
    document.body.classList.remove('catalog-open');
    const backdrop = byId('catalog-backdrop');
    if (backdrop) backdrop.hidden = true;
    if (catalogTrigger && document.body.contains(catalogTrigger)) focusQuiet(catalogTrigger);
    catalogTrigger = null;
  }

  function openPresetProvider(presetId, trigger) {
    if (writePending) return;
    const existing = allProviders().find(p => presetFor(p)?.id === presetId);
    const restoreFocus = byId('vision-add-provider') || trigger;
    closeProviderCatalog();
    if (existing) openProviderModal(existing.id, {restoreFocus});
    else openProviderModal(null, {preset: presetId, restoreFocus});
  }

  /* ── Provider Ledger List Rendering ── */
  function renderProviderRow(p) {
    const conn = visionProviderStatus(p);
    const host = stripScheme(p.api_base);
    const metaDesc = p.managed
      ? (host ? 'Magpie 本机接入' : 'Magpie 本机接入（当前未连接）')
      : (p.has_api_key ? '已保存密钥' : isLoopbackBase(p.api_base) ? '本机免密接入' : '未填写密钥');
    const region = (presetFor(p)?.regions || []).find(r => r.id === p.region_id);
    const ids = poolModelIds(p);
    const shown = ids.slice(0, 4);
    const pills = shown.map(id => el('span', 'model-mini-pill', null, {title: id}, el('span', 'pill-id', modelLabel(p, id))));
    if (ids.length > shown.length) pills.push(el('span', 'model-mini-pill', `+${ids.length - shown.length}`));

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
            region && el('span', 'tier-badge', region.name),
            statusPillNode(conn.label, conn.tone)),
          el('div', 'entity-meta-line', null, null,
            host ? el('code', '', host) : null,
            (host && metaDesc ? ' · ' : '') + metaDesc + ` · ${p.model_mode === 'all' ? '全部提供' : '已启用'} ${ids.length} 个模型`),
          pills.length ? el('div', 'row-model-summary', null, null, ...pills) : null)),
      el('div', 'entity-controls', null, null,
        el('button', 'action-btn sm', '配置', {
          type: 'button', data: {action: 'editVisionProvider', providerId: p.id},
          attrs: {'aria-label': '配置 ' + p.name}
        }),
        el('span', 'controls-divider', null, {attrs: {'aria-hidden': 'true'}}),
        el('label', 'ui-switch', null, {title: p.enabled ? '停用这个服务商' : '启用这个服务商'},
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
      count.textContent = providers.length ? `已添加 ${providers.length} 家 · 可选 ${poolProviders().reduce((n, p) => n + poolModelIds(p).length, 0)} 个模型` : '尚未添加';
    }
    if (status) { status.className = 'settings-subhead-meta'; status.textContent = ''; }
    if (list) {
      if (!providers.length) {
        list.replaceChildren(el('div', 'ledger-empty', null, null,
          el('div', 'ledger-empty-copy', null, null,
            el('strong', '', '尚未添加模型服务商'),
            el('small', '', 'MinerU 会继续作为默认解析服务；从下方目录点选一家，勾选要启用的模型即可'))));
      } else {
        list.replaceChildren(...providers.map(p => renderProviderRow(p)));
      }
      syncTranslationBadge();
      global.MEFinder.textTranslation?.renderCurrentProvider?.();
    }
    renderCatalog();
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
    const restoreFocus = byId('vision-add-provider') || document.activeElement;
    closeProviderCatalog();
    openProviderModal(null, {restoreFocus});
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
    openCatalog: openProviderCatalog,
    closeCatalog: closeProviderCatalog,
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
  MEFinderActions.registerInline('closeProviderCatalog', () => closeProviderCatalog());

  if (typeof document !== 'undefined') {
    byId('catalog-backdrop')?.addEventListener('click', closeProviderCatalog);
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && document.body.classList.contains('catalog-open')) {
        e.preventDefault();
        closeProviderCatalog();
      }
    });
  }

  if (typeof document !== 'undefined' && byId('catalog-sections')) {
    byId('cat-q')?.addEventListener('input', renderCatalog);
    renderCatalog();
  }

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
