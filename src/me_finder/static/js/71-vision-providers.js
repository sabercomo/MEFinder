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
  var VISION_GATEWAY_RULES = [];
  function initVisionGatewayPresets() {
    VISION_GATEWAY_RULES = Array.from(
      document.getElementById('local-gateway-presets').content.querySelectorAll('button'),
      function(option) { return {base: option.dataset.value, name: option.textContent.trim(), icon: option.textContent.includes('Magpie') ? 'magpie.png' : '', gateway: true}; }
    );
  }
  function visionGatewayForBase(base) {
    return VISION_GATEWAY_RULES.find(function(rule) { return rule.base === base.replace(/\/+$/, ''); });
  }
  var VISION_AVATAR_PALETTE = ['#1677FF', '#7B5EC7', '#C9446A', '#B85C2B', '#637A50', '#0E8A8A', '#B0499B', '#4D6BFE'];
  function providerNode(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = String(text);
    return node;
  }

  function providerSvg(pathData, className, viewBox) {
    var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    if (className) svg.setAttribute('class', className);
    [['viewBox', viewBox || '0 0 20 20'], ['fill', 'none'], ['stroke', 'currentColor'],
      ['stroke-width', '1.8'], ['stroke-linecap', 'round'], ['stroke-linejoin', 'round'],
      ['aria-hidden', 'true']].forEach(function(attribute) { svg.setAttribute(attribute[0], attribute[1]); });
    pathData.forEach(function(d) {
      var path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      path.setAttribute('d', d);
      svg.appendChild(path);
    });
    return svg;
  }

  function visionBrandFromBase(apiBase) {
    if (!apiBase) return null;
    var gateway = visionGatewayForBase(apiBase);
    if (gateway) return gateway;
    for (var i = 0; i < VISION_BRAND_RULES.length; i++) {
      if (VISION_BRAND_RULES[i].re.test(apiBase)) return VISION_BRAND_RULES[i];
    }
    var host = '';
    try {
      host = new URL(apiBase.indexOf('://') >= 0 ? apiBase : 'https://' + apiBase).hostname;
    } catch (e) {
      return null;
    }
    if (!host) return null;
    var parts = host.split('.').filter(Boolean);
    var label = parts.length > 1 ? parts[parts.length - 2] : parts[0];
    if ((label === 'api' || !label) && parts.length) label = parts[0];
    if (!label) return null;
    return {
      name: label.charAt(0).toUpperCase() + label.slice(1),
      color: VISION_AVATAR_PALETTE[visionHash(host) % VISION_AVATAR_PALETTE.length]
    };
  }

  function visionAvatarFor(provider) {
    var brand = visionBrandFromBase(provider.api_base);
    var name = (provider.name || (brand && brand.name) || '').trim();
    var color = (brand && brand.color)
      || VISION_AVATAR_PALETTE[visionHash(name || '?') % VISION_AVATAR_PALETTE.length];
    return {letter: (name.charAt(0) || '?').toUpperCase(), color: color};
  }

  function visionAvatarNode(provider, extraClass) {
    var brand = visionBrandFromBase(provider.api_base);
    var cls = 'vision-avatar' + (extraClass ? ' ' + extraClass : '');
    if (brand && brand.icon) {
      var icon = providerNode('span', cls + ' has-icon');
      if (brand.iconBg) icon.style.background = brand.iconBg;
      var image = document.createElement('img');
      image.src = '/static/brands/' + brand.icon;
      image.alt = '';
      if (brand.icon === 'openai.svg' || brand.icon === 'grok.svg' || brand.icon === 'groq.svg') {
        image.className = 'a2-mono-dark';
      } else if (brand.icon === 'magpie.png') {
        image.className = 'a2-magpie';
      }
      icon.appendChild(image);
      return icon;
    }
    var info = visionAvatarFor(provider);
    var avatar = providerNode('span', cls, info.letter);
    avatar.style.background = info.color;
    return avatar;
  }

  /* API 地址的常见服务商下拉 */
  var visionBasePopOpen = false;
  var visionBaseActiveIndex = -1;
  var visionBaseFlat = [];
  var visionBaseShowAll = false;

  function visionBaseFiltered() {
    var input = document.getElementById('vision-api-base');
    var query = input ? input.value.trim().toLowerCase() : '';
    var presets = VISION_GATEWAY_RULES.concat(VISION_BRAND_RULES.filter(function(rule) { return rule.base; }));
    if (!query || visionBaseShowAll) return presets;
    // A field holding exactly one preset's address should still offer the others,
    // so switching providers does not require clearing it first.
    if (presets.some(function(rule) { return rule.base.toLowerCase() === query; })) return presets;
    return presets.filter(function(rule) {
      return rule.name.toLowerCase().indexOf(query) >= 0
        || rule.base.toLowerCase().indexOf(query) >= 0;
    });
  }

  // 两套下拉（base 服务商 / model 模型）弹层的可见性样板完全同构：命中「关」时
  // 隐藏并清空、置 aria-expanded=false；命中「开」时显示、置 aria-expanded=true
  // 并把选中项滚入视野。抽出复用，两套 render 各自的分组构建、头像、
  // 服务商选项与模型选项各自构造。
  function hideVisionPop(pop, input) {
    pop.hidden = true;
    pop.replaceChildren();
    if (input) input.setAttribute('aria-expanded', 'false');
  }

  function revealVisionPop(pop, input) {
    pop.hidden = false;
    if (input) input.setAttribute('aria-expanded', 'true');
    var active = pop.querySelector('.vision-model-item.active');
    if (active) active.scrollIntoView({block: 'nearest'});
  }

  function renderVisionBasePop() {
    var pop = document.getElementById('vision-base-pop');
    var input = document.getElementById('vision-api-base');
    var toggle = document.getElementById('vision-base-toggle');
    if (!pop) return;
    visionBaseFlat = visionBaseFiltered();
    if (!visionBasePopOpen || !visionBaseFlat.length) {
      hideVisionPop(pop, input);
      if (input) input.removeAttribute('aria-activedescendant');
      if (toggle) {
        toggle.classList.remove('is-open');
        toggle.setAttribute('aria-expanded', 'false');
      }
      return;
    }
    if (toggle) {
      toggle.classList.add('is-open');
      toggle.setAttribute('aria-expanded', 'true');
    }
    pop.replaceChildren();
    var group;
    visionBaseFlat.forEach(function(rule, index) {
      var groupLabel = rule.gateway ? '本机网关' : '常见服务商';
      if (!group || group.getAttribute('aria-label') !== groupLabel) {
        group = providerNode('div');
        group.setAttribute('role', 'group');
        group.setAttribute('aria-label', groupLabel);
        var heading = providerNode('div', 'vision-model-group', groupLabel);
        heading.setAttribute('aria-hidden', 'true');
        group.appendChild(heading);
        pop.appendChild(group);
      }
      var option = providerNode('div', 'vision-model-item vision-base-item' + (index === visionBaseActiveIndex ? ' active' : ''));
      option.id = 'vision-base-option-' + index;
      option.setAttribute('role', 'option');
      option.setAttribute('aria-selected', String(rule.base === input.value.trim()));
      option.dataset.base = rule.base;
      if (rule.gateway) option.classList.add('vision-gateway-item');
      if (!rule.gateway || rule.icon) option.appendChild(visionAvatarNode({api_base: rule.base, name: rule.name}, 'vision-avatar-sm'));
      option.appendChild(providerNode('span', 'vision-base-name', rule.name));
      option.appendChild(providerNode('span', 'vision-base-url', rule.gateway ? rule.base : rule.base.replace(/^https?:\/\//, '')));
      group.appendChild(option);
    });
    if (visionBaseActiveIndex >= 0) input.setAttribute('aria-activedescendant', 'vision-base-option-' + visionBaseActiveIndex);
    else input.removeAttribute('aria-activedescendant');
    revealVisionPop(pop, input);
  }

  function openVisionBasePop() {
    if (document.getElementById('vision-api-base').readOnly) return;
    rolePickers.forEach(picker => picker.close());
    visionBasePopOpen = true;
    renderVisionBasePop();
  }

  function closeVisionBasePop() {
    if (!visionBasePopOpen) return;
    visionBasePopOpen = false;
    visionBaseActiveIndex = -1;
    visionBaseShowAll = false;
    renderVisionBasePop();
  }

  function toggleVisionBaseList(event) {
    if (event) event.stopPropagation();
    if (visionBasePopOpen && visionBaseShowAll) {
      closeVisionBasePop();
      return;
    }
    visionBaseShowAll = true;
    visionBaseActiveIndex = -1;
    openVisionBasePop();
    var input = document.getElementById('vision-api-base');
    if (input) input.focus();
  }

  function pickVisionBase(base) {
    var input = document.getElementById('vision-api-base');
    if (input) input.value = base || '';
    closeVisionBasePop();
    invalidateVisionModels();
    markSettingsSectionDirty('vision-save-hint');
    if (input) input.focus();
  }

  function visionBaseKeydown(event) {
    if (event.key === 'Escape' && visionBasePopOpen) {
      event.preventDefault();
      closeVisionBasePop();
      return;
    }
    if (document.getElementById('vision-api-base').readOnly)return;
    if (!visionBasePopOpen) {
      if (event.key === 'ArrowDown') {
        event.preventDefault();
        openVisionBasePop();
      }
      return;
    }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      if (!visionBaseFlat.length) return;
      var delta = event.key === 'ArrowDown' ? 1 : -1;
      visionBaseActiveIndex = (visionBaseActiveIndex + delta + visionBaseFlat.length) % visionBaseFlat.length;
      renderVisionBasePop();
    } else if (event.key === 'Enter') {
      if (visionBaseActiveIndex >= 0 && visionBaseActiveIndex < visionBaseFlat.length) {
        event.preventDefault();
        pickVisionBase(visionBaseFlat[visionBaseActiveIndex].base);
      }
    }
  }

  function appendModelIcon(target, item) {
    var model = (item.id + ' ' + (item.owned_by || '')).toLowerCase();
    var icon = [
      ['kimi', 'kimi-color.svg'],
      ['qwen', 'qwen-color.svg'],
      ['deepseek', 'deepseek-color.svg'],
      ['glm', 'zhipu-color.svg'],
      ['gpt', 'openai.svg'],
      ['gemini', 'gemini-color.svg'],
      ['claude', 'claude-color.svg'],
      ['grok', 'grok.svg'],
      ['groq', 'groq.svg']
    ].find(function(r) { return model.includes(r[0]); });
    if (!icon) return;
    var image = document.createElement('img');
    image.className = 'a2-model-icon a2-' + icon[0];
    image.alt = '';
    image.src = '/static/brands/' + icon[1];
    target.appendChild(image);
  }

  function brandIconInfo(providerId) {
    var provider = (parserStore.visionConfig.providers || []).find(function(item) {
      return item.id === providerId;
    });
    if (!provider) return null;
    if (provider.managed) return {src: '/static/brands/magpie.png', cls: 'a2-magpie'};
    var brand = visionBrandFromBase(provider.api_base);
    if (!brand || !brand.icon) return null;
    var cls = '';
    if (brand.icon === 'kimi-color.svg') cls = 'a2-kimi';
    else if (brand.icon === 'openrouter-color.svg') cls = 'a2-openrouter';
    else if (brand.icon === 'openai.svg' || brand.icon === 'grok.svg' || brand.icon === 'groq.svg') cls = 'a2-mono-dark';
    return {src: '/static/brands/' + brand.icon, cls: cls};
  }
  const rolePickers = [];

  function bindRoleModelPicker(fields) {
    const visual = fields.dataset.modelRole === 'vision';
    const input = fields.querySelector('[role=combobox]');
    const menu = fields.querySelector('[role=listbox]');
    const arrow = fields.querySelector('.combo-toggle');
    const refresh = fields.querySelector('.settings-model-fetch');
    const refreshLabel = refresh.querySelector('.settings-model-fetch-label') || refresh;
    const hint = fields.querySelector('[role=status]');
    let catalog = [], matches = [], active = -1, serial = 0, wantsMenu = false;

    function feedback(message, tone = '') {
      hint.textContent = message;
      hint.className = 'vision-model-hint' + (tone ? ' ' + tone : '');
    }
    function expanded(value) {
      menu.hidden = !value;
      input.setAttribute('aria-expanded', String(value));
      arrow.setAttribute('aria-expanded', String(value));
      arrow.classList.toggle('is-open', value);
    }
    function close() {
      wantsMenu = false;
      active = -1;
      expanded(false);
      input.removeAttribute('aria-activedescendant');
      menu.replaceChildren();
    }
    function render(query = '') {
      if (fields.hidden) return;
      closeVisionBasePop();
      wantsMenu = true;
      active = -1;
      input.removeAttribute('aria-activedescendant');
      const eligible = visual ? catalog.filter(m => m.supports_images !== false) : catalog;
      const term = query.trim().toLowerCase();
      matches = eligible.filter(m => !term || m.id.toLowerCase().includes(term) ||
        String(m.owned_by || '').toLowerCase().includes(term));
      const label = visual ? '视觉解析' : '文本翻译';
      if (catalog.length) {
        feedback(!eligible.length ? '已获取 ' + catalog.length + ' 个模型，均未声明支持图像输入' :
          !matches.length ? '没有匹配当前输入的' + label + '模型，可清空输入或重新获取' :
          '已获取 ' + catalog.length + ' 个模型，' + label + '可选 ' + eligible.length + ' 个');
      }
      menu.replaceChildren(...matches.map((item, index) => {
        const option = providerNode('div', 'vision-model-item');
        option.id = menu.id + '-' + index;
        option.dataset.model = item.id;
        option.setAttribute('role', 'option');
        option.setAttribute('aria-selected', String(input.value === item.id));
        appendModelIcon(option, item);
        option.appendChild(providerNode('span', 'vision-model-id', item.id));
        if (!visual && item.supports_images === false) option.appendChild(providerNode('small', 'a2-model-kind', '仅文本'));
        return option;
      }));
      expanded(matches.length > 0);
    }
    function pick(id) {
      input.value = id;
      input.focus({preventScroll:true});
      close();
      markSettingsSectionDirty('vision-save-hint');
    }
    function reset(message) {
      ++serial;
      catalog = [];
      close();
      refresh.disabled = false;
      refreshLabel.textContent = '获取模型';
      feedback(message);
    }
    async function fetchModels() {
      const provider = currentVisionProviderDraft();
      const managed = document.getElementById('vision-api-base').readOnly;
      reset('');
      if (managed && !provider.api_base) {
        feedback('Magpie 已断开，请重新接入后再获取模型', 'is-error');
        return;
      }
      if (!provider.api_base || !visionDraftHasUsableKey(provider)) {
        feedback(!provider.api_base ? '请先填写 API 地址' : '请先填写 API Key', 'is-error');
        return;
      }
      const request = serial;
      input.focus({preventScroll:true}); // Disabling a focused refresh button would blur the whole picker.
      wantsMenu = true;
      refresh.disabled = true;
      refreshLabel.textContent = '获取中…';
      feedback('正在读取接口可用模型…', 'is-loading');
      try {
        const resp = await MEFinderApi.fetch('/api/vision-providers/models', {
          method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({provider})
        });
        const data = await resp.json();
        if (request !== serial) return;
        if (!resp.ok || data.error) throw new Error(data.error || '获取模型失败');
        catalog = (data.models || []).filter(m => m && typeof m.id === 'string' && m.id.trim())
          .sort((a,b) => a.id.localeCompare(b.id, undefined, {sensitivity:'base'}));
        feedback(catalog.length ? '已获取 ' + catalog.length + ' 个模型' : '接口未返回模型，请手动填写模型名');
        if (wantsMenu && catalog.length && !fields.hidden) {
          input.focus({preventScroll:true});
          render(); // Fetch presents the whole role catalog, not a search for the old binding.
        }
      } catch (error) {
        if (request === serial) feedback(error.message + '；仍可手动填写模型名称', 'is-error');
      } finally {
        if (request === serial) {
          refresh.disabled = false;
          refreshLabel.textContent = '获取模型';
        }
      }
    }
    refresh.addEventListener('click', fetchModels);
    arrow.addEventListener('mousedown', e => e.preventDefault());
    arrow.addEventListener('click', () => {
      if (!menu.hidden) { close(); return; }
      if (!catalog.length) { if (!refresh.disabled) fetchModels(); return; }
      input.focus({preventScroll:true});
      render();
    });
    input.addEventListener('focus', () => { if (catalog.length) render(); });
    input.addEventListener('input', () => render(input.value));
    input.addEventListener('keydown', e => {
      if (e.isComposing) return;
      if (e.key === 'Escape' && wantsMenu) { e.preventDefault(); close(); return; }
      if (e.key === 'Enter' && !menu.hidden) {
        e.preventDefault();
        if (active !== -1) pick(matches[active].id); else close();
        return;
      }
      if (!['ArrowDown','ArrowUp'].includes(e.key)) return;
      e.preventDefault();
      if (!catalog.length) { if (!refresh.disabled) fetchModels(); return; }
      if (menu.hidden) render();
      if (!matches.length) return;
      if (active !== -1) menu.children[active].classList.remove('active');
      const down = e.key === 'ArrowDown';
      active = active === -1 ? (down ? 0 : matches.length-1) :
        (active + (down ? 1 : -1) + matches.length) % matches.length;
      const option = menu.children[active];
      option.classList.add('active');
      input.setAttribute('aria-activedescendant', option.id);
      option.scrollIntoView({block:'nearest'});
    });
    menu.addEventListener('mousedown', e => e.preventDefault()); // WKWebView: keep input focus until click.
    menu.addEventListener('click', e => {
      const option = e.target.closest('[role=option]');
      if (option) pick(option.dataset.model);
    });
    document.addEventListener('pointerdown', e => { if (!fields.contains(e.target)) close(); });
    fields.addEventListener('focusout', e => { if (!fields.contains(e.relatedTarget)) close(); });
    return {reset, close};
  }

  function syncRoleFields() {
    for (const [check, id] of [['use-vision','vision-role-fields'],['use-translation','text-role-fields']]) {
      document.getElementById(id).hidden = !document.getElementById(check).checked;
    }
  }

  function invalidateVisionModels() {
    rolePickers.forEach(picker => picker.reset('可获取模型列表，也可手动输入'));
  }

  function currentVisionProviderDraft() {
    return {
      id: document.getElementById('vision-provider-id').value.trim(),
      name: document.getElementById('vision-provider-name').value.trim(),
      api_base: document.getElementById('vision-api-base').value.trim(),
      api_key: document.getElementById('vision-api-key').value.trim()
    };
  }

  function visionDraftHasUsableKey(provider) {
    try {
      var host = new URL(provider.api_base).hostname;
      if (['localhost', '127.0.0.1', '[::1]'].includes(host)) return true;
    } catch (e) {}
    if (provider.api_key) return true;
    if (!provider.id) return false;
    var saved = (parserStore.visionConfig.providers || []).find(function(item) {
      return item.id === provider.id;
    });
    return !!(saved && saved.has_api_key && saved.api_base === provider.api_base.replace(/\/+$/, ''));
  }

  function configuredVisionProviders() {
    return (parserStore.visionConfig.providers || []).filter(function(provider) {
      return provider.enabled && provider.configured;
    });
  }

  var importVisionProviderQuery = '';

  function selectedImportRecoveryProviderId() {
    var container = document.getElementById('import-recovery-provider');
    return container ? (container.dataset.value || '') : '';
  }

  function providerOptionNode(provider, selected, action, keydownAction) {
    var button = providerNode('button', 'app-select-option import-vision-option' + (selected ? ' is-selected' : ''));
    button.type = 'button';
    button.setAttribute('role', 'option');
    button.setAttribute('aria-selected', selected ? 'true' : 'false');
    button.dataset.value = provider.id;
    button.dataset.action = action;
    if (keydownAction) button.dataset.actionKeydown = keydownAction;
    button.appendChild(visionAvatarNode(provider, 'vision-avatar-sm'));
    var label = providerNode('span', 'import-vision-opt');
    label.appendChild(providerNode('span', 'import-vision-opt-name', provider.name + ' · ' + (provider.model || '未选择模型')));
    label.appendChild(providerNode('span', 'import-vision-opt-model', visionHostLabel(provider.api_base)));
    button.appendChild(label);
    if (selected) {
      var check = providerSvg(['m5 10 3 3 7-7'], 'app-select-check');
      check.setAttribute('stroke-width', '2');
      button.appendChild(check);
    }
    return button;
  }

  function renderImportRecoveryProviderOptions() {
    var list = document.getElementById('import-recovery-provider-list');
    var container = document.getElementById('import-recovery-provider');
    if (!list || !container) return;
    var providers = configuredVisionProviders();
    var current = container.dataset.value || '';
    list.replaceChildren();
    if (!providers.length) list.appendChild(providerNode('div', 'document-options-empty', '请先在设置中配置'));
    providers.forEach(function(provider) {
      list.appendChild(providerOptionNode(provider, provider.id === current, 'selectImportRecoveryProvider'));
    });
  }

  function updateImportRecoveryProviderLabel() {
    var container = document.getElementById('import-recovery-provider');
    var label = document.getElementById('import-recovery-provider-label');
    if (!container || !label) return;
    var providers = configuredVisionProviders();
    var provider = providers.find(function(item) { return item.id === (container.dataset.value || ''); });
    if (!provider) {
      label.textContent = providers.length ? '选择解析接口' : '请先在设置中配置';
      return;
    }
    label.replaceChildren(visionAvatarNode(provider, 'vision-avatar-sm'),
      providerNode('span', 'import-vision-name', provider.name + ' · ' + (provider.model || '未选择模型')));
  }

  function syncImportRecoveryProvider() {
    var container = document.getElementById('import-recovery-provider');
    if (!container) return;
    var providers = configuredVisionProviders();
    var current = container.dataset.value || '';
    var recoveryJob = global.MEFinder.importJobs.snapshot().find(function(item) {
      return item && item.status === 'error' && item.type === 'pdf'
        && item.failureStage !== 'index' && item.retryProviderId;
    });
    var preferred = (recoveryJob && recoveryJob.retryProviderId) || parserStore.visionConfig.default_provider_id || '';
    var panel = document.getElementById('import-recovery-panel');
    var preferFailedJob = panel && !panel.hidden && container.dataset.userSelected !== 'true';
    if (preferFailedJob && providers.some(function(provider) { return provider.id === preferred; })) {
      current = preferred;
    } else if (!providers.some(function(provider) { return provider.id === current; })) {
      current = providers.some(function(provider) { return provider.id === preferred; }) ? preferred : (providers[0] || {}).id || '';
    }
    container.dataset.value = current;
    var trigger = container.querySelector('.app-select-trigger');
    if (trigger) trigger.disabled = providers.length === 0;
    container.classList.toggle('is-disabled', providers.length === 0);
    renderImportRecoveryProviderOptions();
    updateImportRecoveryProviderLabel();
  }

  function toggleImportRecoveryProvider(event) {
    toggleAppSelect(event, 'import-recovery-provider');
    renderImportRecoveryProviderOptions();
  }

  function selectImportRecoveryProvider(event, providerId) {
    if (event) event.stopPropagation();
    var container = document.getElementById('import-recovery-provider');
    if (container) {
      container.dataset.value = providerId;
      container.dataset.userSelected = 'true';
    }
    updateImportRecoveryProviderLabel();
    renderImportRecoveryProviderOptions();
    closeAppSelects();
    global.MEFinder.imports.renderQueue();
  }

  function importVisionProviderSearchText(provider) {
    return [provider.name, provider.model, provider.api_base, visionHostLabel(provider.api_base)]
      .map(function(value) { return String(value || '').toLowerCase(); })
      .join(' ');
  }

  function renderImportVisionProviderOptions() {
    var menu = document.getElementById('import-vision-provider-options');
    var container = document.getElementById('import-vision-provider');
    if (!menu || !container) return;
    var providers = configuredVisionProviders();
    var current = container.dataset.value || '';
    var query = importVisionProviderQuery.trim().toLowerCase();
    var filtered = query
      ? providers.filter(function(provider) { return importVisionProviderSearchText(provider).indexOf(query) >= 0; })
      : providers;
    menu.replaceChildren();
    if (providers.length > 8) {
      var search = providerNode('div', 'import-vision-search-wrap');
      var icon = providerSvg(['m13 13 4 4']);
      icon.setAttribute('stroke-width', '1.7');
      icon.removeAttribute('stroke-linejoin');
      var circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
      circle.setAttribute('cx', '8.5'); circle.setAttribute('cy', '8.5'); circle.setAttribute('r', '5.5');
      icon.insertBefore(circle, icon.firstChild);
      search.appendChild(icon);
      var input = providerNode('input', 'import-vision-search');
      input.id = 'import-vision-provider-filter';
      input.type = 'search';
      input.autocomplete = 'off';
      input.setAttribute('aria-label', '搜索 API 或模型');
      input.placeholder = '搜索 API、模型或 endpoint…';
      input.value = importVisionProviderQuery;
      input.dataset.actionInput = 'filterImportVisionProviders';
      input.dataset.actionKeydown = 'importVisionSearchKeydown';
      search.appendChild(input);
      menu.appendChild(search);
    }
    var list = providerNode('div', 'import-vision-option-list');
    list.id = 'import-vision-provider-list';
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', '已配置的 API 与模型');
    if (!providers.length) list.appendChild(providerNode('div', 'document-options-empty', '请先在设置中配置'));
    else if (!filtered.length) list.appendChild(providerNode('div', 'document-options-empty', '没有匹配的 API 或模型'));
    filtered.forEach(function(provider) {
      list.appendChild(providerOptionNode(provider, provider.id === current, 'selectImportVisionProvider', 'importVisionOptionKeydown'));
    });
    menu.appendChild(list);
    positionImportVisionMenu();
  }

  function syncImportVisionProviders() {
    var container = document.getElementById('import-vision-provider');
    var options = document.getElementById('import-vision-provider-options');
    if (!container || !options) return;
    var providers = configuredVisionProviders();
    var trigger = container.querySelector('.app-select-trigger');
    if (!providers.length) {
      container.dataset.value = '';
    } else {
      var current = container.dataset.value || '';
      var preferred = parserStore.visionConfig.default_provider_id || '';
      if (!providers.some(function(provider) { return provider.id === current; })) {
        current = providers.some(function(provider) { return provider.id === preferred; }) ? preferred : providers[0].id;
      }
      container.dataset.value = current;
    }
    var configLink = document.getElementById('vision-parse-config-link');
    container.hidden = providers.length === 0;
    if (configLink) configLink.hidden = providers.length > 0;
    if (trigger) trigger.disabled = providers.length === 0;
    container.classList.toggle('is-disabled', providers.length === 0);
    renderImportVisionProviderOptions();
    updateImportVisionProviderLabel();
    syncImportRecoveryProvider();
  }

  async function toggleImportVisionProvider(event) {
    await toggleAppSelect(event, 'import-vision-provider');
    var container = document.getElementById('import-vision-provider');
    if (!container || !container.classList.contains('is-open')) return;
    importVisionProviderQuery = '';
    renderImportVisionProviderOptions();
    requestAnimationFrame(function() {
      positionImportVisionMenu();
      if (configuredVisionProviders().length > 8) {
        var input = document.getElementById('import-vision-provider-filter');
        if (input) input.focus();
      }
    });
  }

  function selectImportVisionProvider(event, providerId) {
    if (event) event.stopPropagation();
    var container = document.getElementById('import-vision-provider');
    if (container) container.dataset.value = providerId;
    importVisionProviderQuery = '';
    updateImportVisionProviderLabel();
    closeAppSelects();
    renderImportVisionProviderOptions();
    global.MEFinder.imports.renderQueue();
  }

  function updateImportVisionProviderLabel() {
    var container = document.getElementById('import-vision-provider');
    var label = document.getElementById('import-vision-provider-label');
    if (!container || !label) return;
    var providers = configuredVisionProviders();
    var provider = providers.find(function(item) { return item.id === (container.dataset.value || ''); });
    if (!provider) {
      label.textContent = providers.length ? '选择解析接口' : '请先在设置中配置';
      return;
    }
    label.replaceChildren(visionAvatarNode(provider, 'vision-avatar-sm'),
      providerNode('span', 'import-vision-name', provider.name + ' · ' + (provider.model || '未选择模型')));
  }

  function filterImportVisionProviders(value) {
    importVisionProviderQuery = String(value || '');
    renderImportVisionProviderOptions();
    var input = document.getElementById('import-vision-provider-filter');
    if (input) {
      input.focus();
      var end = input.value.length;
      input.setSelectionRange(end, end);
    }
  }

  function importVisionVisibleOptions() {
    return Array.from(document.querySelectorAll('#import-vision-provider-list .import-vision-option'));
  }

  function focusImportVisionOption(index) {
    var options = importVisionVisibleOptions();
    if (!options.length) return;
    var target = options[(index + options.length) % options.length];
    target.focus();
    target.scrollIntoView({block: 'nearest'});
  }

  async function importVisionTriggerKeydown(event) {
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    event.preventDefault();
    event.stopPropagation();
    var container = document.getElementById('import-vision-provider');
    if (!container || !container.classList.contains('is-open')) await toggleImportVisionProvider(event);
    if (configuredVisionProviders().length > 8) return;
    var options = importVisionVisibleOptions();
    var selected = options.findIndex(function(option) { return option.classList.contains('is-selected'); });
    focusImportVisionOption(event.key === 'ArrowUp' ? (selected >= 0 ? selected : options.length) - 1 : selected >= 0 ? selected : 0);
  }

  function importVisionSearchKeydown(event) {
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      closeAppSelects();
      var trigger = document.querySelector('#import-vision-provider .app-select-trigger');
      if (trigger) trigger.focus();
    } else if (event.key === 'ArrowDown') {
      event.preventDefault();
      focusImportVisionOption(0);
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      focusImportVisionOption(importVisionVisibleOptions().length - 1);
    }
  }

  function importVisionOptionKeydown(event) {
    var options = importVisionVisibleOptions();
    var index = options.indexOf(event.currentTarget);
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      focusImportVisionOption(index + (event.key === 'ArrowDown' ? 1 : -1));
    } else if (event.key === 'Home' || event.key === 'End') {
      event.preventDefault();
      focusImportVisionOption(event.key === 'Home' ? 0 : options.length - 1);
    } else if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      closeAppSelects();
      var trigger = document.querySelector('#import-vision-provider .app-select-trigger');
      if (trigger) trigger.focus();
    }
  }

  function positionImportVisionMenu() {
    var container = document.getElementById('import-vision-provider');
    var menu = document.getElementById('import-vision-provider-options');
    var trigger = container ? container.querySelector('.app-select-trigger') : null;
    if (!container || !menu || !trigger || !container.classList.contains('is-open')) return;
    var rect = trigger.getBoundingClientRect();
    var viewportWidth = window.innerWidth;
    var viewportHeight = window.innerHeight;
    var margin = 12;
    var gap = 7;
    var width = Math.min(720, Math.max(rect.width, Math.min(440, viewportWidth - margin * 2)), viewportWidth - margin * 2);
    menu.style.width = Math.max(0, width) + 'px';
    menu.style.left = Math.max(margin, Math.min(rect.left, viewportWidth - margin - width)) + 'px';
    var height = Math.min(menu.scrollHeight, 360, viewportHeight - margin * 2);
    var below = viewportHeight - rect.bottom - gap - margin;
    var above = rect.top - gap - margin;
    var opensUp = below < height && above > below;
    var top = opensUp ? Math.max(margin, rect.top - gap - height) : Math.min(rect.bottom + gap, viewportHeight - margin - height);
    menu.style.top = Math.max(margin, top) + 'px';
    menu.dataset.placement = opensUp ? 'top' : 'bottom';
  }

  // Signature of the fields that决定连通性；一旦地址或模型变了，上次测连结果作废。
  function visionProviderSig(provider) {
    return JSON.stringify([provider.api_base, provider.model, provider.text_model, provider.has_api_key,
      provider.configured, provider.text_configured]);
  }

  // Only ever返回 'ok' after a real 测试连接 succeeded for the current config.
  function visionVerifiedState(provider) {
    var r = parserStore.visionTestResults[provider.id];
    if (!r || r.sig !== visionProviderSig(provider)) return null;
    return r.ok ? 'ok' : 'failed';
  }

  function recordVisionTestResult(provider, ok) {
    if (!provider) return;
    parserStore.visionTestResults[provider.id] = {sig: visionProviderSig(provider), ok: !!ok};
  }

  // 只有实际检测成功才显示「已连通」。
  function visionProviderStatus(provider) {
    if (!provider.enabled) return {label: '已停用', tone: ''};
    if (provider.managed && !provider.api_base) return {label: '待接入', tone: ' is-warning'};
    if (provider.managed && ((provider.model && !provider.configured) || (provider.text_model && !provider.text_configured))) {
      return {label: provider.configured || provider.text_configured ? '部分模型不可用' : '模型不可用', tone: ' is-warning'};
    }
    if (!provider.configured && !provider.text_configured) return {label: '待配置', tone: ' is-warning'};
    var verified = visionVerifiedState(provider);
    if (verified === 'ok') return {label: '已连通', tone: ' is-ready'};
    if (verified === 'failed') return {label: '连接失败', tone: ' is-warning'};
    return {label: '待测试', tone: ''};
  }

  var visionWritePending = false;
  var visionWriteRevision = 0;

  async function saveVisionConfiguration(payload) {
    visionWritePending = true;
    visionWriteRevision += 1;
    try {
      var response = await MEFinderApi.fetch('/api/vision-providers', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload)
      });
      var data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || '保存失败');
      parserStore.visionConfig = data;
      parserStore.visionConfigLoaded = true;
      const id = payload.provider?.id || payload.provider_id;
      const tested = parserStore.visionTestResults[id];
      const current = data.providers.find(p => p.id === id);
      if (tested && (!current || payload.provider?.api_key || tested.sig !== visionProviderSig(current))) {
        delete parserStore.visionTestResults[id];
      }
      await global.MEFinder.textTranslation.load();
      await global.MEFinder.parserRuntime.loadGeneralModelConfig();
    } finally {
      visionWritePending = false;
    }
  }

  function findVisionProviderAction(providerId, action) {
    return Array.from(document.querySelectorAll('#vision-provider-list [data-action="' + action + '"]')).find(function(button) {
      return button.dataset.providerId === providerId;
    });
  }

  function syncTranslationBadge() {
    const selected = global.MEFinder.textTranslation?.currentProvider();
    document.querySelectorAll('#vision-provider-list [data-translation-provider]').forEach(chip => {
      const current = chip.dataset.translationProvider === selected;
      chip.classList.toggle('is-current', current);
      chip.querySelector('[data-current-label]').hidden = !current;
    });
  }

  function renderVisionProviders() {
    var list = document.getElementById('vision-provider-list');
    var count = document.getElementById('vision-provider-count');
    var status = document.getElementById('vision-config-status');
    var autoFallback = document.getElementById('vision-auto-fallback');
    var fallbackSummary = document.getElementById('vision-fallback-summary');
    var readyProviders = configuredVisionProviders();
    var fallbackProvider = readyProviders[0] || null;
    var providers = parserStore.visionConfig.providers || [];
    var readyTranslationCount = providers.filter(function(p) {
      return p.enabled && p.text_configured;
    }).length;
    if (count) {
      count.textContent = providers.length
        + ' 个接口 · 视觉解析可用 ' + readyProviders.length
        + ' 个 · 文本翻译可用 ' + readyTranslationCount + ' 个';
    }
    if (status) status.textContent = '';
    if (list) {
      var card = document.getElementById('vision-editor-card');
      var editorFocus = card.contains(document.activeElement) ? document.activeElement : null;
      var providerId = document.getElementById('vision-provider-id').value;
      if (list.contains(card)) list.after(card);
      if (!providers.length) {
        var empty = providerNode('div', 'vision-provider-empty');
        var icon = providerSvg(['M12 3 3 7.5 12 12l9-4.5L12 3z', 'M3 12l9 4.5 9-4.5', 'M3 16.5 12 21l9-4.5'], null, '0 0 24 24');
        icon.setAttribute('stroke-width', '1.5');
        empty.appendChild(icon);
        empty.appendChild(providerNode('strong', null, '尚未添加自定义 API'));
        empty.appendChild(providerNode('span', null, 'MinerU 会继续作为默认解析服务；点右上角「添加接口」可统一配置视觉解析与文本翻译'));
        list.replaceChildren(empty);
      } else {
        list.replaceChildren();
        providers.forEach(function(provider) {
          var connection = visionProviderStatus(provider);
          var isEditing = !card.hidden && providerId === provider.id;
          var row = providerNode('div', 'vision-ledger-row' + (provider.enabled ? '' : ' is-paused'));
          row.dataset.providerId = provider.id;
          var main = providerNode('div', 'vision-ledger-line');
          var copy = providerNode('div', 'vision-ledger-copy');
          main.appendChild(visionAvatarNode(provider));

          var title = providerNode('div', 'a2-ledger-title');
          title.appendChild(providerNode('strong', 'vision-ledger-name', provider.name));
          title.appendChild(providerNode('span', 'vision-ledger-state' + connection.tone, connection.label));
          copy.appendChild(title);

          var hostLine = providerNode('div', 'a2-host-line');
          var displayBase = (provider.api_base || '').replace(/^https?:\/\//, '');
          var originLabel = provider.managed
            ? (displayBase ? 'Magpie 本机接入' : 'Magpie 本机接入（当前未连接）')
            : (provider.has_api_key ? '已保存密钥' : '');
          if (displayBase) {
            hostLine.appendChild(providerNode('code', 'vision-ledger-host', displayBase));
          }
          if (displayBase && originLabel) {
            hostLine.appendChild(providerNode('span', 'a2-host-sep', '·'));
          }
          if (originLabel) {
            hostLine.appendChild(providerNode('span', 'a2-host-meta', originLabel));
          }
          copy.appendChild(hostLine);

          var roles = providerNode('div', 'a2-chips');
          [[provider.model, '视觉解析'], [provider.text_model, '文本翻译']].forEach(function(pair) {
            if (!pair[0]) return;
            var chip = providerNode('span', 'a2-chip');
            chip.append(providerNode('span', '', pair[1]), providerNode('code', '', pair[0]));
            if (pair[1] === '文本翻译') {
              chip.dataset.translationProvider = provider.id;
              const marker = providerNode('span', '', '· 当前');
              marker.dataset.currentLabel = '';
              marker.hidden = true;
              chip.appendChild(marker);
            }
            roles.appendChild(chip);
          });
          if (roles.childNodes.length) copy.appendChild(roles);
          main.appendChild(copy);

          var switchLabel = providerNode('label', 'ui-switch vision-ledger-toggle');
          switchLabel.title = provider.enabled ? '停用这个接口' : '启用这个接口';
          var input = document.createElement('input');
          input.type = 'checkbox';
          input.checked = !!provider.enabled;
          input.dataset.actionChange = 'quickToggleVisionProvider';
          input.dataset.providerId = provider.id;
          input.setAttribute('role', 'switch');
          switchLabel.appendChild(input);
          var track = providerNode('span', 'ui-switch-track');
          track.setAttribute('aria-hidden', 'true');
          switchLabel.appendChild(track);
          switchLabel.appendChild(providerNode('span', 'visually-hidden', (provider.enabled ? '停用' : '启用') + ' ' + provider.name));
          var toggleCaption = providerNode('span', 'vision-toggle-label', provider.enabled ? '开启' : '关闭');
          toggleCaption.setAttribute('aria-hidden', 'true');
          switchLabel.appendChild(toggleCaption);

          var actions = providerNode('div', 'vision-ledger-actions');
          [
            ['检测', 'testVisionProvider', 'action-btn vision-quiet-action'],
            ['编辑', 'editVisionProvider', 'action-btn vision-quiet-action'],
            ['删除', 'deleteVisionProvider', 'action-btn a2-delete']
          ].forEach(function(action) {
            var isEditBtn = action[1] === 'editVisionProvider';
            var labelText = isEditBtn && isEditing ? '收起' : action[0];
            var button = providerNode('button', action[2], labelText);
            button.type = 'button';
            button.dataset.action = action[1];
            button.dataset.providerId = provider.id;
            button.setAttribute('aria-label', action[0] + provider.name);
            if (isEditBtn) {
              button.setAttribute('aria-controls', card.id);
              button.setAttribute('aria-expanded', String(isEditing));
            }
            actions.appendChild(button);
          });
          main.append(actions, switchLabel);
          row.appendChild(main);
          if (isEditing) row.appendChild(card);
          list.appendChild(row);
        });
      }
      syncTranslationBadge();
      global.MEFinder.textTranslation?.refreshIcons?.();
      if (editorFocus && editorFocus !== document.activeElement) editorFocus.focus({preventScroll:true});
    }
    if (autoFallback) {
      autoFallback.checked = !!parserStore.visionConfig.auto_fallback_from_mineru;
      autoFallback.disabled = !fallbackProvider;
    }
    if (fallbackSummary) {
      if (!fallbackProvider) {
        fallbackSummary.textContent = '请先添加并启用一个解析接口，之后即可开启自动切换';
      } else if (parserStore.visionConfig.auto_fallback_from_mineru) {
        fallbackSummary.textContent = '切换顺序：' + readyProviders.map(function(p) {
          return p.name;
        }).join(' → ');
      } else {
        fallbackSummary.textContent = '仅在已启用「PDF 视觉解析」的接口间依次切换';
      }
    }
    syncImportVisionProviders();
    global.MEFinder.imports.renderQueue();
  }

  async function loadVisionProviders() {
    if (visionWritePending) return;
    var revision = visionWriteRevision;
    var status = document.getElementById('vision-config-status');
    if (status) status.textContent = '读取中…';
    try {
      var resp = await MEFinderApi.fetch('/api/vision-providers');
      var data = await resp.json();
      if (revision !== visionWriteRevision) return;
      if (!resp.ok || data.error) throw new Error(data.error || '读取失败');
      parserStore.visionConfig = data;
      parserStore.visionConfigLoaded = true;
      renderVisionProviders();
      await global.MEFinder.parserRuntime.loadGeneralModelConfig();
    } catch (e) {
      if (revision !== visionWriteRevision) return;
      parserStore.visionConfigLoaded = false;
      if (status) status.textContent = '读取失败';
      syncImportVisionProviders();
      showToast('读取自定义 API 配置失败：' + e.message);
    }
  }

  var visionNameAutoValue = '';

  function updateVisionEditorHead() {
    var title = document.getElementById('vision-editor-title');
    var avatar = document.getElementById('vision-editor-avatar');
    if (!title) return;
    var editing = !!document.getElementById('vision-provider-id').value.trim();
    var name = document.getElementById('vision-provider-name').value.trim();
    var base = document.getElementById('vision-api-base').value.trim();
    title.textContent = editing
      ? '编辑「' + name + '」'
      : '添加接口';
    if (avatar) {
      if (name || base) {
        var brand = visionBrandFromBase(base);
        avatar.classList.add('has-brand');
        if (brand && brand.icon) {
          avatar.classList.add('has-icon');
          avatar.style.background = brand.iconBg || '';
          var image = document.createElement('img');
          image.src = '/static/brands/' + brand.icon;
          image.alt = '';
          avatar.replaceChildren(image);
        } else {
          avatar.classList.remove('has-icon');
          var info = visionAvatarFor({name: name, api_base: base});
          avatar.style.background = info.color;
          avatar.textContent = info.letter;
        }
      } else {
        avatar.classList.remove('has-brand', 'has-icon');
        avatar.style.background = '';
        avatar.replaceChildren(providerSvg(['M10 4.5v11M4.5 10h11']));
      }
    }
  }

  function autoFillVisionName() {
    var nameInput = document.getElementById('vision-provider-name');
    if (!nameInput) return;
    var current = nameInput.value.trim();
    if (!current || current === visionNameAutoValue) {
      var brand = visionBrandFromBase(document.getElementById('vision-api-base').value.trim());
      var suggested = brand ? brand.name : '';
      nameInput.value = suggested;
      visionNameAutoValue = suggested;
    }
    updateVisionEditorHead();
  }

  function resetVisionProviderForm() {
    rolePickers.forEach(picker => picker.reset('也可手动填写模型名'));
    closeVisionBasePop();
    var key = document.getElementById('vision-api-key');
    key.type = 'password';
    key.placeholder = '输入 API Key';
    var toggle = document.getElementById('vision-key-toggle');
    toggle.classList.remove('is-visible');
    toggle.setAttribute('aria-label', '显示');
    ['vision-provider-id','vision-provider-name','vision-api-base','vision-model','vision-api-key'].forEach(function(id) {
      var input = document.getElementById(id);
      if (input) input.value = '';
    });
    visionNameAutoValue = '';
    document.getElementById('vision-text-model').value = '';
    document.getElementById('use-vision').checked = true;
    document.getElementById('use-translation').checked = false;
    document.getElementById('vision-managed').hidden = true;
    document.getElementById('vision-api-key').closest('.settings-field').hidden = false;
    document.getElementById('vision-api-base').readOnly = false;
    document.getElementById('vision-base-toggle').hidden = false;
    syncRoleFields();
    var enabledWrap = document.getElementById('vision-provider-enabled-wrap');
    if (enabledWrap) enabledWrap.hidden = false;
    var enabled = document.getElementById('vision-provider-enabled');
    if (enabled) enabled.checked = true;
    var hint = document.getElementById('vision-save-hint');
    if (hint) hint.textContent = '';
    updateVisionEditorHead();
  }

  function placeVisionEditor(trigger) {
    var card = document.getElementById('vision-editor-card');
    document.querySelectorAll('[aria-controls="vision-editor-card"]').forEach(function(button) {
      var expanded = button === trigger;
      button.setAttribute('aria-expanded', String(expanded));
      if (button.dataset.action === 'editVisionProvider') {
        button.textContent = expanded ? '收起' : '编辑';
      }
    });
    if (trigger && trigger.dataset.providerId) {
      trigger.closest('.vision-ledger-row').appendChild(card);
    } else {
      var list = document.getElementById('vision-provider-list');
      if (trigger) list.before(card); else list.after(card);
    }
    card.hidden = !trigger;
  }

  function closeVisionProviderEditor(restoreFocus) {
    var providerId = document.getElementById('vision-provider-id').value;
    var trigger = findVisionProviderAction(providerId, 'editVisionProvider') || document.getElementById('vision-add-provider');
    placeVisionEditor(null);
    resetVisionProviderForm();
    if (restoreFocus) trigger.focus({preventScroll:true});
  }

  function startAddVisionProvider() {
    if (visionWritePending) return;
    setSettingsSection('vision-api-settings', true);
    resetVisionProviderForm();
    placeVisionEditor(document.getElementById('vision-add-provider'));
    document.getElementById('vision-api-base').focus();
  }

  function editVisionProvider(trigger) {
    var provider = (parserStore.visionConfig.providers || []).find(function(item) { return item.id === trigger.dataset.providerId; });
    if (!provider || visionWritePending) return;
    var card = document.getElementById('vision-editor-card');
    if (card && !card.hidden && document.getElementById('vision-provider-id').value === provider.id) {
      closeVisionProviderEditor(true);
      return;
    }
    resetVisionProviderForm();
    document.getElementById('vision-provider-id').value = provider.id;
    document.getElementById('vision-provider-name').value = provider.name || '';
    document.getElementById('vision-api-base').value = provider.api_base || '';
    document.getElementById('vision-model').value = provider.model || '';
    document.getElementById('vision-text-model').value = provider.text_model || '';
    document.getElementById('use-vision').checked = !!provider.model;
    document.getElementById('use-translation').checked = !!provider.text_model;
    document.getElementById('vision-managed').hidden = !provider.managed;
    document.getElementById('vision-api-key').closest('.settings-field').hidden = !!provider.managed;
    document.getElementById('vision-api-base').readOnly = !!provider.managed;
    document.getElementById('vision-base-toggle').hidden = !!provider.managed;
    syncRoleFields();
    if (provider.has_api_key) document.getElementById('vision-api-key').placeholder = '地址不变时留空沿用原 Key';
    var enabledWrap = document.getElementById('vision-provider-enabled-wrap');
    if (enabledWrap) enabledWrap.hidden = true;
    document.getElementById('vision-provider-enabled').checked = !!provider.enabled;
    updateVisionEditorHead();
    placeVisionEditor(trigger);
    document.getElementById('vision-api-base').focus();

  }

  async function quickToggleVisionProvider(toggle) {
    var provider = (parserStore.visionConfig.providers || []).find(function(item) { return item.id === toggle.dataset.providerId; });
    if (!provider) return;
    if (visionWritePending) {
      toggle.checked = !!provider.enabled;
      return;
    }
    var enabled = toggle.checked;
    toggle.disabled = true;
    try {
      await saveVisionConfiguration({
        action: 'save_provider',
        provider: {id: provider.id, name: provider.name, api_base: provider.api_base, model: provider.model, enabled: enabled}
      });
      var editingId = document.getElementById('vision-provider-id');
      var editingEnabled = document.getElementById('vision-provider-enabled');
      if (editingId && editingEnabled && editingId.value === provider.id) {
        editingEnabled.checked = enabled;
      }
      renderVisionProviders();
      showToast(provider.name + (enabled ? ' 已启用' : ' 已停用'));
    } catch (e) {
      toggle.checked = !!provider.enabled;
      showToast('切换失败：' + e.message, 'danger');
    } finally {
      toggle.disabled = false;
    }
  }

  async function saveVisionProvider() {
    if (visionWritePending) return;
    var hint = document.getElementById('vision-save-hint');
    var provider = {
      id: document.getElementById('vision-provider-id').value.trim(),
      name: document.getElementById('vision-provider-name').value.trim(),
      api_base: document.getElementById('vision-api-base').value.trim(),
      model: document.getElementById('vision-model').value.trim(),
      api_key: document.getElementById('vision-api-key').value.trim(),
      enabled: document.getElementById('vision-provider-enabled').checked
    };
    var managed = document.getElementById('vision-api-base').readOnly;
    if (!managed && !provider.api_base) {
      showToast('请先填写 API 地址');
      document.getElementById('vision-api-base').focus();
      return;
    }
    if (!managed && !visionDraftHasUsableKey(provider)) {
      showToast('请填写 API Key');
      document.getElementById('vision-api-key').focus();
      return;
    }
    var vision = document.getElementById('use-vision').checked;
    var text = document.getElementById('use-translation').checked;
    provider.text_model = text ? document.getElementById('vision-text-model').value.trim() : '';
    if (!vision) provider.model = '';
    if (!managed && !vision && !text) {
      showToast('请至少选择一种用途');
      return;
    }
    if (text && !provider.text_model) {
      showToast('请选择文本翻译模型');
      document.getElementById('vision-text-model').focus();
      return;
    }
    if (vision && !provider.model) {
      showToast('请填写或选择视觉模型');
      document.getElementById('vision-model').focus();
      return;
    }
    if (!provider.name || provider.name === visionNameAutoValue) {
      var brand = visionBrandFromBase(provider.api_base);
      provider.name = (brand ? brand.name : visionHostLabel(provider.api_base) || '自定义接口');
      document.getElementById('vision-provider-name').value = provider.name;
    }
    var card = document.getElementById('vision-editor-card');
    var previousFocus = document.activeElement;
    card.inert = true;
    hint.textContent = '正在保存…';
    try {
      await saveVisionConfiguration({action: 'save_provider', provider: provider});
      closeVisionProviderEditor(false);
      renderVisionProviders();
      var edit = findVisionProviderAction(provider.id, 'editVisionProvider');
      (edit || document.getElementById('vision-add-provider')).focus({preventScroll:true});
      showToast('自定义 API 已保存');
    } catch (e) {
      hint.textContent = '保存失败：' + e.message;
    } finally {
      card.inert = false;
      if (!card.hidden && document.activeElement === document.body && card.contains(previousFocus)) {
        previousFocus.focus({preventScroll:true});
      }
    }
  }

  async function deleteVisionProvider(button) {
    if (visionWritePending || button.getAttribute('aria-disabled') === 'true') return;
    var providerId = button.dataset.providerId;
    var provider = (parserStore.visionConfig.providers || []).find(function(item) { return item.id === providerId; });
    if (!provider) return;
    let message = provider.managed ? '将移除此接口的本地用途绑定' : '将移除此接口及本机保存的 API Key';
    button.setAttribute('aria-disabled', 'true');
    // Read persisted bindings, not unsaved drafts or a possibly stale startup snapshot.
    try {
      const [translation, general] = await Promise.all([
        MEFinderApi.getJSON('/api/text-translation'),
        MEFinderApi.getJSON('/api/general-model')
      ]);
      const uses = [];
      if (translation.mode !== 'custom' && translation.provider_id === providerId) uses.push('文本翻译');
      if (general.selected_provider_id === providerId) uses.push('通用本地模型');
      if (uses.length) message += '。' + uses.join('、') + '已绑定此接口，删除后需重新选择';
    } catch (error) {
      button.removeAttribute('aria-disabled');
      showToast('未能核对接口用途，未删除：' + error.message, 'danger');
      return;
    }
    button.focus({preventScroll: true});
    if (!await showAppConfirm(
      message,
      {title: '删除「' + provider.name + '」？', confirmText: '删除', tone: 'danger', focusCancel: true, compact: true}
    ) || visionWritePending) {
      button.removeAttribute('aria-disabled');
      return;
    }
    button.textContent = '删除中…';
    try {
      await saveVisionConfiguration({action: 'delete_provider', provider_id: providerId});
      var restoreFocus = document.activeElement === button;
      if (document.getElementById('vision-provider-id').value === providerId) closeVisionProviderEditor(false);
      renderVisionProviders();
      if (restoreFocus) {
        var next = document.querySelector('#vision-provider-list [data-action="deleteVisionProvider"]');
        (next || document.getElementById('vision-add-provider')).focus({preventScroll: true});
      }
      showToast('已删除「' + provider.name + '」', 'success');
    } catch (e) {
      showToast('删除接口失败：' + e.message, 'danger');
    } finally {
      button.removeAttribute('aria-disabled');
      button.textContent = '删除';
    }
  }

  async function testVisionProvider(providerId) {
    var provider = (parserStore.visionConfig.providers || []).find(function(item) { return item.id === providerId; });
    if (!provider) return;
    if (!provider.enabled || (!provider.configured && !provider.text_configured)) {
      showToast('请先启用接口并绑定可用模型');
      return;
    }
    var probeParts = [provider.model ? '视觉测试图' : '', provider.text_model ? '翻译测试句' : ''].filter(Boolean).join('和');
    if (!await showAppConfirm(
      '向「' + provider.name + '」发送固定' + probeParts + '，验证当前绑定是否可用',
      {title: '检测接口？', confirmText: '检测'}
    )) return;
    const testedRevision = visionWriteRevision;
    showToast('正在测试 ' + provider.name + '…');
    try {
      var resp = await MEFinderApi.fetch('/api/vision-providers/test', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({provider_id: providerId})
      });
      var data = await resp.json();
      if (testedRevision !== visionWriteRevision) return;
      const checks = Object.entries(data.checks || {});
      const label = role => role === 'vision' ? '视觉解析' : '文本翻译';
      if (!resp.ok || !data.ok) {
        const detail = checks.map(([role, check]) =>
          label(role) + (check.ok ? '成功' : '失败：' + check.error)).join('；');
        throw new Error(detail || data.error || '测试失败');
      }
      recordVisionTestResult(provider, true);
      renderVisionProviders();
      showToast(provider.name + ' ' + checks.map(([role]) => label(role)).join('、') + '连接成功 · ' + data.latency_ms + ' ms');
    } catch (e) {
      if (testedRevision !== visionWriteRevision) return;
      recordVisionTestResult(provider, false);
      renderVisionProviders();
      showToast(provider.name + ' 连接失败：' + e.message);
    }
  }

  async function setVisionAutoFallback(enabled) {
    var toggle = document.getElementById('vision-auto-fallback');
    var providers = configuredVisionProviders();
    var provider = providers[0] || null;
    var previous = !!parserStore.visionConfig.auto_fallback_from_mineru;
    if (visionWritePending) {
      toggle.checked = previous;
      return;
    }
    if (enabled && !provider) {
      if (toggle) toggle.checked = false;
      showToast('请先启用一个可用于 PDF 视觉解析的接口');
      return;
    }
    if (toggle) toggle.disabled = true;
    try {
      await saveVisionConfiguration({action: 'save_policy', auto_fallback_from_mineru: !!enabled});
      renderVisionProviders();
      showToast(enabled ? '已开启；MinerU 失败后将自动改用 ' + provider.name : '已关闭 MinerU 失败后自动切换');
    } catch (e) {
      if (toggle) {
        toggle.checked = previous;
        toggle.disabled = providers.length === 0;
      }
      showToast('保存自动切换设置失败：' + e.message);
    }
  }

  function handleVisionBaseInput() {
    autoFillVisionName();
    visionBaseActiveIndex = -1;
    visionBaseShowAll = false;
    openVisionBasePop();
  }

  var visionProvidersAPI = {
    initGatewayPresets: function() {
      initVisionGatewayPresets();
      document.querySelectorAll('[data-model-role]').forEach(fields => rolePickers.push(bindRoleModelPicker(fields)));
      ['use-vision', 'use-translation'].forEach(function(id) {
        document.getElementById(id).addEventListener('change', syncRoleFields);
      });
    },
    load: loadVisionProviders,
    render: renderVisionProviders,
    syncTranslationBadge: syncTranslationBadge,
    brandIconForId: brandIconInfo,
    configured: configuredVisionProviders,
    selectedRecoveryProviderId: selectedImportRecoveryProviderId,
    syncRecoveryProvider: syncImportRecoveryProvider,
    positionImportMenu: positionImportVisionMenu,
    handleBaseInput: handleVisionBaseInput,
    invalidateModels: invalidateVisionModels,
    openBasePopup: openVisionBasePop,
    closeBasePopup: closeVisionBasePop,
    baseKeydown: visionBaseKeydown,
    pickBase: pickVisionBase,
    updateEditorHead: updateVisionEditorHead
  };
  global.MEFinder = global.MEFinder || {};
  global.MEFinder.visionProviders = visionProvidersAPI;

  MEFinderActions.registerInline('selectImportRecoveryProvider', function(event, target) {
    selectImportRecoveryProvider(event, target.dataset.value);
  });
  MEFinderActions.registerInline('selectImportVisionProvider', function(event, target) {
    selectImportVisionProvider(event, target.dataset.value);
  });
  MEFinderActions.register('filterImportVisionProviders', function(event, target) {
    filterImportVisionProviders(target.value);
  });
  MEFinderActions.registerInline('importVisionSearchKeydown', function(event) {
    importVisionSearchKeydown(event);
  });
  MEFinderActions.registerInline('importVisionOptionKeydown', function(event) {
    importVisionOptionKeydown(event);
  });
  MEFinderActions.register('quickToggleVisionProvider', function(event, target) {
    quickToggleVisionProvider(target);
  });
  MEFinderActions.register('testVisionProvider', function(event, target) {
    testVisionProvider(target.dataset.providerId);
  });
  MEFinderActions.register('editVisionProvider', function(event, target) {
    editVisionProvider(target);
  });
  MEFinderActions.register('deleteVisionProvider', function(event, target) {
    deleteVisionProvider(target);
  });
  MEFinderActions.register('closeVisionProviderEditor', function() {
    if (!visionWritePending) closeVisionProviderEditor(true);
  });

  // 模板与动态 HTML 的内联处理器必须保持浏览器全局可见。
  global.toggleVisionBaseList = toggleVisionBaseList;
  global.toggleImportRecoveryProvider = toggleImportRecoveryProvider;
  global.toggleImportVisionProvider = toggleImportVisionProvider;
  global.importVisionTriggerKeydown = importVisionTriggerKeydown;
  global.startAddVisionProvider = startAddVisionProvider;
  global.saveVisionProvider = saveVisionProvider;
  global.setVisionAutoFallback = setVisionAutoFallback;

  if (typeof document !== 'undefined' && document.getElementById('vision-editor-card')) {
    document.getElementById('vision-editor-card').addEventListener('keydown', function(event) {
      if (event.defaultPrevented || event.isComposing) return;
      if (event.key === 'Escape') {
        event.stopPropagation();
        if (!visionWritePending) closeVisionProviderEditor(true);
      } else if (event.key === 'Enter' && event.target.matches('.settings-input')) {
        event.preventDefault();
        saveVisionProvider();
      }
    });
  }

  if (typeof module !== "undefined" && module.exports) {
    Object.assign(module.exports, {
      hideVisionPop: hideVisionPop,
      revealVisionPop: revealVisionPop,
      setVisionNameAutoValue: function (value) { visionNameAutoValue = value; }
    });
  }
}(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this)));
