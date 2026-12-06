/* ═══ Load index metadata ═══ */
async function loadMeta() {
  try {
    const resp = await MEFinderApi.fetch('/api/index-meta');
    const meta = await resp.json();
    document.getElementById('index-count').textContent =
      '索引 ' + (meta.eligible_paragraph_count || 0).toLocaleString() + ' 条';
  } catch (e) {
    document.getElementById('index-count').textContent = '索引状态未知';
  }
}

/* ═══ Init ═══ */
document.addEventListener('click', function(event) {
  if (!event.target.closest('.app-select')) closeAppSelects();
});
// 书目字段任一输入即视为有未保存修改（程序化回填另行显式置脏）。
document.addEventListener('input', function(event) {
  if (event.target && event.target.closest && event.target.closest('#bibliographic-editor')) {
    MEFinder.bibliography.markDirty();
  }
});
// 需要显式保存的设置区块（MinerU / 视觉接口）：改动即提示尚未保存（C-02）。
// 保存/重载会各自把提示文案覆盖回去，自然清除。
document.addEventListener('input', function(event) {
  var t = event.target;
  if (!t || !t.closest) return;
  if (t.closest('#mineru-local-settings')) {
    var localStatus = document.getElementById('mineru-local-status');
    if (localStatus) {
      localStatus.className = 'settings-status warning';
      localStatus.textContent = '有未保存的修改';
    }
  } else if (t.closest('#mineru-api-settings')) {
    var mineruStatus = document.getElementById('mineru-config-status');
    if (mineruStatus) {
      mineruStatus.className = 'settings-status warning';
      mineruStatus.textContent = '有未保存的修改';
    }
  } else if (t.closest('#vision-editor-card')) markSettingsSectionDirty('vision-save-hint');
});
(function initVisionEditor() {
  var visionProviders = MEFinder.visionProviders;
  visionProviders.initGatewayPresets();
  MEFinder.parserRuntime.initGeneralModelGatewayPicker();
  var base = document.getElementById('vision-api-base');
  var key = document.getElementById('vision-api-key');
  var name = document.getElementById('vision-provider-name');
  var model = document.getElementById('vision-model');
  var pop = document.getElementById('vision-model-pop');
  var basePop = document.getElementById('vision-base-pop');
  if (base) {
    base.addEventListener('change', visionProviders.invalidateModels);
    base.addEventListener('input', visionProviders.handleBaseInput);
    base.addEventListener('focus', visionProviders.openBasePopup);
    base.addEventListener('keydown', visionProviders.baseKeydown);
  }
  if (basePop) basePop.addEventListener('mousedown', function(event) {
    event.preventDefault();
    var item = event.target.closest('.vision-base-item');
    if (item) visionProviders.pickBase(item.getAttribute('data-base'));
  });
  if (key) key.addEventListener('change', visionProviders.invalidateModels);
  if (name) name.addEventListener('input', visionProviders.updateEditorHead);
  if (model) {
    model.addEventListener('focus', visionProviders.openModelPopup);
    model.addEventListener('input', visionProviders.handleModelInput);
    model.addEventListener('keydown', visionProviders.modelKeydown);
  }
  if (pop) pop.addEventListener('mousedown', function(event) {
    event.preventDefault();
    var item = event.target.closest('.vision-model-item');
    if (item) visionProviders.pickModel(item.getAttribute('data-model'));
  });
  document.addEventListener('click', function(event) {
    var combo = event.target.closest('.vision-model-combo');
    if (!combo || !combo.querySelector('#vision-model')) visionProviders.closeModelPopup();
    if (!combo || !combo.querySelector('#vision-api-base')) visionProviders.closeBasePopup();
  });
})();
(function initImportVisionMenuPositioning() {
  var scroller = document.querySelector('#page-import .import-content');
  if (scroller) scroller.addEventListener('scroll', MEFinder.visionProviders.positionImportMenu, {passive: true});
  window.addEventListener('resize', MEFinder.visionProviders.positionImportMenu);
})();
configureDesktopPlatformOptions();
MEFinder.parserRuntime.bindMineruAccountDialogDismissal();
setupScanDirectoryControls();
MEFinder.imports.setupLibraryDragSelection();
MEFinder.library.setupKeyboardNav();
MEFinder.imports.setupScanResultDragSelection();
renderScanDirectories();
loadMeta();
loadPreferences();
MEFinder.imports.loadResumableImports();
MEFinder.imports.loadActiveImports();
MEFinder.library.syncViewButtons();
// 搜索、文献库与作品页共用摘要请求；这里仅初始化搜索下拉。
renderSearchDocumentOptions();
updateSearchDocumentLabel();
MEFinder.imports.initDropZone();
const requestedInitialPage = new URLSearchParams(window.location.search).get('page');
const initialPage = requestedInitialPage === 'calibration' ? 'library' : requestedInitialPage;
if (['search','library','import','settings'].indexOf(initialPage) >= 0) navigateTo(initialPage);
if (currentPage === 'search') document.getElementById('query').focus();
// 先读取 Zotero 同步基线，避免刚读完摘要就因历史同步状态再读一遍。
// 轻量总览仍等摘要返回，避免正文范围冷读抢占索引锁。
MEFinder.zotero.start({beforeInitialCatalog: true}).then(function () {
  return searchStore.libraryCatalogPromise || fetchLibraryCatalog();
}).catch(function () {}).then(function () {
  (window.requestIdleCallback || function (run) { return setTimeout(run, 0); })(function () {
    MEFinder.works.load().catch(function () {});
  }, {timeout: 2000});
});
