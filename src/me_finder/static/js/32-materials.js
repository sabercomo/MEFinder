(function (global) {  // module: 32-materials.js
  'use strict';

  const materials = global.MEFinderMaterials;
  const {node, button, load, post, openDialog, displayPath, tagName, parentPath, tagTree, tagsByExcerpt, normalizePath, editRequest} = materials;
  const {appendPassage} = global.MEFinder;
  const host = document.getElementById('page-materials');
  const side = document.getElementById('materials-tags');
  const list = document.getElementById('materials-excerpts');
  const detail = document.getElementById('materials-detail');
  const detailResizer = document.getElementById('materials-detail-resizer');
  const sidebar = document.getElementById('materials-sidebar');
  const tagsResizer = document.getElementById('materials-tags-resizer');
  const collapseTags = document.getElementById('materials-collapse-tags');
  const expandTags = document.getElementById('materials-expand-tags');
  const filter = document.getElementById('materials-filter');
  const typeFilter = document.getElementById('materials-type');
  const typeTrigger = typeFilter.querySelector('.app-select-trigger');
  const showPDFCrop = global.MEFinder.createMaterialPDFCrop({
    selectMaterialOption, bindMaterialSelect,
    cloneSelectIcon: () => typeTrigger.querySelector('svg').cloneNode(true),
  });
  const imageImport = document.getElementById('materials-image-import');
  const layout = document.getElementById('materials-layout');
  const addImage = document.getElementById('materials-add-image');
  let selectedImage = '';
  const exportButton = document.getElementById('materials-export');
  const expanded = new Set();
  let snapshot = null;
  let active = '';
  let selected = null;
  let visible = [];
  let location = null;
  let locating = false;
  let request = 0;
  let loadRequest = 0;
  let focusTagAfterRefresh = null;

  const notice = (message, type = 'success') => showToast(message, type);
  const report = message => notice(message, 'danger');

  function selectMaterialOption(picker, value, name) {
    picker.dataset.value = value;
    for (const option of picker.querySelectorAll('.app-select-option')) {
      const selected = option.dataset.value === value;
      option.classList.toggle('is-selected', selected);
      option.setAttribute('aria-selected', String(selected));
    }
    const trigger = picker.querySelector('.app-select-trigger');
    const title = picker.querySelector('.is-selected').textContent;
    trigger.querySelector('.app-select-value').textContent = title;
    trigger.setAttribute('aria-label', name + '：' + title);
  }

  function bindMaterialSelect(picker, onSelect) {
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
    trigger.addEventListener('keydown', event => {
      if (!trigger.disabled && !isOpen() && ['ArrowDown', 'ArrowUp'].includes(event.key)) {
        event.preventDefault();
        toggleAppSelect(event, picker.id);
      }
    });
    picker.addEventListener('keydown', event => {
      if (event.key !== 'Escape' || !isOpen()) return;
      event.preventDefault();
      event.stopPropagation();
      close();
    });
    picker.addEventListener('mousedown', event => {
      // Keep the focused option in WebKit until the click is handled.
      if (isOpen() && event.target.closest('button')) event.preventDefault();
    });
    picker.addEventListener('focusout', event => {
      if (isOpen() && !picker.contains(event.relatedTarget)) closeAppSelects();
    });
    picker.addEventListener('click', event => {
      const option = event.target.closest('.app-select-option');
      if (!option) return;
      close();
      if (option.dataset.value !== picker.dataset.value) onSelect(option.dataset.value);
    });
  }

  function pageLabel(excerpt) {
    if (!excerpt.citation_start) return '页码未核定';
    const range = excerpt.citation_end && excerpt.citation_start !== excerpt.citation_end
      ? excerpt.citation_start + '–' + excerpt.citation_end : excerpt.citation_start;
    return '第 ' + range + ' 页';
  }

  function citation(excerpt) {
    return [excerpt.author, '《' + excerpt.title + '》', pageLabel(excerpt)].filter(Boolean).join(' · ');
  }

  function reveal(path) {
    while ((path = parentPath(path))) expanded.add(path);
  }

  function createTag(parent) {
    openDialog({parent, onSaved: ({path}) => {
      choose(path);
      notice('已创建标签');
    }, onError: report});
  }

  function choose(path) {
    active = path;
    selectedImage = '';
    selected = null;
    location = null;
    locating = false;
    request++;
    filter.value = '';
    reveal(path);
    render();
  }

  async function deleteTag(path, trigger) {
    const inBranch = value => value === path || value.startsWith(path + '/');
    const children = snapshot.material_tags.filter(row => row.path !== path && inBranch(row.path)).length;
    const texts = new Set(snapshot.material_excerpt_tags.filter(row => inBranch(row.path)).map(row => row.excerpt_id));
    const images = new Set(snapshot.material_image_tags.filter(row => inBranch(row.path)).map(row => row.digest));
    const count = texts.size + images.size;
    const message = (children ? '同时删除下方 ' + children + ' 个子标签。' : '')
      + (count ? '将从 ' + count + ' 条素材移除此处的标签。' : '此标签下没有素材。')
      + '不会删除任何素材，仍可在「全部语料」中找到。';
    const ok = await showAppConfirm(message, {
      title: '删除标签「' + displayPath(path) + '」', tone: 'danger', compact: true,
      confirmText: children ? '删除标签及子标签' : '删除标签', focusCancel: true,
    });
    if (!ok) return;
    trigger.disabled = true;
    try {
      const {deleted_tags} = await post({action: 'delete_tag', path});
      for (const tag of expanded) if (inBranch(tag)) expanded.delete(tag);
      if (inBranch(active)) {
        active = parentPath(path);
        reveal(active);
      }
      focusTagAfterRefresh = active;
      global.dispatchEvent(new Event('mefinder-materials-change'));
      notice(deleted_tags ? '已删除 ' + deleted_tags + ' 个标签' : '该标签已不存在');
    } catch (failure) {
      report(failure.message);
    } finally {
      trigger.disabled = false;
    }
  }

  function setTagsCollapsed(collapsed) {
    sidebar.hidden = tagsResizer.hidden = collapsed;
    expandTags.hidden = !collapsed;
    layout.classList.toggle('tags-collapsed', collapsed);
    collapseTags.setAttribute('aria-expanded', String(!collapsed));
    expandTags.setAttribute('aria-expanded', String(!collapsed));
    (collapsed ? expandTags : collapseTags).focus({preventScroll: true});
  }

  function tagLine(path, total, children) {
    const line = node('div', 'materials-tag-line');
    line.classList.toggle('active', active === path);
    if (children) {
      const toggle = button(expanded.has(path) ? '▾' : '▸', 'materials-tree-control');
      toggle.setAttribute('aria-expanded', String(expanded.has(path)));
      toggle.setAttribute('aria-label', (expanded.has(path) ? '收起 ' : '展开 ') + displayPath(path));
      toggle.dataset.togglePath = path;
      toggle.addEventListener('click', () => {
        if (expanded.has(path)) expanded.delete(path);
        else expanded.add(path);
        render();
        Array.from(side.querySelectorAll('[data-toggle-path]')).find(el => el.dataset.togglePath === path).focus();
      });
      line.appendChild(toggle);
    } else if (path) {
      line.appendChild(node('span', 'materials-tree-indent'));
    }
    const name = button(path ? tagName(path) : '全部语料', 'materials-tree-tag');
    name.dataset.tagPath = path;
    name.title = path ? displayPath(path) : '全部语料';
    name.setAttribute('aria-pressed', String(active === path));
    name.appendChild(node('span', 'materials-count', total));
    name.addEventListener('click', () => {
      choose(path);
      Array.from(side.querySelectorAll('[data-tag-path]')).find(el => el.dataset.tagPath === path).focus();
    });
    line.appendChild(name);
    if (path && path === active && path.split('/').length < 3) {
      const add = button('＋', 'materials-tree-control');
      add.setAttribute('aria-label', '在 ' + displayPath(path) + ' 下新建子标签');
      add.addEventListener('click', () => createTag(path));
      line.appendChild(add);
    }
    if (path) {
      const remove = button('', 'materials-tree-control materials-delete-tag');
      remove.title = '删除标签';
      remove.setAttribute('aria-label', '删除标签 ' + displayPath(path));
      const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      icon.setAttribute('viewBox', '0 0 20 20');
      icon.setAttribute('aria-hidden', 'true');
      const outline = document.createElementNS(icon.namespaceURI, 'path');
      outline.setAttribute('d', 'M4 6h12M8 6V4h4v2m-7 0 1 10h8l1-10M8 9v4m4-4v4');
      outline.setAttribute('fill', 'none');
      outline.setAttribute('stroke', 'currentColor');
      outline.setAttribute('stroke-linecap', 'round');
      outline.setAttribute('stroke-linejoin', 'round');
      icon.append(outline);
      remove.append(icon);
      remove.addEventListener('click', () => deleteTag(path, remove));
      line.appendChild(remove);
    }
    return line;
  }

  function render() {
    if (!snapshot) return;
    const scroll = side.scrollTop;
    const byExcerpt = tagsByExcerpt(snapshot);
    const counts = new Map();
    const tags = snapshot.material_tags.map(row => row.path);
    const tree = tagTree(tags);
    const items = snapshot.material_excerpts.slice().sort((a, b) => b.excerpt_id - a.excerpt_id);
    const imageTags = new Map(snapshot.material_images.map(image => [image.digest, []]));
    for (const {digest, path} of snapshot.material_image_tags) imageTags.get(digest).push(path);
    items.push(...snapshot.material_images);
    items.sort((a, b) => b.created_at.localeCompare(a.created_at));
    const itemsWithTags = items.map(excerpt => {
      const direct = excerpt.digest ? imageTags.get(excerpt.digest) : byExcerpt.get(excerpt.excerpt_id);
      const includes = new Set();
      direct.forEach(path => {
        while (path) {
          includes.add(path);
          path = parentPath(path);
        }
      });
      includes.forEach(path => counts.set(path, (counts.get(path) || 0) + 1));
      return {...excerpt, tags: direct, includes};
    });
    function branch(path) {
      const result = node('ul', 'materials-tag-branch');
      for (const child of tree.get(path) || []) {
        const item = node('li');
        item.appendChild(tagLine(child, counts.get(child) || 0, tree.has(child)));
        if (expanded.has(child)) item.appendChild(branch(child));
        result.appendChild(item);
      }
      return result;
    }
    side.replaceChildren(tagLine('', items.length, false), branch(''));
    side.scrollTop = scroll;
    if (focusTagAfterRefresh !== null) {
      const focusedPath = focusTagAfterRefresh === active ? active : '';
      focusTagAfterRefresh = null;
      Array.from(side.querySelectorAll('[data-tag-path]'))
        .find(el => el.dataset.tagPath === focusedPath)?.focus({preventScroll: true});
    }
    const query = filter.value.trim().toLowerCase();
    visible = itemsWithTags.filter(excerpt => (!active || excerpt.includes.has(active))
      && (typeFilter.dataset.value === 'all' || typeFilter.dataset.value === (excerpt.digest ? 'image' : 'text'))
      && [excerpt.title, excerpt.text, excerpt.author, excerpt.note].some(text => text?.toLowerCase().includes(query)));
    document.getElementById('materials-active-tag').textContent = active ? displayPath(active) : '全部语料';
    document.getElementById('materials-count').textContent = visible.length + ' 条' + (tree.has(active) && active ? ' · 含子标签' : '');
    exportButton.disabled = !visible.some(excerpt => !excerpt.digest);
    list.replaceChildren();
    for (const excerpt of visible) {
      const row = node('article', 'materials-excerpt-row');
      if (excerpt.digest) {
        row.classList.toggle('selected', excerpt.digest === selectedImage);
        const open = button(excerpt.title, 'materials-excerpt-title');
        open.prepend(makeImage(excerpt, 'materials-thumbnail'));
        open.addEventListener('click', () => {
          selectedImage = excerpt.digest;
          selected = null;
          request++;
          render();
          detail.scrollIntoView({block: 'nearest'});
        });
        row.append(open, node('p', 'materials-note-preview', excerpt.note), chips(excerpt.tags));
        list.appendChild(row);
        continue;
      }
      row.classList.toggle('selected', excerpt.excerpt_id === selected);
      const rowTitle = button(excerpt.title, 'materials-excerpt-title');
      rowTitle.addEventListener('click', () => selectExcerpt(excerpt.excerpt_id));
      const heading = node('div', 'materials-excerpt-heading');
      heading.append(rowTitle, node('span', 'materials-page-label', pageLabel(excerpt)));
      const text = node('p', 'materials-text-preview');
      appendPassage(text, excerpt.text);
      let pressAt;
      text.addEventListener('mousedown', ({clientX, clientY}) => { pressAt = [clientX, clientY]; });
      text.addEventListener('click', ({clientX, clientY}) => {
        const selection = global.getSelection();
        const dragged = pressAt && (pressAt[0] !== clientX || pressAt[1] !== clientY);
        if (dragged && !selection.isCollapsed && selection.containsNode(text, true)) return;
        selectExcerpt(excerpt.excerpt_id);
      });
      const meta = node('div', 'materials-excerpt-meta');
      if (excerpt.author) meta.appendChild(node('span', '', excerpt.author));
      if (excerpt.note) meta.appendChild(node('span', 'materials-note-preview', excerpt.note));
      meta.appendChild(chips(excerpt.tags));
      row.append(heading, text, meta);
      list.appendChild(row);
    }
    if (!visible.length) {
      list.appendChild(node('p', 'materials-empty', query ? '没有符合筛选条件的语料'
        : active ? '此标签下暂无语料' : '在检索结果或阅读器中划选原文，再点「加标签」'));
    }
    const image = visible.find(excerpt => excerpt.digest && excerpt.digest === selectedImage);
    if (image) renderImageDetail(image);
    else renderDetail(visible.find(excerpt => excerpt.excerpt_id === selected));
  }

  function chips(paths) {
    const group = node('div', 'materials-chips');
    paths.forEach(path => {
      const chip = button(displayPath(path), 'materials-chip');
      chip.title = displayPath(path);
      chip.addEventListener('click', () => openTag(path));
      group.appendChild(chip);
    });
    return group;
  }

  function detailSection(label, action, body) {
    const section = node('section', 'materials-detail-section');
    const header = node('div', 'materials-detail-section-head');
    header.append(node('h4', '', label), action);
    section.append(header, body);
    return section;
  }

  function renderDetail(excerpt) {
    const excerptId = excerpt ? String(excerpt.excerpt_id) : '';
    const scrollTop = detail.dataset.excerptId === excerptId
      ? detail.querySelector('.materials-detail-scroll')?.scrollTop || 0 : 0;
    detail.dataset.excerptId = excerptId;
    detail.replaceChildren();
    detail.hidden = detailResizer.hidden = !excerpt;
    detail.classList.toggle('materials-text-detail', !!excerpt);
    if (!excerpt) return;
    const content = node('div', 'materials-detail-scroll');
    content.append(node('h3', '', excerpt.title), node('p', 'materials-secondary', citation(excerpt)));
    if (locating) content.appendChild(node('p', 'materials-secondary', '正在核对出处…'));
    const warning = location?.status === 'source_deleted' ? '原书已删除'
      : location?.status === 'text_changed' ? '原文已变，无法确认当前位置'
        : location?.error;
    if (warning) content.appendChild(node('p', 'materials-error', warning + ' · 保留收集时的出处'));
    const quote = node('blockquote', 'materials-quote');
    appendPassage(quote, excerpt.text);
    content.append(quote);
    const actions = node('div', 'materials-form-actions materials-detail-actions');
    global.MEFinder.textTranslation?.attach('materials', excerpt.excerpt_id, excerpt.text, content, actions);
    const copy = button('复制出处');
    copy.addEventListener('click', () => navigator.clipboard.writeText(citation(excerpt))
      .then(() => notice('已复制出处'), failure => report(failure.message)));
    const edit = button('编辑标签', 'materials-detail-edit');
    edit.addEventListener('click', () => openDialog({excerpt, onSaved: () => notice('已保存标签'), onError: report}));
    const note = button('编辑备注', 'materials-detail-edit');
    note.addEventListener('click', () => editNote(excerpt));
    const open = button('打开原文', 'action-btn primary');
    open.disabled = locating || !location?.reader;
    open.addEventListener('click', async () => {
      try {
        const resolved = await post({action: 'locate', excerpt_id: excerpt.excerpt_id});
        if (selected !== excerpt.excerpt_id) return;
        location = resolved;
        Object.assign(snapshot.material_excerpts.find(row => row.excerpt_id === selected), resolved.excerpt);
        render();
        if (resolved.reader) await global.MEFinderReader.open({...resolved.reader, returnLabel: '素材库'});
      } catch (failure) { report(failure.message); }
    });
    content.append(detailSection('标签', edit, excerpt.tags.length ? chips(excerpt.tags)
      : node('p', 'materials-secondary', '无标签')),
    detailSection('备注', note, node('p', 'materials-note', excerpt.note || '暂无备注')));
    actions.append(copy, open);
    detail.append(content, actions);
    content.scrollTop = scrollTop;
  }

  function editNote(excerpt) {
    const dialog = node('dialog', 'materials-dialog');
    dialog.setAttribute('aria-labelledby', 'material-note-title');
    const form = node('form', 'materials-form');
    const field = excerpt.digest ? '说明' : '备注';
    const title = node('h2', '', '编辑' + field);
    title.id = 'material-note-title';
    const label = node('label', '', field);
    const input = node('textarea', 'materials-input');
    input.id = 'material-note';
    input.rows = 4;
    input.maxLength = excerpt.digest ? 200 : 10000;
    input.value = excerpt.note;
    label.htmlFor = input.id;
    const actions = node('div', 'materials-form-actions');
    const cancel = button('取消');
    const save = button('保存' + field, 'action-btn primary');
    save.type = 'submit';
    const error = node('p', 'materials-error');
    error.hidden = true;
    error.setAttribute('role', 'status');
    actions.append(cancel, save);
    form.append(title, label, input, error, actions);
    dialog.appendChild(form);
    document.body.appendChild(dialog);
    cancel.addEventListener('click', () => dialog.close());
    dialog.addEventListener('close', () => dialog.remove(), {once: true});
    dialog.addEventListener('cancel', event => { if (save.disabled) event.preventDefault(); });
    form.addEventListener('submit', async event => {
      event.preventDefault();
      save.disabled = cancel.disabled = true;
      try {
        await post({...editRequest(excerpt), note: input.value});
        dialog.close();
        global.dispatchEvent(new Event('mefinder-materials-change'));
        notice(field + '已保存');
      } catch (failure) {
        error.hidden = false;
        error.textContent = failure.message;
        input.focus();
      } finally {
        save.disabled = cancel.disabled = false;
      }
    });
    dialog.showModal();
    input.focus();
  }

  async function selectExcerpt(id) {
    const sequence = ++request;
    selectedImage = '';
    selected = id;
    location = null;
    locating = true;
    render();
    try {
      const result = await post({action: 'locate', excerpt_id: id});
      if (sequence !== request) return;
      location = result;
      Object.assign(snapshot.material_excerpts.find(row => row.excerpt_id === id), result.excerpt);
    } catch (failure) {
      if (sequence !== request) return;
      location = {error: failure.message};
    } finally {
      if (sequence === request) {
        locating = false;
        render();
        if (matchMedia('(max-width: 959px)').matches) {
          detail.scrollIntoView({block: 'nearest'});
        }
      }
    }
  }

  async function refresh() {
    const sequence = ++loadRequest;
    const status = document.getElementById('materials-status');
    status.hidden = false;
    status.textContent = '正在读取素材库…';
    try {
      const found = await load();
      if (sequence !== loadRequest) return;
      snapshot = found;
      if (active && !found.material_tags.some(row => row.path === active)) active = '';
      status.hidden = true;
      render();
    } catch (failure) {
      if (sequence !== loadRequest) return;
      status.textContent = failure.message;
    }
  }

  function makeImage(image, className) {
    const element = node('img', className);
    element.alt = image.title;
    element.loading = 'lazy';
    element.src = '/api/materials?image=' + encodeURIComponent(image.digest);
    return element;
  }

  // Adapted from Magpie picture(src) (MIT, © 2026 yetone).
  function imageDetailPreview(image) {
    const viewport = node('div', 'materials-image-viewport');
    const toggle = button('', 'materials-image-toggle');
    toggle.disabled = true;
    toggle.setAttribute('aria-expanded', 'false');
    toggle.setAttribute('aria-label', '按原尺寸查看图片');
    const picture = makeImage(image, 'materials-image-detail');
    const showFailure = () => {
      const status = node('p', 'materials-secondary', '图片加载失败');
      status.setAttribute('role', 'status');
      viewport.replaceChildren(status);
    };
    picture.addEventListener('load', () => { toggle.disabled = false; });
    picture.addEventListener('error', showFailure, {once: true});
    toggle.addEventListener('click', () => {
      const expanded = viewport.classList.toggle('is-expanded');
      toggle.setAttribute('aria-expanded', String(expanded));
      toggle.setAttribute('aria-label', expanded ? '缩回图片预览' : '按原尺寸查看图片');
      if (!expanded) viewport.scrollTo(0, 0);
    });
    toggle.append(picture);
    viewport.append(toggle);
    return viewport;
  }

  function renderImageDetail(image) {
    detail.hidden = detailResizer.hidden = false;
    detail.classList.remove('materials-text-detail');
    const origin = JSON.parse(image.origin);
    detail.replaceChildren(node('h3', '', image.title), imageDetailPreview(image));
    if (origin.source_id) {
      const open = button('打开原文');
      open.addEventListener('click', () => openSource(origin.source_id, origin.page));
      detail.append(node('p', 'materials-secondary', origin.citation_page
        ? '第 ' + origin.citation_page + ' 页' : 'PDF 第 ' + origin.page + ' 页 · 未校准'), open);
      const source = node('details');
      source.append(node('summary', '', '出处详情'),
        node('p', 'materials-secondary', 'PDF 第 ' + origin.page + ' 页'));
      detail.append(source);
    }
    detail.append(node('h4', '', '说明'), node('p', 'materials-note', image.note || '暂无说明'),
      node('h4', '', '标签'), chips(image.tags));
    const actions = node('div', 'materials-form-actions');
    const note = button('编辑说明');
    note.addEventListener('click', () => editNote(image));
    const tag = button('编辑标签');
    tag.addEventListener('click', () => openDialog({excerpt: image, onSaved: () => notice('已保存标签'), onError: report}));
    actions.append(note, tag);
    detail.append(actions);
  }

  function showImageImport(files) {
    layout.hidden = addImage.hidden = true;
    imageImport.hidden = false;
    const title = document.getElementById('materials-page-title');
    title.textContent = '添加图片';
    host.classList.add('image-workbench-open');

    const form = node('form', 'image-workbench');
    const header = node('header', 'image-workbench-header');
    const heading = node('h2', '', '添加图片');
    heading.tabIndex = -1;
    const back = button('取消');
    header.append(heading, back);

    function icon(pathData) {
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 24 24');
      svg.setAttribute('aria-hidden', 'true');
      const path = document.createElementNS(svg.namespaceURI, 'path');
      path.setAttribute('d', pathData);
      svg.append(path);
      return svg;
    }

    const tabs = node('div', 'image-workbench-tabs');
    tabs.setAttribute('role', 'tablist');
    tabs.setAttribute('aria-label', '导入方式');
    const localTab = button('本地图片', 'image-workbench-tab');
    localTab.prepend(icon('M4 4h16a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1ZM3 17l5-5 4 4 3-3 6 6M16 9h.01'));
    const pdfTab = button('从 PDF 截取', 'image-workbench-tab');
    const documentIcon = 'M6 3h8l4 4v14H6zM14 3v5h4m-9 4h6m-6 4h6';
    pdfTab.prepend(icon(documentIcon));
    const modes = {local: localTab, pdf: pdfTab};
    for (const [key, tab] of Object.entries(modes)) {
      tab.id = 'image-workbench-tab-' + key;
      tab.setAttribute('role', 'tab');
      tab.setAttribute('aria-controls', 'image-workbench-source');
      tab.addEventListener('click', () => setMode(key));
      tab.addEventListener('keydown', event => {
        if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
        event.preventDefault();
        setMode(event.key === 'Home' ? 'local' : event.key === 'End' ? 'pdf' : key === 'local' ? 'pdf' : 'local');
        modes[mode].focus();
      });
    }
    tabs.append(localTab, pdfTab);

    const source = node('section', 'image-workbench-source');
    source.id = 'image-workbench-source';
    source.setAttribute('role', 'tabpanel');
    const stage = node('div', 'image-workbench-stage');
    const input = node('input');
    input.type = 'file';
    input.accept = 'image/png,image/jpeg';
    input.hidden = true;
    const empty = node('div', 'image-workbench-empty');
    const glyph = node('div', 'image-workbench-glyph');
    const filename = node('p', 'image-workbench-filename');
    const prompt = node('p', 'image-workbench-prompt');
    const formats = node('p', 'materials-secondary');
    const choose = button('选择图片');
    empty.append(glyph, prompt, formats, choose);
    const preview = node('img', 'image-workbench-image');
    preview.alt = '待保存的图片';
    preview.hidden = true;
    const selectionActions = node('div', 'image-workbench-image-actions');
    const recrop = button('裁剪');
    const replace = button('更换');
    const remove = button('移除');
    selectionActions.append(filename, recrop, replace, remove);
    stage.append(empty, preview, input);
    source.append(stage, selectionActions);

    const inspector = node('section', 'image-workbench-inspector');
    inspector.setAttribute('aria-label', '图片属性');
    const note = node('textarea', 'materials-input');
    note.rows = 4;
    note.maxLength = 200;
    note.placeholder = '描述图片内容，便于后续检索';
    const noteLabel = node('label');
    noteLabel.append(node('span', 'image-workbench-field-title', '图片说明'),
      node('span', 'image-workbench-optional', '（可选）'), note);

    const tagGroup = node('fieldset', 'image-workbench-tag-group');
    tagGroup.append(node('legend', 'image-workbench-field-title', '标签'));
    const tagSearch = node('input', 'materials-input');
    tagSearch.type = 'search';
    tagSearch.placeholder = '搜索或新建标签';
    tagSearch.setAttribute('aria-label', '搜索或新建标签');
    const tagOptions = node('div', 'image-workbench-tags');
    tagGroup.append(tagSearch, tagOptions);

    inspector.append(noteLabel, tagGroup);

    const footer = node('footer', 'image-workbench-footer');
    const status = node('p', 'image-workbench-status materials-secondary');
    status.setAttribute('role', 'status');
    const shortcut = node('p', 'image-workbench-shortcut materials-secondary', '支持粘贴图片');
    shortcut.append(node('kbd', '', /Mac/.test(navigator.platform) ? '⌘ V' : 'Ctrl V'));
    const footerInfo = node('div', 'image-workbench-footer-info');
    footerInfo.append(shortcut, status);
    const save = node('button', 'action-btn primary image-workbench-save', '保存到素材库');
    save.type = 'submit';
    footer.append(footerInfo, save);
    const body = node('div', 'image-workbench-body');
    body.append(source, inspector);
    form.append(header, tabs, body, footer);
    imageImport.replaceChildren(form);

    const pictures = {local: null, pdf: null};
    const known = new Set(['未整理', ...(snapshot?.material_tags || []).map(row => row.path)]);
    const selectedTags = new Set(active && active !== '未整理' ? [active] : []);
    let mode = 'local';
    let revision = 0;
    let reading = false;
    let saving = false;
    let statusText = '';
    let error = false;
    let tagLoadMessage = snapshot ? '' : '正在读取标签…';

    function setStatus(text = '', isError = false) {
      statusText = text;
      error = isError;
      renderStatus();
    }

    function renderStatus() {
      body.setAttribute('aria-busy', String(saving));
      status.textContent = statusText || (reading && mode === 'local' ? '正在读取图片…'
        : pictures[mode] ? '' : '选择图片后即可保存');
      status.classList.toggle('materials-error', error);
      save.disabled = saving || !pictures[mode] || (reading && mode === 'local');
      save.textContent = saving ? '正在保存…' : '保存到素材库';
    }

    function renderSource() {
      const picture = pictures[mode];
      const isPDF = mode === 'pdf';
      source.setAttribute('aria-labelledby', modes[mode].id);
      for (const [key, tab] of Object.entries(modes)) {
        tab.setAttribute('aria-selected', String(mode === key));
        tab.tabIndex = mode === key ? 0 : -1;
      }
      stage.dataset.mode = mode;
      stage.classList.toggle('has-image', Boolean(picture));
      empty.hidden = Boolean(picture);
      preview.hidden = selectionActions.hidden = !picture;
      recrop.hidden = !isPDF;
      if (picture) {
        preview.src = picture.url;
        filename.textContent = picture.name;
        filename.title = picture.name;
      } else {
        preview.removeAttribute('src');
        prompt.textContent = isPDF ? '从库内 PDF 选择页面' : '拖放图片到此处';
        formats.textContent = isPDF ? '可截取整页，也可框选局部' : 'PNG、JPG、JPEG · 最大 25 MB';
        choose.textContent = isPDF ? '选择 PDF' : '选择图片';
        glyph.replaceChildren(icon(isPDF ? documentIcon : 'M12 16V4m-5 5 5-5 5 5M4 16v4h16v-4'));
      }
      renderStatus();
    }

    function setMode(next) {
      mode = next;
      statusText = '';
      error = false;
      renderSource();
    }

    function renderTagOptions(focusPath = '') {
      const scrollTop = tagOptions.scrollTop;
      tagOptions.replaceChildren();
      const value = tagSearch.value.trim();
      const query = value.toLocaleLowerCase();
      const paths = [...new Set([...known, ...selectedTags])].filter(path => path !== '未整理'
        && (selectedTags.has(path) || path.toLocaleLowerCase().includes(query)
          || displayPath(path).toLocaleLowerCase().includes(query)))
        .sort((a, b) => a.localeCompare(b, 'zh-CN'));
      let focusedOption;
      for (const path of paths) {
        const checked = selectedTags.has(path);
        const option = button(displayPath(path), 'image-workbench-tag');
        option.setAttribute('aria-pressed', String(checked));
        if (checked) option.prepend(icon('m5 12 4 4 10-10'));
        option.addEventListener('click', () => {
          if (checked) selectedTags.delete(path);
          else selectedTags.add(path);
          renderTagOptions(path);
        });
        if (path === focusPath) focusedOption = option;
        tagOptions.append(option);
      }
      if (value) {
        try {
          const path = normalizePath(value, '');
          if (!known.has(path)) {
            const create = button('新建「' + displayPath(path) + '」', 'image-workbench-tag image-workbench-create-tag');
            create.addEventListener('click', () => {
              known.add(path);
              selectedTags.add(path);
              tagSearch.value = '';
              renderTagOptions();
              tagSearch.focus();
            });
            tagOptions.append(create);
          }
        } catch (failure) {
          tagOptions.append(node('p', 'materials-error', failure.message));
        }
      }
      const emptyMessage = value ? '没有匹配的标签' : tagLoadMessage;
      if (!tagOptions.childElementCount && emptyMessage) {
        tagOptions.append(node('p', 'materials-secondary', emptyMessage));
      }
      tagOptions.scrollTop = scrollTop;
      if (focusPath) (focusedOption || tagSearch).focus({preventScroll: true});
    }

    tagSearch.addEventListener('input', () => renderTagOptions());
    tagGroup.addEventListener('keydown', event => {
      if (event.isComposing) return;
      if (event.key === 'Escape' && tagSearch.value) {
        event.preventDefault();
        tagSearch.value = '';
        renderTagOptions();
        tagSearch.focus();
      } else if (event.target === tagSearch && event.key === 'Enter') {
        event.preventDefault();
        if (tagSearch.value.trim()) tagOptions.querySelector('button:not([aria-pressed="true"])')?.click();
      } else if (['ArrowDown', 'ArrowUp'].includes(event.key)) {
        const items = [tagSearch, ...tagOptions.querySelectorAll('button')];
        const index = items.indexOf(document.activeElement);
        const adjacent = index + (event.key === 'ArrowDown' ? 1 : -1);
        if (index >= 0 && items[adjacent]) {
          event.preventDefault();
          items[adjacent].focus();
        }
      }
    });

    function updatePicture(key, picture) {
      if (pictures[key]?.file) URL.revokeObjectURL(pictures[key].url);
      pictures[key] = picture;
      if (mode === key) renderSource();
    }

    async function acceptFiles(incoming) {
      const file = incoming[0];
      if (!file || saving) return;
      const count = incoming.length;
      const attempt = ++revision;
      reading = false;
      setMode('local');
      if (!['image/png', 'image/jpeg'].includes(file.type)) {
        setStatus('请选择 PNG 或 JPEG 图片', true);
        return;
      }
      if (file.size > 25 * 1024 * 1024) {
        setStatus('单张图片不能超过 25 MB', true);
        return;
      }
      const url = URL.createObjectURL(file);
      const candidate = new Image();
      candidate.src = url;
      reading = true;
      renderStatus();
      try {
        await candidate.decode();
        if (revision !== attempt) return;
        updatePicture('local', {file, name: file.name, url});
        if (mode === 'local' && count > 1) setStatus('一次保存一张，已选第一张');
      } catch {
        if (revision === attempt && mode === 'local') setStatus('无法读取图片，请重新选择', true);
      } finally {
        if (pictures.local?.url !== url) URL.revokeObjectURL(url);
        if (revision === attempt) {
          reading = false;
          renderStatus();
        }
      }
    }

    function openPDF(initial = null) {
      showPDFCrop((payload, url, name) => {
        setMode('pdf');
        updatePicture('pdf', {payload, url, name});
      }, initial);
    }

    choose.addEventListener('click', () => mode === 'pdf' ? openPDF() : input.click());
    replace.addEventListener('click', () => mode === 'pdf' ? openPDF() : input.click());
    recrop.addEventListener('click', () => openPDF(pictures.pdf.payload));
    remove.addEventListener('click', () => {
      if (mode === 'local') {
        revision++;
        reading = false;
        input.value = '';
      }
      setStatus();
      updatePicture(mode, null);
      choose.focus();
    });
    input.addEventListener('change', () => {
      acceptFiles(input.files);
      input.value = '';
    });
    stage.addEventListener('dragover', event => {
      if (!event.dataTransfer.types.includes('Files') || saving) return;
      event.preventDefault();
      stage.classList.add('is-dragging');
    });
    stage.addEventListener('dragleave', event => {
      if (!stage.contains(event.relatedTarget)) stage.classList.remove('is-dragging');
    });
    stage.addEventListener('drop', event => {
      if (!event.dataTransfer.files.length || saving) return;
      event.preventDefault();
      stage.classList.remove('is-dragging');
      acceptFiles(event.dataTransfer.files);
    });
    const paste = event => acceptFiles(event.detail);
    imageImport.addEventListener('material-image-files', paste);

    function close() {
      revision++;
      if (pictures.local?.file) URL.revokeObjectURL(pictures.local.url);
      imageImport.removeEventListener('material-image-files', paste);
      imageImport.replaceChildren();
      imageImport.hidden = true;
      layout.hidden = addImage.hidden = false;
      host.classList.remove('image-workbench-open');
      title.textContent = '素材库';
      addImage.focus();
    }

    back.addEventListener('click', async () => {
      if ((pictures.local || pictures.pdf || note.value.trim()) &&
          !await showAppConfirm('放弃本次添加的图片和说明？', {
            title: '放弃添加图片？', confirmText: '放弃', tone: 'danger'
          })) return;
      close();
    });

    form.addEventListener('submit', async event => {
      event.preventDefault();
      const picture = pictures[mode];
      if (!picture || save.disabled) return;
      saving = true;
      header.inert = tabs.inert = body.inert = true;
      setStatus('正在保存到素材库…');
      try {
        const payload = picture.file ? {
          title: picture.name,
          data: await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result.split(',')[1]);
            reader.onerror = () => reject(new Error('无法读取图片'));
            reader.readAsDataURL(picture.file);
          })
        } : picture.payload;
        const paths = selectedTags.size ? [...selectedTags] : ['未整理'];
        const result = await post({action: 'collect_image', ...payload, note: note.value, tags: paths});
        if (result.created) {
          filter.value = '';
          selectMaterialOption(typeFilter, 'all', '素材类型');
          if (active && !result.tags.some(path => path === active || path.startsWith(active + '/'))) {
            active = result.tags[0];
            reveal(active);
          }
          selectedImage = result.digest;
          selected = null;
          request++;
        }
        close();
        global.dispatchEvent(new Event('mefinder-materials-change'));
        notice(result.created ? '图片已保存 · ' + result.tags.map(displayPath).join('、') : '这张图片已在素材库中');
      } catch (failure) {
        saving = false;
        header.inert = tabs.inert = body.inert = false;
        setStatus('保存失败 · ' + failure.message, true);
        save.focus();
      }
    });

    renderTagOptions();
    if (!snapshot) {
      materials.loadTags().then(result => {
        if (!form.isConnected) return;
        for (const {path} of result.material_tags) known.add(path);
        tagLoadMessage = '';
        renderTagOptions();
      }, () => {
        if (!form.isConnected) return;
        tagLoadMessage = '暂时无法读取已有标签';
        renderTagOptions();
      });
    }
    renderSource();
    heading.focus({preventScroll: true});
    if (files?.length) acceptFiles(files);
  }

  function openTag(path) {
    choose(path);
    if (!host.classList.contains('active')) navigateTo('materials');
  }

  async function exportMarkdown() {
    const payload = {
      action: 'export', heading: active ? displayPath(active) : '素材库',
      excerpt_ids: visible.filter(excerpt => !excerpt.digest).map(excerpt => excerpt.excerpt_id)
    };
    try {
      const directory = await chooseDesktopExportDirectory();
      if (directory === null) return;
      if (directory !== undefined) payload.output_dir = directory;
      const result = await post(payload);
      if (result.path) {
        notice('已导出到 ' + result.path);
        return;
      }
      const url = URL.createObjectURL(new Blob([result.markdown], {type: 'text/markdown;charset=utf-8'}));
      const link = node('a');
      link.href = url;
      link.download = 'MEFinder-素材库.md';
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (failure) {
      report(failure.message);
    }
  }

  document.getElementById('materials-nav').addEventListener('click', () => navigateTo('materials'));
  document.getElementById('materials-new-tag').addEventListener('click', () => createTag(''));
  collapseTags.addEventListener('click', () => setTagsCollapsed(true));
  expandTags.addEventListener('click', () => setTagsCollapsed(false));
  filter.addEventListener('input', render);
  bindMaterialSelect(typeFilter, value => {
    selectMaterialOption(typeFilter, value, '素材类型');
    render();
  });
  addImage.addEventListener('click', () => showImageImport());
  layout.addEventListener('dragover', event => {
    if (event.dataTransfer.types.includes('Files')) event.preventDefault();
  });
  layout.addEventListener('drop', event => {
    if (!event.dataTransfer.files.length) return;
    event.preventDefault();
    showImageImport(event.dataTransfer.files);
  });
  document.addEventListener('paste', event => {
    if (!host.classList.contains('active') || document.querySelector('dialog[open]')) return;
    const files = [...event.clipboardData.files].filter(file => file.type.startsWith('image/'));
    if (!files.length) return;
    event.preventDefault();
    if (imageImport.hidden) showImageImport(files);
    else imageImport.dispatchEvent(new CustomEvent('material-image-files', {detail: files}));
  });
  exportButton.addEventListener('click', exportMarkdown);
  global.addEventListener('mefinder-materials-change', () => {
    if (host.classList.contains('active')) refresh();
  });
  global.MEFinder.materials = Object.freeze({refresh, openTag, chips});
}(window));
