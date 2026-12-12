/* IIFE 包裹：私有化实现，仅下方公共面挂到全局（#7 前端全局作用域收敛）。
   模式同 reader.js；IIFE 实参在 node 下退回 globalThis。 */
(function (global) {  // module: 10-shell.js
  /* ═══ Windows frameless titlebar ═══ */
  function callWindowsWindow(method) {
    if (!window.pywebview || !window.pywebview.api || typeof window.pywebview.api[method] !== 'function') {
      return Promise.resolve(false);
    }
    return window.pywebview.api[method]();
  }

  function setWindowsMaximized(maximized) {
    document.documentElement.classList.toggle('windows-maximized', !!maximized);
    var button = document.querySelector('.windows-maximize-button');
    if (!button) return;
    button.setAttribute('aria-label', maximized ? '还原窗口' : '最大化窗口');
    button.title = maximized ? '还原' : '最大化';
  }

  function minimizeWindowsWindow() {
    callWindowsWindow('minimize');
  }

  function toggleWindowsMaximize() {
    callWindowsWindow('toggle_maximize').then(setWindowsMaximized);
  }

  function closeWindowsWindow() {
    callWindowsWindow('close');
  }

  async function chooseDesktopExportDirectory() {
    if (desktopShell !== 'macos' && desktopShell !== 'win32') return undefined;
    var response = await MEFinderApi.fetch('/api/export-directory/choose', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: '{}'
    });
    var data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || '选择导出文件夹失败');
    if (data.cancelled) return null;
    if (!data.path) throw new Error('没有收到所选导出文件夹');
    return data.path;
  }

  /* WebView2 盖满无边框窗口，原生边缘命中测试到不了窗体；
     用透明热区接住按下，再交给原生系统缩放（最大化时 CSS 隐藏）。 */
  function installWindowsResizeEdges() {
    if (document.querySelector('.windows-resize-edge')) return;
    ['left', 'right', 'top', 'bottom', 'top-left', 'top-right', 'bottom-left', 'bottom-right'].forEach(function(edge) {
      var handle = document.createElement('div');
      handle.className = 'windows-resize-edge';
      handle.dataset.edge = edge;
      handle.setAttribute('aria-hidden', 'true');
      handle.addEventListener('mousedown', function(event) {
        if (event.button !== 0) return;
        event.preventDefault();
        var api = window.pywebview && window.pywebview.api;
        if (api && typeof api.start_resize === 'function') api.start_resize(edge);
      });
      document.body.appendChild(handle);
    });
  }

  /* 窗口等页面就绪后才 show()，WinForms 激活时 WebView2 按 Tab 方式把焦点送进页面，
     落到第一个可聚焦元素（最小化按钮）并画出键盘焦点框。标题栏按钮只在
     键盘导航时保留焦点，其余来源的焦点直接移走。 */
  var windowsFocusByKeyboard = false;
  if (desktopShell === 'win32') {
    document.addEventListener('keydown', function() { windowsFocusByKeyboard = true; }, true);
    document.addEventListener('pointerdown', function() { windowsFocusByKeyboard = false; }, true);
    document.addEventListener('focusin', function(event) {
      var target = event.target;
      if (windowsFocusByKeyboard || !target || typeof target.closest !== 'function') return;
      if (target.closest('.windows-titlebar-controls')) target.blur();
    });
  }

  window.addEventListener('pywebviewready', function() {
    if (desktopShell === 'win32') {
      installWindowsResizeEdges();
      callWindowsWindow('is_maximized').then(setWindowsMaximized);
    }
  });

  /* ═══ Theme-aware confirmation / information dialog ═══ */
  function openAppDialog(message, options) {
    options = options || {};
    var backdrop = document.getElementById('app-dialog-backdrop');
    var dialog = document.getElementById('app-dialog');
    var title = document.getElementById('app-dialog-title');
    var messageElement = document.getElementById('app-dialog-message');
    var cancelButton = document.getElementById('app-dialog-cancel');
    var confirmButton = document.getElementById('app-dialog-confirm');
    if (!backdrop || !dialog || !title || !messageElement || !cancelButton || !confirmButton) {
      return Promise.resolve(false);
    }
    if (appDialogResolve) {
      var previousResolve = appDialogResolve;
      appDialogResolve = null;
      previousResolve(false);
    }
    var showCancel = options.showCancel !== false;
    var tone = ['info', 'warning', 'danger'].indexOf(options.tone) >= 0 ? options.tone : 'info';
    dialog.dataset.tone = tone;
    dialog.classList.toggle('app-dialog-compact', !!options.compact);
    title.textContent = options.title || (showCancel ? '请确认' : '提示');
    messageElement.textContent = String(message || '');
    cancelButton.hidden = !showCancel;
    cancelButton.textContent = options.cancelText || '取消';
    confirmButton.textContent = options.confirmText || (showCancel ? '确定' : '知道了');
    confirmButton.className = 'action-btn ' + (tone === 'danger' ? '' : 'primary');
    appDialogPreviousFocus = document.activeElement;
    backdrop.classList.add('open');
    backdrop.setAttribute('aria-hidden', 'false');
    return new Promise(function(resolve) {
      appDialogResolve = resolve;
      var focusTarget = showCancel && options.focusCancel ? cancelButton : confirmButton;
      setTimeout(function() { focusTarget.focus(); }, 0);
    });
  }

  function showAppConfirm(message, options) {
    return openAppDialog(message, Object.assign({showCancel: true}, options || {}));
  }

  function showAppAlert(message, options) {
    return openAppDialog(message, Object.assign({showCancel: false}, options || {}));
  }

  function settleAppDialog(accepted) {
    var backdrop = document.getElementById('app-dialog-backdrop');
    if (!backdrop || !backdrop.classList.contains('open')) return;
    backdrop.classList.remove('open');
    backdrop.setAttribute('aria-hidden', 'true');
    var resolve = appDialogResolve;
    appDialogResolve = null;
    var previousFocus = appDialogPreviousFocus;
    appDialogPreviousFocus = null;
    if (previousFocus && typeof previousFocus.focus === 'function') previousFocus.focus({preventScroll:true});
    if (resolve) resolve(!!accepted);
  }

  function appDialogBackdropClick(event) {
    if (event.target && event.target.id === 'app-dialog-backdrop') settleAppDialog(false);
  }

  // Adapted from Magpie's confirmAction (MIT): keep keyboard focus inside compact confirmations.
  document.addEventListener('keydown', function(event) {
    if (event.key !== 'Tab' && event.key !== 'Escape') return;
    var compact = document.querySelector('#app-dialog-backdrop.open .app-dialog-compact');
    if (compact && event.key === 'Tab') {
      var cancel = document.getElementById('app-dialog-cancel');
      var accept = document.getElementById('app-dialog-confirm');
      var boundary = event.shiftKey ? cancel : accept;
      if (document.activeElement !== boundary && compact.contains(document.activeElement)) return;
      event.preventDefault();
      (event.shiftKey ? accept : cancel).focus({preventScroll:true});
      return;
    }
    if (event.key !== 'Escape') return;
    if (compact) {
      event.preventDefault();
      settleAppDialog(false);
      return;
    }
    // 统一 Esc 栈（G-02）：按从最内层到最外层的顺序，一次 Esc 关一层。
    // 1. 开着的下拉 / 菜单先关。
    if (document.querySelector('.app-select.is-open, .bib-menu.open')) {
      event.preventDefault();
      if (typeof closeAppSelects === 'function') closeAppSelects();
      if (typeof bibCloseMenus === 'function') bibCloseMenus();
      return;
    }
    // 2. 知网批量选择弹窗。
    var cnkiBatch = document.getElementById('cnki-batch-modal');
    if (cnkiBatch && cnkiBatch.classList.contains('open')) {
      event.preventDefault();
      resolveCnkiBatchChoice({action:'skip'});
      return;
    }
    // 3. 通用确认 / 提示对话框。
    var backdrop = document.getElementById('app-dialog-backdrop');
    if (backdrop && backdrop.classList.contains('open')) {
      event.preventDefault();
      settleAppDialog(false);
      return;
    }
    // 3.5 解析接口 / MinerU 统一模态框。
    var apiModal = document.getElementById('api-config-modal');
    if (apiModal && !apiModal.hidden) {
      event.preventDefault();
      if (global.MEFinder && global.MEFinder.visionProviders && typeof global.MEFinder.visionProviders.handleModalEscape === 'function') {
        global.MEFinder.visionProviders.handleModalEscape();
      } else {
        apiModal.hidden = true;
      }
      return;
    }
    // 4. 移除确认弹窗（移除进行中不响应 Esc，避免中止事务）。
    var removeModal = document.getElementById('remove-document-modal');
    if (removeModal && removeModal.classList.contains('open')) {
      if (typeof removeRequestController !== 'undefined' && removeRequestController) return;
      event.preventDefault();
      closeRemoveDocumentModal();
      return;
    }
    // 5. 文献库批量选择态：先退选择。
    if (typeof libraryStore.deleteSelection !== 'undefined' && libraryStore.deleteSelection && libraryStore.deleteSelection.size > 0) {
      event.preventDefault();
      clearLibrarySelection();
      return;
    }
    // 6. 文献详情抽屉：带脏检查关闭。
    var drawer = document.getElementById('library-drawer');
    if (drawer && drawer.classList.contains('open')) {
      event.preventDefault();
      requestCloseLibDrawer();
    }
  });

  /* ═══ Navigation ═══ */
  function navigateTo(page) {
    // 「返回搜索」横幅只在从检索结果跳来补书目时点亮；任何导航都先清掉（S-03）。
    var returnBanner = document.getElementById('library-return-banner');
    if (returnBanner) returnBanner.hidden = true;
    // 主窗口里的阅读器占着内容区：切换页面即结束阅读（侧栏状态由阅读器宿主恢复）。
    if (global.MEFinderReader && global.MEFinderReader.isOpen() && document.documentElement.dataset.readerWindow !== 'true') {
      global.MEFinderReader.close({silentReturn: true});
    }
    if (global.MEFinder.works) global.MEFinder.works.closeOverlays();
    currentPage = page;
    document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
    document.querySelectorAll('.sidebar-item').forEach(item => {
      const active = item.dataset.page === page;
      item.classList.toggle('active', active);
      if (active) item.setAttribute('aria-current', 'page');
      else item.removeAttribute('aria-current');
    });
    const target = document.getElementById('page-' + page);
    if (target) target.classList.add('active');
    const link = document.querySelector('.sidebar-item[data-page="' + page + '"]');
    if (link) document.querySelector('.app-title-page').textContent = link.title;
    if (page === 'library' && !libraryStore.loaded) global.MEFinder.library.load();
    if (page === 'works') global.MEFinder.works.load();
    if (page === 'materials') global.MEFinder.materials.refresh();
    if (page === 'import') {
      if (!parserStore.visionConfigLoaded) global.MEFinder.visionProviders.load();
      if (!parserStore.mineruConfigLoaded) global.MEFinder.parserRuntime.loadMineruConfig();
      global.MEFinder.parserRuntime.loadGeneralModelConfig();
      global.MEFinder.paddleOCR.load();
    }
    if (page === 'settings') {
      ensureVisibleSettingsCategory();
      if (!settingsStore.preferencesLoaded) loadPreferences();
      if (!parserStore.mineruConfigLoaded) global.MEFinder.parserRuntime.loadMineruConfig();
      if (!parserStore.visionConfigLoaded) global.MEFinder.visionProviders.load();
      if (!parserStore.localOCRConfig && typeof global.loadLocalOCRConfig === 'function') global.loadLocalOCRConfig();
      if (!settingsStore.dataLocationLoaded) loadDataLocation();
    }
  }

  // Adapted from Magpie v0.1.4512 layoutNav and navMorph (MIT, © 2026 yetone).
  const root = document.documentElement;
  const sidebarToggle = document.querySelector('.sidebar-collapse-btn');
  let narrowNavigation, defaultTopNavigation, navPick, navTransition;

  function layoutNavigation() {
    const top = narrowNavigation.matches || (navPick === null ? defaultTopNavigation.matches : navPick === '1');
    const nav = document.getElementById('app-nav');
    const settings = document.querySelector('.sidebar-item[data-page="settings"]');
    const focus = document.activeElement;
    root.classList.toggle('top-navigation', top);
    const navSlot = document.querySelector(top ? '.app-top-nav' : '.sidebar');
    const settingsSlot = top ? document.querySelector('.app-title-actions') : nav;
    if (nav.parentElement !== navSlot) {
      navSlot.prepend(nav);
      settingsSlot.append(settings);
      if (nav.contains(focus) || focus === settings) focus.focus({preventScroll: true});
    }
    const label = top ? '展开侧边栏' : '收起侧边栏';
    sidebarToggle.setAttribute('aria-label', label);
    sidebarToggle.setAttribute('aria-pressed', String(!top));
    sidebarToggle.title = label;
  }

  function toggleSidebar() {
    navPick = root.classList.contains('top-navigation') ? '0' : '1';
    try { localStorage.setItem('meFinderSidebarCollapsed', navPick); } catch (error) { console.warn(error); }
    if (!document.startViewTransition || window.matchMedia('(prefers-reduced-motion: reduce)').matches
        || (window.pywebview && !desktopShell)) {
      layoutNavigation();
      return;
    }
    navTransition?.skipTransition();
    root.classList.add('nav-morph');
    const transition = document.startViewTransition(layoutNavigation);
    navTransition = transition;
    const timeout = setTimeout(() => transition.skipTransition(), 1500);
    transition.finished.finally(() => {
      clearTimeout(timeout);
      if (navTransition === transition) {
        navTransition = null;
        root.classList.remove('nav-morph');
      }
    });
  }

  if (sidebarToggle) {
    try { navPick = localStorage.getItem('meFinderSidebarCollapsed'); } catch (error) {
      console.warn(error);
      navPick = null;
    }
    narrowNavigation = window.matchMedia('(width < 480px)');
    defaultTopNavigation = window.matchMedia('(max-width: 839px)');
    narrowNavigation.addEventListener('change', layoutNavigation);
    defaultTopNavigation.addEventListener('change', layoutNavigation);
    layoutNavigation();
  }

  // 浏览器公共面：仅这些符号可被其它 static/js 文件与 09-template-actions.js 的模板动作访问。
  global.minimizeWindowsWindow = minimizeWindowsWindow;
  global.toggleWindowsMaximize = toggleWindowsMaximize;
  global.closeWindowsWindow = closeWindowsWindow;
  global.chooseDesktopExportDirectory = chooseDesktopExportDirectory;
  global.showAppConfirm = showAppConfirm;
  global.showAppAlert = showAppAlert;
  global.settleAppDialog = settleAppDialog;
  global.appDialogBackdropClick = appDialogBackdropClick;
  global.navigateTo = navigateTo;
  global.toggleSidebar = toggleSidebar;
}(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this)));
