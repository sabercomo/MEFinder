/* IIFE 包裹：私有化本文件实现，仅下方显式列出的公共面挂到全局。
   —— #7 前端全局作用域收敛（模式同 reader.js / 05-theme-engine.js）。
   IIFE 实参在 node 下退回 globalThis。 */
(function (global) {  // module: 70-vision.js
  // 本地 OCR 与托管 MinerU 各一份请求代次：轮询与安装/卸载等操作谁最后发起就采信谁，
  // 晚到的旧轮询不得覆盖操作后的状态、也不得停掉轮询（14-task-state.js）。
  var localOCRRequests = global.MEFinderTaskState.createLatest();
  var localOCRSaving = false;
  var localOCRReloadQueued = false;
  var managedMineruRequests = global.MEFinderTaskState.createLatest();
  var managedMineruView = global.MEFinderManagedMineruView;

  function stopLocalOCRPoll() {
    if (parserStore.localOCRPollTimer) clearTimeout(parserStore.localOCRPollTimer);
    parserStore.localOCRPollTimer = null;
  }

  function stopManagedMineruPoll() {
    if (parserStore.managedMineruPollTimer) clearTimeout(parserStore.managedMineruPollTimer);
    parserStore.managedMineruPollTimer = null;
  }

  /* ═══ MinerU API settings ═══ */
  function visionNode(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = String(text);
    return node;
  }
  function localOCREngineFields(providerId) {
    var prefix = providerId === 'ndlocr-lite' ? 'local-ocr-modern' : 'local-ocr-ancient';
    var section = document.querySelector('[data-local-ocr-engine="' + providerId + '"]');
    return {
      section: section,
      manual: section ? section.querySelector('details.local-ocr-manual') : null,
      enabled: document.getElementById(prefix + '-enabled'),
      python: document.getElementById(prefix + '-python'),
      script: document.getElementById(prefix + '-script'),
      hint: document.getElementById(prefix + '-hint'),
      toggleHint: document.getElementById(prefix + '-toggle-hint'),
      savePaths: document.getElementById(prefix + '-save-paths'),
      managedState: document.getElementById(prefix + '-managed-state'),
      installHint: document.getElementById(prefix + '-install-hint'),
      progress: document.getElementById(prefix + '-progress'),
      install: document.getElementById(prefix + '-install'),
      validate: document.getElementById(prefix + '-validate'),
      uninstall: document.getElementById(prefix + '-uninstall'),
      cancel: document.getElementById(prefix + '-cancel')
    };
  }

  function localOCRTransferSummary(managed) {
    if (!managed.total_bytes) return '';
    var summary = localOCRByteSize(managed.downloaded_bytes) + ' / ' + localOCRByteSize(managed.total_bytes);
    if (managed.downloaded_bytes >= managed.total_bytes) return summary + ' · 即将完成';
    if (!managed.download_speed_bps || managed.eta_seconds == null) return summary + ' · 正在检测网速…';
    return summary + ' · ' + localOCRByteSize(managed.download_speed_bps) + '/s · ' + localOCREstimatedWait(managed.eta_seconds);
  }

  function renderLocalOCRInstaller(config) {
    var installer = config.installer || {supported:false, engines:[]};
    var managedEngines = {};
    (installer.engines || []).forEach(function(engine) {
      managedEngines[engine.provider_id] = engine;
    });
    var active = false;
    (config.engines || []).forEach(function(engine) {
      var fields = localOCREngineFields(engine.provider_id);
      var managed = managedEngines[engine.provider_id] || {state:'not_installed', managed:false};
      var busy = ['downloading','verifying','extracting','provisioning','validating','cleaning'].indexOf(managed.state) >= 0;
      active = active || busy;
      var installed = !!managed.managed;
      var labels = {
        downloading:'下载中', verifying:'校验中', extracting:'解压中',
        provisioning:'配置环境中', validating:'验证中', cleaning:'清理中'
      };
      if (fields.managedState) {
        fields.managedState.className = 'settings-status ' + (installed ? 'ready' : 'warning');
        // 上次操作失败的组件既不是「已安装」也不该只写「未安装」——失败本身要说出来。
        fields.managedState.textContent = labels[managed.state]
          || (managed.update_available ? '可更新 · tag ' + managed.tag
            : installed ? '已安装 · tag ' + managed.tag
            : managed.error ? '安装失败'
            : engine.configured ? '手动配置' : '未安装');
      }
      if (fields.installHint) {
        var detail = managed.error ? '上次操作失败：' + managed.error : (managed.message || '');
        if (busy && managed.total_bytes) {
          detail += (detail ? ' · ' : '') + localOCRTransferSummary(managed);
        } else if (busy && managed.state === 'provisioning') {
          detail += (detail ? ' · ' : '') + '预计时间：正在估算…';
        }
        fields.installHint.textContent = detail || (installed ? '运行时和模型都装在 MEFinder 组件目录，不改动系统 Python 环境' : '安装时会一并下载模型，首次耗时取决于网络');
        fields.installHint.hidden = !busy && !managed.error;
      }
      if (fields.progress) {
        fields.progress.hidden = !busy;
        var bar = fields.progress.firstElementChild;
        if (bar) bar.style.width = managed.progress == null ? '18%' : Math.round(managed.progress * 100) + '%';
        fields.progress.classList.toggle('indeterminate', busy && managed.progress == null);
      }
      if (fields.install) {
        fields.install.hidden = (installed && !managed.update_available) || busy;
        fields.install.disabled = !installer.supported;
        (fields.install.querySelector?.('[data-install-label]') || fields.install).textContent = managed.update_available ? '更新组件'
          : (!installed && managed.error) ? '重试安装' : '安装';
        fields.install.onclick = function() {
          manageLocalOCRComponent(engine.provider_id, managed.update_available ? 'update' : 'install', fields.install);
        };
      }
      if (fields.validate) fields.validate.hidden = !installed || busy;
      if (fields.uninstall) fields.uninstall.hidden = !installed || busy;
      if (fields.cancel) fields.cancel.hidden = !busy;
      if (fields.enabled) fields.enabled.disabled = busy;
      var enabledLabel = fields.enabled ? fields.enabled.closest('.ui-switch') : null;
      if (enabledLabel) {
        enabledLabel.hidden = !installed && !engine.configured && !engine.enabled;
        enabledLabel.querySelector('.ui-switch-text').textContent = fields.enabled.checked ? '开启' : '关闭';
      }
      if (fields.installHint && installed && !busy && !managed.error) {
        fields.installHint.textContent = fields.enabled && fields.enabled.checked
          ? '导入图像型 PDF 时按文献语言自动使用，全程在本机运行'
          : '已安装，启用后可用于导入识别';
        fields.installHint.hidden = true;
      }
      if (fields.manual) fields.manual.hidden = installer.supported && !installed && !engine.configured;
      if (fields.python) fields.python.disabled = busy;
      if (fields.script) fields.script.disabled = busy;
      fields.savePaths.disabled = busy;
    });
    if (!installer.supported) {
      var status = document.getElementById('local-ocr-status');
      if (status) status.title = '当前平台不在安装矩阵中：' + (installer.platform || '未知');
    }
    var catalog = installer.catalog || {};
    var catalogStatus = document.getElementById('local-ocr-status');
    if (catalogStatus && catalog.last_checked_at) {
      catalogStatus.title = catalog.last_error
        ? '组件更新检查失败：' + catalog.last_error
        : '组件清单已自动检查；24 小时内不会重复请求';
    }
    if (parserStore.localOCRPollTimer) clearTimeout(parserStore.localOCRPollTimer);
    parserStore.localOCRPollTimer = active ? setTimeout(loadLocalOCRConfig, 700) : null;
  }

  function renderLocalOCRUnknown(reason) {
    parserStore.localOCRConfig = null;
    stopLocalOCRPoll();
    var status = document.getElementById('local-ocr-status');
    if (status) { status.className = 'settings-status warning'; status.textContent = '状态未知'; }
    var reload = document.getElementById('local-ocr-reload');
    if (reload) reload.hidden = false;
    ['ndlocr-lite', 'ndlkotenocr-lite'].forEach(function(providerId) {
      var fields = localOCREngineFields(providerId);
      if (fields.managedState) {
        fields.managedState.className = 'settings-status warning';
        fields.managedState.textContent = '状态未知';
      }
      if (fields.installHint) {
        fields.installHint.textContent = '读取组件状态失败：' + reason + '。请刷新状态后再安装';
      }
      if (fields.progress) fields.progress.hidden = true;
      [fields.install, fields.validate, fields.uninstall, fields.cancel].forEach(function(button) {
        if (button) button.hidden = true;
      });
      var enabledLabel = fields.enabled ? fields.enabled.closest('.ui-switch') : null;
      if (enabledLabel) enabledLabel.hidden = true;
      if (fields.manual) fields.manual.hidden = true;
      fields.savePaths.disabled = true;
    });
    global.MEFinder.visionProviders?.renderActiveChain?.();
    showToast('读取本地 OCR 设置失败：' + reason, 'danger');
  }

  function syncLocalOCRPath(input, value, submittedValue) {
    var clean = input.value === input.defaultValue || input.value.trim() === submittedValue;
    var draft = input.value;
    input.defaultValue = value;
    input.value = clean ? value : draft;
  }

  function renderLocalOCRConfig(config, savedPaths) {
    var reload = document.getElementById('local-ocr-reload');
    if (reload) reload.hidden = true;
    parserStore.localOCRConfig = config;
    (config.engines || []).forEach(function(engine) {
      var fields = localOCREngineFields(engine.provider_id);
      if (fields.enabled) fields.enabled.checked = !!engine.enabled;
      var submitted = savedPaths && savedPaths.provider_id === engine.provider_id ? savedPaths : {};
      syncLocalOCRPath(fields.python, engine.python_path || '', submitted.python_path);
      syncLocalOCRPath(fields.script, engine.script_path || '', submitted.script_path);
    });
    renderLocalOCRInstaller(config);
    syncLocalEnginesNav();
    global.MEFinder.visionProviders?.renderActiveChain?.();
  }

  // 侧栏计数与页头使用同一个口径：语种 OCR、本地 MinerU、本地 PaddleOCR 中已启用的数量。
  function syncLocalEnginesNav() {
    var badge = document.getElementById('local-engines-nav-count');
    var status = document.getElementById('local-ocr-status');
    var count = 0;
    var config = parserStore.localOCRConfig;
    ((config && config.engines) || []).forEach(function(engine) {
      if (engine.enabled && engine.configured) count += 1;
    });
    if (parserStore.mineruLocalConfig && parserStore.mineruLocalConfig.enabled) count += 1;
    if (parserStore.paddleOCREnabled) count += 1;
    if (badge) {
      badge.textContent = String(count);
      badge.hidden = count === 0;
    }
    if (status && config) {
      status.className = 'settings-status ' + (count ? 'ready' : '');
      status.textContent = '已启用 ' + count + ' 个本地引擎';
    }
  }

  async function loadLocalOCRConfig() {
    var status = document.getElementById('local-ocr-status');
    if (status && !parserStore.localOCRConfig) { status.className = 'settings-status'; status.textContent = '读取中…'; }
    if (localOCRSaving) {
      localOCRReloadQueued = true;
      return;
    }
    var token = localOCRRequests.begin();
    try {
      var response = await MEFinderApi.fetch('/api/local-ocr');
      var data = await response.json();
      if (!localOCRRequests.isCurrent(token)) return;
      if (!response.ok || data.error) throw new Error(data.error || '读取失败');
      renderLocalOCRConfig(data);
    } catch (error) {
      if (!localOCRRequests.isCurrent(token)) return;
      // DESIGN.md §2/§6：读取失败意味着状态未知，不是未安装；此时不得据错误状态
      // 触发安装或启用，只给「重新读取」。
      renderLocalOCRUnknown(error.message);
    }
    loadGeneralModelConfig();
    global.MEFinder.paddleOCR.load();
  }

  function localOCRPaths(fields) {
    return {python_path: fields.python.value.trim(), script_path: fields.script.value.trim()};
  }

  async function saveLocalOCREngine(providerId, changes, trigger) {
    var config = parserStore.localOCRConfig;
    var fields = localOCREngineFields(providerId);
    var toggle = 'enabled' in changes;
    var engine = config && config.engines.find(function(item) { return item.provider_id === providerId; });
    if (!engine || localOCRSaving) {
      if (toggle && engine) trigger.checked = !!engine.enabled;
      return;
    }
    var hint = toggle ? fields.toggleHint : fields.hint;
    var previousFocus = document.activeElement === trigger;
    var payload = Object.assign({action: 'update_engine', provider_id: providerId}, changes);
    localOCRSaving = true;
    localOCRRequests.invalidate();
    trigger.disabled = true;
    hint.classList.remove('is-error');
    hint.textContent = '正在保存…';
    if (toggle) trigger.closest('.ui-switch').querySelector('.ui-switch-text').textContent = trigger.checked ? '开启' : '关闭';
    try {
      var response = await MEFinderApi.fetch('/api/local-ocr', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload)
      });
      var data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || '保存失败');
      renderLocalOCRConfig(data, toggle ? null : payload);
      hint.textContent = toggle ? '已保存' : '路径已保存';
    } catch (error) {
      if (toggle) {
        trigger.checked = !!engine.enabled;
        trigger.closest('.ui-switch').querySelector('.ui-switch-text').textContent = trigger.checked ? '开启' : '关闭';
      }
      trigger.disabled = false;
      hint.classList.add('is-error');
      hint.textContent = (toggle ? '未能保存，已恢复原设置：' : '路径未保存：') + error.message;
      localOCRReloadQueued = localOCRReloadQueued || parserStore.localOCRPollTimer !== null;
    } finally {
      localOCRSaving = false;
      if (localOCRReloadQueued) {
        localOCRReloadQueued = false;
        stopLocalOCRPoll();
        loadLocalOCRConfig();
      }
      if (previousFocus && document.activeElement === document.body) trigger.focus({preventScroll:true});
    }
  }

  // 流程卡的「启用」复用本地引擎开关的状态、串行保存和失败回滚。
  async function enableLocalOcrEngines(providerIds) {
    for (const providerId of providerIds) {
      const trigger = localOCREngineFields(providerId).enabled;
      if (!trigger || trigger.disabled || trigger.checked || localOCRSaving) continue;
      trigger.checked = true;
      await saveLocalOCREngine(providerId, {enabled: true}, trigger);
    }
    const engines = parserStore.localOCRConfig?.engines || [];
    if (providerIds.some(id => !engines.some(engine => engine.provider_id === id && engine.enabled))) {
      showToast('部分语种 OCR 未能启用，请到「本地引擎」查看状态', 'danger');
    }
  }

  async function manageLocalOCRComponent(providerId, action, button) {
    var name = providerId === 'ndlocr-lite' ? '日文 OCR' : '古籍 OCR';
    if (action === 'uninstall' && !await showAppConfirm(
      '将删除该组件的模型、独立 Python 环境和自动填入的路径',
      {title:'卸载「' + name + '」？', tone:'danger', confirmText:'卸载', focusCancel:true, compact:true}
    )) return;
    // 操作一开始就作废在途轮询：它带回的是操作前的快照。
    localOCRRequests.invalidate();
    stopLocalOCRPoll();
    if (button) button.disabled = true;
    try {
      var response = await MEFinderApi.fetch('/api/local-ocr/component', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({provider_id:providerId, action:action})
      });
      var data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || '操作失败');
      await loadLocalOCRConfig();
    } catch (error) {
      showToast('本地 OCR 组件操作失败：' + error.message, 'danger');
      loadLocalOCRConfig();
    } finally {
      if (button) button.disabled = false;
    }
  }

  async function testLocalOCREngine(providerId, button) {
    var fields = localOCREngineFields(providerId);
    var payload = localOCRPaths(fields);
    button.disabled = true;
    button.textContent = '测试中…';
    fields.hint.classList.remove('is-error');
    fields.hint.textContent = '正在启动 CLI…';
    try {
      var response = await MEFinderApi.fetch('/api/local-ocr/test', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({provider_id: providerId, python_path: payload.python_path, script_path: payload.script_path})
      });
      var data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || '启动失败');
      if (fields.hint) fields.hint.textContent = '启动成功 · ' + data.latency_ms + ' ms';
    } catch (error) {
      fields.hint.classList.add('is-error');
      fields.hint.textContent = '启动失败：' + error.message;
    } finally {
      button.disabled = false;
      button.textContent = '测试手动入口';
    }
  }

  async function loadMineruConfig() {
    var status = document.getElementById('mineru-config-status');
    if (!status) return;
    parserStore.mineruConfigLoaded = false;
    parserStore.mineruConfigError = false;
    status.className = 'settings-subhead-meta';
    status.textContent = '读取中…';
    global.MEFinder.updateApiSettingsStatus?.();
    // 这份配置也带托管运行时快照，与托管轮询、操作共用同一份代次。
    var token = managedMineruRequests.begin();
    try {
      var resp = await MEFinderApi.fetch('/api/mineru-accounts');
      var data = await resp.json();
      if (!resp.ok || data.error) throw new Error(data.error || '读取失败');
      // 读取已保存的配置不能覆盖仍在编辑的服务地址。
      var apiBaseInput = document.getElementById('mineru-api-base');
      var serviceControl = document.getElementById('mineru-service-control');
      if (apiBaseInput && (!serviceControl || serviceControl.hidden)) {
        apiBaseInput.value = data.api_base || 'https://mineru.net';
      }
      var serviceAddress = document.getElementById('mineru-service-address');
      if (serviceAddress) serviceAddress.textContent = data.api_base || 'https://mineru.net';
      renderMineruLocalSettings(data.local_deployment || {}, managedMineruRequests.isCurrent(token));
      renderMineruAccounts(data, status);
      parserStore.mineruConfigLoaded = true;
      parserStore.mineruConfigError = false;
      global.MEFinder.updateApiSettingsStatus?.();
      global.MEFinder.visionProviders?.renderActiveChain?.();
    } catch (e) {
      parserStore.mineruConfigLoaded = false;
      parserStore.mineruConfigError = true;
      status.className = 'settings-subhead-meta is-warning';
      status.textContent = '读取失败';
      global.MEFinder.updateApiSettingsStatus?.();
      showToast('读取 MinerU 配置失败：' + e.message);
      // 本次读取已作废了在途的托管轮询；运行时仍在忙时要把轮询接上，否则卡片停在旧进度。
      if (managedMineruRequests.isCurrent(token) && parserStore.managedMineruWasBusy) loadManagedMineruStatus();
    }
  }

  function renderMineruLocalSettings(config, runtimeIsCurrent) {
    parserStore.mineruLocalConfig = config;
    var endpoint = document.getElementById('mineru-local-endpoint');
    var backend = document.getElementById('mineru-local-backend');
    var enabled = document.getElementById('mineru-local-enabled');
    if (endpoint) endpoint.value = config.endpoint || 'http://127.0.0.1:8000';
    if (backend) backend.value = config.backend || 'pipeline';
    if (enabled) enabled.checked = !!config.enabled;
    // 旧快照只更新表单，不改托管运行时卡片；更新的请求会渲染它。
    if (runtimeIsCurrent !== false) renderManagedMineru(config.managed_runtime || {});
    syncMineruLocalImportOption(!!config.enabled);
    syncLocalEnginesNav();
    var label = managedMineruSummaryLabel(config, config.managed_runtime || {});
    updateMineruLocalStatus(!!config.enabled, label, managedMineruMissingHere(config, config.managed_runtime || {}));
  }

  // 数据目录放在网盘里被多台电脑共用时，配置会写着「托管 Pipeline」，
  // 但组件是另一台电脑（另一个系统）装的，本机实际不可用；不能显示成绿色「已配置」。
  function managedMineruMissingHere(config, runtime) {
    if (!config.managed) return false;
    var profileId = config.managed_profile || 'pipeline';
    var profile = ((runtime || {}).profiles || []).find(function(item) { return item.profile === profileId; });
    return !!profile && !profile.installed;
  }

  function managedMineruSummaryLabel(config, runtime) {
    if (!config.managed) {
      if (config.enabled) return '自部署已配置';
      return runtime?.profiles?.some(profile => profile.installed) ? '已安装 · 未启用' : '';
    }
    if (managedMineruMissingHere(config, runtime)) return '本机未安装';
    var service = (runtime || {}).service || {};
    if (!service.running) return '已配置，未启动';
    var profile = service.profile || config.managed_profile;
    return (profile === 'vlm' ? 'VLM' : 'Pipeline') + ' 运行中';
  }

  // 托管运行时卡片由 70-managed-mineru-view.js（Vue）渲染；这里只写它的 store，
  // 并负责依赖运行时状态的轮询与「本地部署」总状态。
  function renderManagedMineru(runtime) {
    managedMineruView.setRuntime(runtime, parserStore.mineruLocalConfig);
    var active = managedMineruView.cardView().active;
    if (parserStore.mineruLocalConfig.managed || !parserStore.mineruLocalConfig.enabled) {
      updateMineruLocalStatus(
        !!parserStore.mineruLocalConfig.enabled,
        managedMineruSummaryLabel(parserStore.mineruLocalConfig, runtime),
        managedMineruMissingHere(parserStore.mineruLocalConfig, runtime)
      );
    }
    var installLabel = document.getElementById('mineru-local-action-label');
    if (installLabel) installLabel.textContent = active || runtime.profiles?.some(profile => profile.installed) ? '管理组件' : '安装';
    stopManagedMineruPoll();
    if (active) parserStore.managedMineruPollTimer = setTimeout(loadManagedMineruStatus, 900);
    if (parserStore.managedMineruWasBusy && !active) loadMineruConfig();
    parserStore.managedMineruWasBusy = active;
  }

  async function checkManagedMineruUpdates() {
    managedMineruView.setChecking(true);
    managedMineruView.setNotice('正在查询可用版本…');
    var token = managedMineruRequests.begin();
    stopManagedMineruPoll();
    try {
      var response = await MEFinderApi.fetch('/api/mineru-local/component', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action: 'check-updates'})
      });
      var data = await response.json();
      if (!managedMineruRequests.isCurrent(token)) return;
      if (!response.ok || data.error) throw new Error(data.error || '查询失败');
      renderManagedMineru(data.managed_runtime || data);
    } catch (error) {
      if (!managedMineruRequests.isCurrent(token)) return;
      managedMineruView.setChecking(false);
      managedMineruView.setNotice('查询版本失败：' + error.message);
    }
  }

  async function loadManagedMineruStatus() {
    var token = managedMineruRequests.begin();
    try {
      var response = await MEFinderApi.fetch('/api/mineru-local/component');
      var data = await response.json();
      if (!managedMineruRequests.isCurrent(token)) return;
      if (!response.ok || data.error) throw new Error(data.error || '读取失败');
      renderManagedMineru(data);
    } catch (error) {
      if (!managedMineruRequests.isCurrent(token)) return;
      managedMineruView.setNotice('读取托管运行时失败：' + error.message);
    }
  }

  async function manageMineruComponent(profile, action) {
    if ((action === 'install' || action === 'update') && !await showAppConfirm(
      '将创建独立 Python 环境并下载 MinerU 模型，最多可能占用约 20GB 磁盘',
      {title:'下载安装本地 MinerU？', confirmText:'开始安装'}
    )) return;
    if (action === 'uninstall' && !await showAppConfirm(
      '将删除该配置的 MinerU 运行时、依赖和本地模型',
      {title:'卸载本地 MinerU？', tone:'warning', confirmText:'卸载'}
    )) return;
    var token = managedMineruRequests.begin();
    stopManagedMineruPoll();
    managedMineruView.setPending(profile, action, true);
    try {
      var response = await MEFinderApi.fetch('/api/mineru-local/component', {
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({profile:profile, action:action})
      });
      var data = await response.json();
      if (!managedMineruRequests.isCurrent(token)) return;
      if (!response.ok || data.error) throw new Error(data.error || '操作失败');
      renderManagedMineru(data.managed_runtime || {});
    } catch (error) {
      if (!managedMineruRequests.isCurrent(token)) return;
      showToast('本地 MinerU 组件操作失败：' + error.message, 'danger');
      loadManagedMineruStatus();
    } finally {
      managedMineruView.setPending(profile, action, false);
    }
  }

  function syncMineruLocalImportOption(enabled) {
    var option = document.getElementById('mineru-local-parse-option');
    if (!option) return;
    option.hidden = !enabled;
    var input = option.querySelector('input[name="pdf-parse-mode"]');
    if (!enabled && input && input.checked) {
      var automatic = document.querySelector('input[name="pdf-parse-mode"][value="auto"]');
      if (automatic) automatic.checked = true;
    } else if (enabled && input && settingsStore.currentPdfParseMode === 'mineru-local') {
      input.checked = true;
    }
  }

  function updateMineruLocalStatus(enabled, label, unavailable) {
    var status = document.getElementById('mineru-local-status');
    if (!status) return;
    status.className = 'settings-status' + (unavailable ? ' warning' : enabled ? ' ready' : '');
    status.textContent = label || (enabled ? '已启用' : '未安装');
  }

  function mineruLocalPayload() {
    return {
      endpoint: document.getElementById('mineru-local-endpoint').value.trim(),
      backend: document.getElementById('mineru-local-backend').value.trim(),
      enabled: document.getElementById('mineru-local-enabled').checked
    };
  }

  async function saveMineruLocalSettings() {
    var button = document.getElementById('mineru-local-save');
    var hint = document.getElementById('mineru-local-hint');
    button.disabled = true;
    button.textContent = '保存中…';
    if (hint) hint.textContent = '';
    try {
      var response = await MEFinderApi.fetch('/api/mineru-local', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(mineruLocalPayload())
      });
      var data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || '保存失败');
      renderMineruLocalSettings(data);
      global.MEFinder.importJobs.snapshot().filter(function(item) {
        return item.jobId && (item.status === 'failed' || item.status === 'paused');
      }).forEach(function(item) { global.MEFinder.imports.pollJob(item.id); });
      if (hint) hint.textContent = data.enabled ? '已保存；导入时可直接选择「本地 MinerU」' : '已关闭本地部署选项';
    } catch (error) {
      if (hint) hint.textContent = '未保存：' + error.message;
    } finally {
      button.disabled = false;
      button.textContent = '保存设置';
    }
  }

  function mineruLocalDetectionLabel(data) {
    var labels = {'tasks': 'MinerU 3.x 任务接口', 'v1-jobs': 'MinerU 4.x /v1 接口'};
    var protocol = labels[String(data.protocol || '')] || '';
    var version = String(data.mineru_version || '').trim();
    if (protocol && version) return protocol + ' · ' + version;
    return protocol || (version ? '版本 ' + version : '');
  }

  async function testMineruLocalConnection() {
    var button = document.getElementById('mineru-local-test');
    var hint = document.getElementById('mineru-local-hint');
    button.disabled = true;
    button.textContent = '检测中…';
    if (hint) hint.textContent = '正在连接本地服务…';
    try {
      var response = await MEFinderApi.fetch('/api/mineru-local/test', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(mineruLocalPayload())
      });
      var data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || '连接失败');
      if (hint) {
        // 让检测结论带上握手到的接口代数与版本：用户自己升级 MinerU 后，
        // 这里就是「软件认出来了」的凭证。
        var detected = mineruLocalDetectionLabel(data);
        hint.textContent = '连接成功 · ' + data.latency_ms + ' ms' + (detected ? ' · ' + detected : '');
      }
      var runtime = parserStore.mineruLocalConfig.managed_runtime || {};
      var service = runtime.service || {};
      updateMineruLocalStatus(true, parserStore.mineruLocalConfig.managed
        ? managedMineruSummaryLabel(parserStore.mineruLocalConfig, {service:{running:true, profile:service.profile || parserStore.mineruLocalConfig.managed_profile}})
        : '自部署运行中');
    } catch (error) {
      if (hint) hint.textContent = '连接失败：' + error.message;
      var status = document.getElementById('mineru-local-status');
      if (status) { status.className = 'settings-status warning'; status.textContent = parserStore.mineruLocalConfig.managed ? '托管未连接' : '自部署未连接'; }
    } finally {
      button.disabled = false;
      button.textContent = '检测连接';
    }
  }

  function default90DaysIso() {
    var d = new Date();
    d.setDate(d.getDate() + 90);
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }

  function mineruSvgEl(paths, cls, viewBox) {
    var ns = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(ns, 'svg');
    if (cls) svg.setAttribute('class', cls);
    svg.setAttribute('viewBox', viewBox || '0 0 20 20');
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '1.8');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    svg.setAttribute('aria-hidden', 'true');
    paths.forEach(function(item) {
      var shape = document.createElementNS(ns, item.tag || 'path');
      Object.keys(item).forEach(function(k) {
        if (k !== 'tag') shape.setAttribute(k, item[k]);
      });
      svg.appendChild(shape);
    });
    return svg;
  }

  function mineruBrandAvatar() {
    var box = visionNode('span', 'brand-avatar');
    var img = document.createElement('img');
    img.src = '/static/brands/mineru.svg';
    img.alt = '';
    img.className = 'a2-mono-dark';
    box.appendChild(img);
    return box;
  }

  function mineruStatusPill(label, toneClass) {
    var pill = visionNode('span', 'status-pill' + (toneClass ? ' ' + toneClass : ''));
    var dot = visionNode('span', 'status-dot');
    dot.setAttribute('aria-hidden', 'true');
    pill.appendChild(dot);
    pill.appendChild(document.createTextNode(label));
    return pill;
  }

  function mineruAccountStatusInfo(item) {
    if (!item.enabled) return {label: '已停用', cls: ''};
    if (!item.configured) return {label: '缺少 Token', cls: 'is-warning'};
    if (item.health_status === 'unauthorized') return {label: '认证失效', cls: 'is-danger'};
    if (item.health_status === 'cooldown') return {label: '冷却中', cls: 'is-warning'};
    var probe = parserStore.mineruProbeResults[item.account_id];
    if (probe === 'ok') return {label: '已连通', cls: 'is-ready'};
    if (probe === 'failed') return {label: '连接失败', cls: 'is-danger'};
    return {label: '尚未检测', cls: ''};
  }

  function mineruServiceBaseValue() {
    var input = document.getElementById('mineru-api-base');
    return (input && input.value.trim()) || 'https://mineru.net';
  }

  function renderMineruAccounts(data, status) {
    parserStore.mineruAccounts = Array.isArray(data.accounts) ? data.accounts : [];
    parserStore.mineruAccounts.sort(function(left, right) {
      return String(left.display_name || left.account_id || '').localeCompare(
        String(right.display_name || right.account_id || ''),
        'zh-CN',
        {numeric:true, sensitivity:'base'}
      );
    });
    parserStore.mineruStatistics = data.statistics || {parsed_book_count:0, parsed_page_count:0, credentials:[]};
    renderMineruAccountList();
    var addButton = document.getElementById('mineru-add-account');
    if (addButton) addButton.hidden = false;
    var enabledCount = parserStore.mineruAccounts.filter(function(item) { return item.enabled && item.configured; }).length;
    if (status) {
      status.className = 'settings-subhead-meta' + (enabledCount ? ' is-ready' : ' is-warning');
      status.textContent = enabledCount ? enabledCount + ' 个账号已启用'
        : parserStore.mineruAccounts.length ? '账号均未启用' : '尚未添加账号';
    }
    global.MEFinder.updateApiSettingsStatus?.();
    global.MEFinder.visionProviders?.renderActiveChain?.();
  }

  function renderMineruAccountList() {
    var list = document.getElementById('mineru-account-list');
    if (!list) return;
    list.replaceChildren();
    if (!parserStore.mineruAccounts.length) {
      var empty = visionNode('div', 'ledger-empty');
      var emptyCopy = visionNode('div', 'ledger-empty-copy');
      emptyCopy.appendChild(visionNode('strong', null, '尚未添加 MinerU 账号'));
      emptyCopy.appendChild(visionNode('small', null, '官方提供免费云解析额度；填写 API Token 即可启用，配置仅存本机'));
      empty.appendChild(emptyCopy);
      var emptyBtn = visionNode('button', 'action-btn sm primary', '+ 添加账号');
      emptyBtn.type = 'button';
      emptyBtn.dataset.action = 'templateClick102';
      empty.appendChild(emptyBtn);
      list.appendChild(empty);
      return;
    }
    parserStore.mineruAccounts.forEach(function(item) {
      var st = mineruAccountStatusInfo(item);
      var row = visionNode('div', 'mineru-account-row' + (item.enabled ? '' : ' is-paused'));
      row.dataset.accountId = item.account_id;
      var main = visionNode('div', 'entity-main');
      main.appendChild(mineruBrandAvatar());
      var copy = visionNode('div', 'entity-copy');
      var titleLine = visionNode('div', 'entity-title-line');
      titleLine.appendChild(visionNode('strong', null, item.display_name || item.account_id));
      titleLine.appendChild(mineruStatusPill(st.label, st.cls));
      copy.appendChild(titleLine);
      var metaText = (item.configured ? '密钥已保存' : '未填写 Token')
        + ' · ' + (item.expires_at ? '到期 ' + item.expires_at.replace(/-/g, '/') : '到期日未设置')
        + (item.enabled ? '' : ' · 停用期间不分配任务');
      var meta = visionNode('div', 'entity-meta-line', metaText);
      copy.appendChild(meta);
      main.appendChild(copy);
      row.appendChild(main);

      var controls = visionNode('div', 'entity-controls');
      var testBtn = visionNode('button', 'action-btn sm quiet', '检测');
      testBtn.type = 'button';
      testBtn.dataset.accountId = item.account_id;
      testBtn.dataset.action = 'testMineruConnection';
      testBtn.setAttribute('aria-label', '检测 ' + (item.display_name || item.account_id));
      controls.appendChild(testBtn);

      var editBtn = visionNode('button', 'action-btn sm', '配置账号');
      editBtn.type = 'button';
      editBtn.dataset.accountId = item.account_id;
      editBtn.dataset.action = 'selectMineruAccount';
      editBtn.setAttribute('aria-label', '配置账号 ' + (item.display_name || item.account_id));
      controls.appendChild(editBtn);

      var divider = visionNode('span', 'controls-divider');
      divider.setAttribute('aria-hidden', 'true');
      controls.appendChild(divider);

      var switchLabel = visionNode('label', 'ui-switch');
      switchLabel.title = item.enabled ? '停用账号' : '启用账号';
      var input = document.createElement('input');
      input.type = 'checkbox';
      input.role = 'switch';
      input.dataset.accountId = item.account_id;
      input.checked = !!item.enabled;
      input.dataset.actionChange = 'toggleMineruAccountEnabled';
      switchLabel.appendChild(input);
      var track = visionNode('span', 'ui-switch-track');
      track.setAttribute('aria-hidden', 'true');
      switchLabel.appendChild(track);
      switchLabel.appendChild(visionNode('span', 'visually-hidden', (item.enabled ? '停用' : '启用') + ' ' + (item.display_name || item.account_id)));
      controls.appendChild(switchLabel);

      row.appendChild(controls);
      list.appendChild(row);
    });
  }

  function startEditMineruService() {
    var control = document.getElementById('mineru-service-control');
    var edit = document.getElementById('mineru-service-edit');
    var address = document.getElementById('mineru-service-address');
    if (control) control.hidden = false;
    if (edit) edit.hidden = true;
    if (address) address.hidden = true;
    var input = document.getElementById('mineru-api-base');
    if (input) { input.value = (address && address.textContent) || input.value; input.focus(); }
  }

  function cancelEditMineruService() {
    var control = document.getElementById('mineru-service-control');
    var edit = document.getElementById('mineru-service-edit');
    var address = document.getElementById('mineru-service-address');
    if (control) control.hidden = true;
    if (edit) { edit.hidden = false; edit.focus(); }
    if (address) {
      address.hidden = false;
      var input = document.getElementById('mineru-api-base');
      if (input) input.value = address.textContent;
    }
  }

  var mineruModalPendingChain = null;
  var mineruModalActive = false;

  function buildMineruModalEyeButton() {
    var btn = visionNode('button', 'action-btn sm settings-secret-toggle');
    btn.id = 'mineru-token-toggle';
    btn.type = 'button';
    btn.setAttribute('aria-label', '显示');
    var eyeOn = mineruSvgEl([
      {tag: 'path', d: 'M1.5 10s3.2-5 8.5-5 8.5 5 8.5 5-3.2 5-8.5 5-8.5-5-8.5-5Z'},
      {tag: 'circle', cx: '10', cy: '10', r: '2.5'}
    ], 'icon-eye');
    var eyeOff = mineruSvgEl([
      {tag: 'path', d: 'm3 3 14 14'},
      {tag: 'path', d: 'M8.5 5.2A8.8 8.8 0 0 1 10 5c5.3 0 8.5 5 8.5 5a14.4 14.4 0 0 1-3 3.4'},
      {tag: 'path', d: 'M6.2 6.5C3.5 8 1.5 10 1.5 10s3.2 5 8.5 5c1.5 0 2.9-.3 4-.9'}
    ], 'icon-eye-off');
    btn.appendChild(eyeOn);
    btn.appendChild(eyeOff);
    btn.addEventListener('click', function() { toggleMineruSecret('mineru-token', 'mineru-token-toggle'); });
    return btn;
  }

  function returnFromMineruModalToChain() {
    var chain = mineruModalPendingChain;
    mineruModalPendingChain = null;
    mineruModalActive = false;
    parserStore.mineruSelectedAccountId = '';
    if (chain && global.MEFinder.visionProviders?.openChainModal) {
      global.MEFinder.visionProviders.openChainModal(chain);
      return true;
    }
    return false;
  }

  function closeMineruAccountDialog(skipReturn) {
    mineruModalActive = false;
    parserStore.mineruSelectedAccountId = '';
    if (!skipReturn && mineruModalPendingChain) {
      returnFromMineruModalToChain();
      return;
    }
    mineruModalPendingChain = null;
    global.MEFinder.visionProviders?.closeSheetModal?.({restoreFocus: true});
  }

  function setMineruModalTestPill(label, toneClass) {
    var host = document.getElementById('mineru-modal-test-pill');
    if (!host) return;
    host.className = 'status-pill' + (toneClass ? ' ' + toneClass : '');
    var dot = visionNode('span', 'status-dot');
    dot.setAttribute('aria-hidden', 'true');
    host.replaceChildren(dot, document.createTextNode(label));
  }

  async function testMineruModalDraft() {
    var tokenInput = document.getElementById('mineru-token');
    var accountIdInput = document.getElementById('mineru-account-id');
    var testBtn = document.getElementById('mineru-account-test');
    var tokenVal = tokenInput ? tokenInput.value.trim() : '';
    var accountId = accountIdInput ? accountIdInput.value.trim() : '';
    var existing = accountId ? parserStore.mineruAccounts.find(function(a) { return a.account_id === accountId; }) : null;
    if (!tokenVal && !(existing && existing.configured)) {
      mineruDialogError('请先填写 API Token 再测试连接');
      if (tokenInput) tokenInput.focus();
      return;
    }
    var errBox = document.getElementById('mineru-dialog-error');
    if (errBox) { errBox.hidden = true; errBox.textContent = ''; }
    if (testBtn) { testBtn.disabled = true; testBtn.textContent = '检测中…'; }
    setMineruModalTestPill('测试连接中…', '');
    try {
      // 账号弹窗独立于服务地址编辑，测试也只使用已保存的服务地址。
      var body = tokenVal ? {token: tokenVal} : {account_id: accountId};
      var resp = await MEFinderApi.fetch('/api/mineru-accounts/test', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(body)
      });
      var data = await resp.json();
      if (!resp.ok || data.error) throw new Error(data.error || '测试失败');
      setMineruModalTestPill('已连通 · ' + data.latency_ms + ' ms', 'is-ready');
      if (!tokenVal && accountId) {
        parserStore.mineruProbeResults[accountId] = 'ok';
        renderMineruAccountList();
        global.MEFinder.visionProviders?.renderActiveChain?.();
      }
    } catch (e) {
      setMineruModalTestPill('连接失败 · ' + e.message, 'is-danger');
      if (!tokenVal && accountId) {
        parserStore.mineruProbeResults[accountId] = 'failed';
        renderMineruAccountList();
        global.MEFinder.visionProviders?.renderActiveChain?.();
      }
    } finally {
      if (testBtn) { testBtn.disabled = false; testBtn.textContent = '测试连接'; }
    }
  }

  function openMineruAccountModal(item, options) {
    var opts = options || {};
    var editing = !!item;
    var firstAccount = parserStore.mineruAccounts.length === 0;
    mineruModalPendingChain = opts.pendingChain || null;
    mineruModalActive = true;
    parserStore.mineruSelectedAccountId = editing ? item.account_id : '';

    var bodyNodes = [];
    var hiddenId = document.createElement('input');
    hiddenId.type = 'hidden';
    hiddenId.id = 'mineru-account-id';
    hiddenId.value = editing ? item.account_id : '';
    bodyNodes.push(hiddenId);

    // 1. 账号名称
    var nameGroup = visionNode('div', 'field-group');
    var nameLabel = visionNode('label', 'field-label');
    nameLabel.setAttribute('for', 'mineru-account-name');
    var nameLeft = visionNode('span', 'field-label-left', '账号名称');
    nameLeft.appendChild(visionNode('span', 'field-req', '*'));
    nameLabel.appendChild(nameLeft);
    nameGroup.appendChild(nameLabel);
    var nameInput = visionNode('input', 'settings-input');
    nameInput.id = 'mineru-account-name';
    nameInput.type = 'text';
    nameInput.placeholder = '例如：工作账号';
    nameInput.value = editing ? (item.display_name || '') : (firstAccount ? 'MinerU 账号' : 'MinerU 账号 ' + (parserStore.mineruAccounts.length + 1));
    nameGroup.appendChild(nameInput);
    bodyNodes.push(nameGroup);

    // 2. API Token
    var default90 = default90DaysIso();
    var tokenGroup = visionNode('div', 'field-group');
    var tokenLabel = visionNode('label', 'field-label');
    tokenLabel.setAttribute('for', 'mineru-token');
    var tokenLeft = visionNode('span', 'field-label-left', 'API Token');
    if (!editing) tokenLeft.appendChild(visionNode('span', 'field-req', '*'));
    tokenLabel.appendChild(tokenLeft);
    var openPageBtn = visionNode('button', 'field-link', '前往 MinerU 获取 Token ↗');
    openPageBtn.id = 'mineru-token-open-page';
    openPageBtn.type = 'button';
    openPageBtn.addEventListener('click', openMineruTokenPage);
    tokenLabel.appendChild(openPageBtn);
    tokenGroup.appendChild(tokenLabel);
    var secretWrap = visionNode('div', 'secret-wrap');
    var tokenInput = visionNode('input', 'settings-input settings-input--mono');
    tokenInput.id = 'mineru-token';
    tokenInput.type = 'password';
    tokenInput.autocomplete = 'off';
    tokenInput.spellcheck = false;
    tokenInput.placeholder = editing ? '留空则保留当前已保存的 Token' : '粘贴 MinerU API Token 或完整 Bearer 值';
    secretWrap.appendChild(tokenInput);
    secretWrap.appendChild(buildMineruModalEyeButton());
    tokenGroup.appendChild(secretWrap);
    var tokenHelp = visionNode('div', 'field-hint', editing ? '留空即保留原 Token；填写新 Token 后需重新检测连接' : '新账号必填，支持原始 Token 或 Bearer 前缀，配置仅存本机');
    tokenHelp.id = 'mineru-token-help';
    tokenGroup.appendChild(tokenHelp);
    bodyNodes.push(tokenGroup);

    // 3. 到期日期 (native calendar, default +90d on add)
    var expGroup = visionNode('div', 'field-group');
    var expLabel = visionNode('label', 'field-label');
    expLabel.setAttribute('for', 'mineru-expires-at');
    var expLeft = visionNode('span', 'field-label-left', '到期日期');
    expLeft.appendChild(visionNode('span', 'field-optional', '(可选)'));
    expLabel.appendChild(expLeft);
    expGroup.appendChild(expLabel);
    var expInput = visionNode('input', 'settings-input');
    expInput.id = 'mineru-expires-at';
    expInput.type = 'date';
    expInput.value = editing ? (item.expires_at || '') : default90;
    expGroup.appendChild(expInput);
    expGroup.appendChild(visionNode(
      'div',
      'field-hint',
      editing ? '用于提示账号到期日，留空表示不设置' : '已默认选好 90 天后（' + default90 + '），点日历可自行调整'
    ));
    bodyNodes.push(expGroup);

    // 4. 接口测试行 (placed above modal footer)
    var testRow = visionNode('div', 'modal-test-row');
    var testCopy = visionNode('div', 'modal-test-copy');
    testCopy.appendChild(visionNode('span', 'modal-test-title', '接口测试'));
    var initSt = editing ? mineruAccountStatusInfo(item) : {label: '待测试', cls: ''};
    var pill = mineruStatusPill(initSt.label, initSt.cls);
    pill.id = 'mineru-modal-test-pill';
    testCopy.appendChild(pill);
    testRow.appendChild(testCopy);
    var testBtn = visionNode('button', 'action-btn sm', '测试连接');
    testBtn.id = 'mineru-account-test';
    testBtn.type = 'button';
    testBtn.addEventListener('click', testMineruModalDraft);
    testRow.appendChild(testBtn);
    bodyNodes.push(testRow);

    var errHint = visionNode('div', 'field-hint is-error', '');
    errHint.id = 'mineru-dialog-error';
    errHint.hidden = true;
    errHint.setAttribute('role', 'alert');
    bodyNodes.push(errHint);

    // Footer actions
    var footerLeft = [];
    if (editing) {
      var delBtn = visionNode('button', 'action-btn sm danger-quiet mineru-remove-btn', '删除账号');
      delBtn.id = 'mineru-modal-delete';
      delBtn.type = 'button';
      delBtn.dataset.accountId = item.account_id;
      delBtn.addEventListener('click', function() { deleteMineruAccount(delBtn); });
      footerLeft.push(delBtn);
    }
    var cancelBtn = visionNode('button', 'action-btn sm', mineruModalPendingChain ? '返回上一步' : '取消');
    cancelBtn.id = 'mineru-account-cancel';
    cancelBtn.type = 'button';
    cancelBtn.addEventListener('click', function() { closeMineruAccountDialog(); });

    var saveBtn = visionNode('button', 'action-btn sm primary', editing ? '保存修改' : '保存账号');
    saveBtn.id = 'mineru-account-save';
    saveBtn.type = 'button';
    saveBtn.addEventListener('click', function(ev) { saveMineruConfig(ev); });

    if (global.MEFinder.visionProviders?.openSheetModal) {
      global.MEFinder.visionProviders.openSheetModal({
        compact: true,
        avatar: mineruBrandAvatar(),
        title: editing ? '配置账号 · ' + (item.display_name || item.account_id) : '添加 MinerU 账号',
        titleId: 'mineru-editor-title',
        badge: {text: '免费', cls: 'tier-badge is-free'},
        subtitle: '官方在线解析账号 · API Key 与状态只保存在本机',
        onBack: mineruModalPendingChain ? returnFromMineruModalToChain : null,
        onClose: function() { closeMineruAccountDialog(); },
        onEnter: function(ev) {
          if (ev.target && ev.target.matches('input') && ev.target.id !== 'mineru-account-save') {
            ev.preventDefault();
            saveMineruConfig();
          }
        },
        bodyNodes: bodyNodes,
        footerLeft: footerLeft,
        footerRight: [cancelBtn, saveBtn],
        initialFocus: opts.focusName === false ? null : nameInput
      });
    }
  }

  async function openMineruTokenPage() {
    try {
      var resp = await MEFinderApi.fetch('/api/open-mineru-token', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'
      });
      var data = await resp.json();
      if (!resp.ok || !data.ok) throw new Error(data.error || '打开失败');
    } catch (e) {
      showToast('打开 MinerU 失败：' + e.message, 'danger');
    }
  }

  function startAddMineruAccount(shouldFocus) {
    openMineruAccountModal(null, {focusName: shouldFocus !== false});
  }

  function selectMineruAccount(accountId) {
    var item = parserStore.mineruAccounts.find(function(account) { return account.account_id === accountId; });
    if (!item) return;
    openMineruAccountModal(item, {focusName: true});
  }

  function openMineruAccountDialog() { startAddMineruAccount(true); }

  function mineruDialogError(message) {
    var error = document.getElementById('mineru-dialog-error');
    if (!error) return;
    error.textContent = message;
    error.hidden = false;
  }

  function toggleMineruSecret(inputId, buttonId) {
    var input = document.getElementById(inputId);
    var button = document.getElementById(buttonId);
    if (!input || !button) return;
    var visible = input.type === 'text';
    input.type = visible ? 'password' : 'text';
    if (button.classList.contains('settings-secret-toggle')) {
      button.classList.toggle('is-visible', !visible);
      button.setAttribute('aria-label', visible ? '显示' : '隐藏');
    } else {
      button.textContent = visible ? '显示' : '隐藏';
    }
  }

  async function saveMineruConfig(event) {
    if (event) event.preventDefault();
    var accountId = document.getElementById('mineru-account-id').value.trim();
    var saveButton = document.getElementById('mineru-account-save');
    var existing = parserStore.mineruAccounts.find(function(account) { return account.account_id === accountId; });
    var payload = {
      account_id: accountId || null,
      display_name: document.getElementById('mineru-account-name').value.trim(),
      token: document.getElementById('mineru-token').value.trim(),
      expires_at: document.getElementById('mineru-expires-at').value,
      enabled: existing ? !!existing.enabled : true
    };
    if (!payload.display_name) { mineruDialogError('请填写账号名称'); return; }
    if (!accountId && !payload.token) { mineruDialogError('新账号必须填写 API Token'); return; }
    var idleLabel = accountId ? '保存修改' : '保存账号';
    saveButton.disabled = true;
    saveButton.textContent = '保存中…';
    try {
      var resp = await MEFinderApi.fetch('/api/mineru-accounts', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload)
      });
      var data = await resp.json();
      if (!resp.ok || data.error) throw new Error(data.error || '保存失败');
      parserStore.mineruSelectedAccountId = data.saved_account_id || accountId;
      if (payload.token) delete parserStore.mineruProbeResults[parserStore.mineruSelectedAccountId];
      parserStore.mineruConfigLoaded = false;
      await loadMineruConfig();
      if (!returnFromMineruModalToChain()) {
        closeMineruAccountDialog(true);
        var addBtn = document.getElementById('mineru-add-account');
        if (addBtn) addBtn.focus({preventScroll: true});
      }
      showToast(accountId ? 'MinerU 账号已更新' : 'MinerU 账号已添加', 'success');
    } catch (e) {
      mineruDialogError('账号未保存：' + e.message);
    } finally {
      if (document.body.contains(saveButton)) {
        saveButton.disabled = false;
        saveButton.textContent = idleLabel;
      }
    }
  }

  async function saveMineruServiceAddress() {
    var button = document.getElementById('mineru-service-save');
    var status = document.getElementById('mineru-config-status');
    var apiBase = mineruServiceBaseValue();
    parserStore.mineruProbeResults = {};
    button.disabled = true;
    button.textContent = '保存中…';
    try {
      var resp = await MEFinderApi.fetch('/api/mineru-accounts/service', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({api_base: apiBase})
      });
      var data = await resp.json();
      if (!resp.ok || data.error) throw new Error(data.error || '保存失败');
      document.getElementById('mineru-api-base').value = data.api_base || apiBase;
      var address = document.getElementById('mineru-service-address');
      if (address) address.textContent = data.api_base || apiBase;
      cancelEditMineruService();
      renderMineruAccountList();
      global.MEFinder.visionProviders?.renderActiveChain?.();
      if (status) { status.className = 'settings-subhead-meta'; status.textContent = '地址已保存，需重新检测'; }
    } catch (e) {
      showToast('MinerU 服务地址未保存：' + e.message, 'danger');
    } finally {
      button.disabled = false;
      button.textContent = '保存';
    }
  }

  async function toggleMineruAccountEnabled(input) {
    var item = parserStore.mineruAccounts.find(function(account) { return account.account_id === input.dataset.accountId; });
    if (!item) return;
    var previous = !!item.enabled;
    item.enabled = !!input.checked;
    renderMineruAccountList();
    global.MEFinder.visionProviders?.renderActiveChain?.();
    try {
      var resp = await MEFinderApi.fetch('/api/mineru-accounts', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          account_id: item.account_id,
          display_name: item.display_name,
          token: '',
          expires_at: item.expires_at || '',
          enabled: item.enabled
        })
      });
      var data = await resp.json();
      if (!resp.ok || data.error) throw new Error(data.error || '保存失败');
      renderMineruAccounts(data, document.getElementById('mineru-config-status'));
    } catch (e) {
      item.enabled = previous;
      renderMineruAccountList();
      global.MEFinder.visionProviders?.renderActiveChain?.();
      showToast('账号状态未保存：' + e.message, 'danger');
    }
  }

  async function deleteMineruAccount(button) {
    var list = document.getElementById('mineru-account-list');
    if (list && list.getAttribute('aria-busy') === 'true') return;
    var accountId = button.dataset.accountId;
    var item = parserStore.mineruAccounts.find(function(account) { return account.account_id === accountId; });
    if (!item) return;
    button.focus({preventScroll:true});
    if (!await showAppConfirm(
      '将移除本机保存的 Token，已有解析统计会保留',
      {title:'删除「' + item.display_name + '」？', confirmText:'删除', tone:'danger', focusCancel:true, compact:true}
    )) return;
    if (list) list.setAttribute('aria-busy', 'true');
    button.setAttribute('aria-disabled', 'true');
    button.textContent = '删除中…';
    try {
      var resp = await MEFinderApi.fetch('/api/mineru-accounts', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action: 'delete_account', account_id: accountId})
      });
      var data = await resp.json();
      if (!resp.ok || data.error) throw new Error(data.error || '删除失败');
      var wasModal = mineruModalActive && parserStore.mineruSelectedAccountId === accountId;
      renderMineruAccounts(data, document.getElementById('mineru-config-status'));
      if (wasModal) {
        if (!returnFromMineruModalToChain()) closeMineruAccountDialog(true);
      }
      var addBtn = document.getElementById('mineru-add-account');
      if (addBtn) addBtn.focus({preventScroll:true});
      showToast('已删除「' + item.display_name + '」', 'success');
    } catch (e) {
      showToast('删除 MinerU 账号失败：' + e.message, 'danger');
    } finally {
      if (list) list.removeAttribute('aria-busy');
      if (document.body.contains(button)) {
        button.removeAttribute('aria-disabled');
        button.textContent = '删除账号';
      }
    }
  }

  async function testMineruConnection(accountId, button) {
    if (!accountId) return;
    var status = document.getElementById('mineru-config-status');
    var prevText = button ? button.textContent : '检测';
    if (button) { button.disabled = true; button.textContent = '检测中…'; }
    if (status) { status.className = 'settings-subhead-meta'; status.textContent = '测试连接中…'; }
    try {
      var resp = await MEFinderApi.fetch('/api/mineru-accounts/test', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({account_id: accountId})
      });
      var data = await resp.json();
      if (!resp.ok || data.error) throw new Error(data.error || '测试失败');
      if (status) { status.className = 'settings-subhead-meta is-ready'; status.textContent = '连接正常 · ' + data.latency_ms + ' ms'; }
      parserStore.mineruProbeResults[accountId] = 'ok';
      renderMineruAccountList();
      global.MEFinder.visionProviders?.renderActiveChain?.();
      showToast('MinerU 连接正常 · ' + data.latency_ms + ' ms', 'success');
    } catch (e) {
      if (status) { status.className = 'settings-subhead-meta is-warning'; status.textContent = '连接失败'; }
      parserStore.mineruProbeResults[accountId] = 'failed';
      renderMineruAccountList();
      global.MEFinder.visionProviders?.renderActiveChain?.();
      showToast('MinerU 连接失败：' + e.message, 'danger');
    } finally {
      if (button && document.body.contains(button)) {
        button.disabled = false;
        button.textContent = prevText;
      }
    }
  }

  function bindMineruAccountDialogDismissal() {
    // Modal host #api-config-modal dismissal is handled centrally via 10-shell.js & 71-vision-providers.js.
  }

  // -- 通用本地模型：引用自定义 API 的视觉用途，不复制密钥 --

  var generalModelDraftRevision = 0;
  var generalModelSavedRevision = 0;

  function initGeneralModelGatewayPicker() {
    // 设置页已不再单独展示「通用本地模型」；旧配置仍由后端保留，导入页选项照常同步。
    if (!document.getElementById('general-model-settings')) return;
    document.getElementById('general-model-settings').addEventListener('input', function() {
      generalModelDraftRevision += 1;
    });
    var picker = document.getElementById('general-source-picker');
    var menu = picker.querySelector('[role=listbox]');
    picker.querySelector('button').addEventListener('click', function(e) { toggleAppSelect(e, picker.id); });
    menu.addEventListener('mousedown', function(e) {
      if (e.target.closest('[role=option]')) e.preventDefault();
    });
    menu.addEventListener('click', function(e) {
      var opt = e.target.closest('[role=option]');
      if (!opt) return;
      picker.dataset.value = opt.dataset.value;
      picker.querySelectorAll('[role=option]').forEach(function(item) {
        item.setAttribute('aria-selected', String(item === opt));
        item.classList.toggle('is-selected', item === opt);
      });
      picker.querySelector('.app-select-value').textContent = opt.textContent;
      generalModelDraftRevision += 1;
      closeAppSelects();
      picker.querySelector('button').focus();
    });
    document.getElementById('general-manage').addEventListener('click',openVisionSettings);
    document.getElementById('general-add-source').addEventListener('click', () => {
      openVisionSettings();
      startAddVisionProvider();
    });
  }
  function generalModelFieldValues() {
    return {selected_provider_id:document.getElementById('general-source-picker').dataset.value || '',
            enabled:document.getElementById('general-model-enabled').checked};
  }

  function updateGeneralModelStatus(summary) {
    var status = document.getElementById('general-model-status');
    if (!status) return;
    var enabled = !!(summary && summary.enabled);
    var configured = !!(summary && summary.configured);
    status.className = 'settings-status' + (enabled ? ' ready' : (configured ? ' warning' : ''));
    status.textContent = enabled ? '已启用' : (configured ? '已配置（未启用）' : '未配置');
  }

  function syncGeneralModelImportOption(enabled) {
    var option = document.getElementById('general-model-parse-option');
    if (!option) return;
    option.hidden = !enabled;
    var input = option.querySelector('input[name="pdf-parse-mode"]');
    if (!enabled && input && input.checked) {
      var automatic = document.querySelector('input[name="pdf-parse-mode"][value="auto"]');
      if (automatic) automatic.checked = true;
    } else if (enabled && input && settingsStore.currentPdfParseMode === 'general-local-model') {
      input.checked = true;
    }
  }

  function renderGeneralModel(summary, keepDraft) {
    if (!summary) return;
    var picker = document.getElementById('general-source-picker');
    if (picker) {
      var selected = keepDraft ? picker.dataset.value : summary.selected_provider_id;
      var providers = (parserStore.visionConfig.providers || []).filter(function(p) {
        return p.enabled && p.configured;
      });
      document.getElementById('general-source-empty').hidden = !parserStore.visionConfigLoaded || providers.length > 0;
      picker.dataset.value = selected || '';
      var match = providers.find(function(p) {
        return p.id === selected;
      });
      picker.querySelector('.app-select-value').textContent = match
        ? match.name + ' · ' + match.model
        : selected ? '原接口不可用' : '选择解析接口';
      var options = [{id: '', name: '不选择接口'}].concat(providers).map(function(p) {
        var button = document.createElement('button');
        var isSelected = p.id === picker.dataset.value;
        button.type = 'button';
        button.className = 'app-select-option';
        button.setAttribute('role', 'option');
        button.classList.toggle('is-selected', isSelected);
        button.setAttribute('aria-selected', String(isSelected));
        button.dataset.value = p.id;
        button.textContent = p.id ? p.name + ' · ' + p.model : p.name;
        return button;
      });
      picker.querySelector('[role=listbox]').replaceChildren(...options);
      if (!keepDraft) {
        document.getElementById('general-model-enabled').checked = !!summary.requested_enabled;
      }
    }
    updateGeneralModelStatus(summary);
    syncGeneralModelImportOption(!!summary.enabled);
  }

  async function loadGeneralModelConfig() {
    var savedRevision = generalModelSavedRevision;
    try {
      var response = await MEFinderApi.fetch('/api/general-model');
      var data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || '读取失败');
      if (savedRevision === generalModelSavedRevision) {
        renderGeneralModel(data, generalModelDraftRevision !== savedRevision);
      }
    } catch (error) {
      updateGeneralModelStatus(null);
    }
  }

  async function saveGeneralModel() {
    var hint = document.getElementById('general-model-hint');
    var button = document.getElementById('general-model-save');
    var revision = generalModelDraftRevision;
    if (button) button.disabled = true;
    if (hint) { hint.className = 'settings-hint'; hint.textContent = '保存中…'; }
    try {
      var response = await MEFinderApi.fetch('/api/general-model', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(generalModelFieldValues())
      });
      var data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || '保存失败');
      var keepDraft = revision !== generalModelDraftRevision;
      generalModelSavedRevision = revision;
      renderGeneralModel(data, keepDraft);
      if (hint) { hint.className = 'settings-hint success'; hint.textContent = '已保存'; }
    } catch (error) {
      if (hint) { hint.className = 'settings-hint danger'; hint.textContent = error.message; }
    } finally {
      if (button) button.disabled = false;
    }
  }

  var parserRuntimeAPI = {
    initGeneralModelGatewayPicker: initGeneralModelGatewayPicker,
    // 走命名空间而不是再加全局：70-vision.js 的全局命令面有预算上限。
    renderLastBackupExport: function(record) { global.MEFinder.parserStats.renderLastBackupExport(record); },
    startEditMineruService: startEditMineruService,
    cancelEditMineruService: cancelEditMineruService,
    loadGeneralModelConfig: loadGeneralModelConfig,
    enableLocalOcrEngines: enableLocalOcrEngines,
    loadMineruConfig: loadMineruConfig,
    openMineruAccountModal: openMineruAccountModal,
    bindMineruAccountDialogDismissal: bindMineruAccountDialogDismissal
  };
  global.MEFinder = global.MEFinder || {};
  global.MEFinder.parserRuntime = parserRuntimeAPI;
  global.MEFinder.syncLocalEnginesNav = syncLocalEnginesNav;

  MEFinderActions.register('toggleLocalOCREngine', function(event, target) {
    saveLocalOCREngine(target.dataset.providerId, {enabled: target.checked}, target);
  });
  MEFinderActions.register('saveLocalOCRPaths', function(event, target) {
    var providerId = target.dataset.providerId;
    saveLocalOCREngine(providerId, localOCRPaths(localOCREngineFields(providerId)), target);
  });

  MEFinderActions.register('toggleMineruAccountEnabled', function(event, target) {
    toggleMineruAccountEnabled(target);
  });
  MEFinderActions.register('testMineruConnection', function(event, target) {
    testMineruConnection(target.dataset.accountId, target);
  });
  MEFinderActions.register('selectMineruAccount', function(event, target) {
    selectMineruAccount(target.dataset.accountId);
  });

  MEFinderActions.register('deleteMineruAccount', function(event, target) {
    deleteMineruAccount(target);
  });

  // 展开安装区不触发下载；检查更新转交已有的 MinerU 检查按钮。
  if (typeof document !== 'undefined' && document.addEventListener) {
    document.addEventListener('click', function(event) {
      var trigger = event.target.closest('[data-local-engine-details], [data-local-engine-check]');
      if (!trigger) return;
      var panel = document.getElementById(trigger.getAttribute('aria-controls'));
      if (!panel) return;
      var check = trigger.dataset.localEngineCheck;
      panel.hidden = !check && !panel.hidden;
      panel.parentElement.querySelector('[data-local-engine-details]').setAttribute('aria-expanded', String(!panel.hidden));
      if (check) document.getElementById(check)?.click();
      if (!panel.hidden) panel.scrollIntoView({block: 'nearest'});
    });
  }

  // 内联处理器仍需浏览器全局可见；模块间调用统一走 MEFinder.parserRuntime。
  global.saveGeneralModel = saveGeneralModel;
  global.loadLocalOCRConfig = loadLocalOCRConfig;
  global.manageLocalOCRComponent = manageLocalOCRComponent;
  global.testLocalOCREngine = testLocalOCREngine;
  global.manageMineruComponent = manageMineruComponent;
  global.checkManagedMineruUpdates = checkManagedMineruUpdates;
  global.saveMineruLocalSettings = saveMineruLocalSettings;
  global.testMineruLocalConnection = testMineruLocalConnection;
  global.openMineruTokenPage = openMineruTokenPage;
  global.startAddMineruAccount = startAddMineruAccount;
  global.closeMineruAccountDialog = closeMineruAccountDialog;
  global.toggleMineruSecret = toggleMineruSecret;
  global.saveMineruConfig = saveMineruConfig;
  global.saveMineruServiceAddress = saveMineruServiceAddress;
  global.testMineruConnection = testMineruConnection;

  if (typeof module !== "undefined" && module.exports) {
    Object.assign(module.exports, {
      managedMineruSummaryLabel: managedMineruSummaryLabel,
      renderManagedMineru: renderManagedMineru
    });
  }
}(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this)));
