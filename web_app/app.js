const state = {
  view: "favorites",
  notes: [],
  favorites: [],
  changes: { dates: [], items: {} },
  meta: {},
  selected: null,
  query: "",
  scope: "all",
  changeDate: "",
  changeType: "全部",
  detailCollapsed: false,
  pendingNotePath: "",
  pendingRenamePath: "",
};

const $ = (id) => document.getElementById(id);
const icon = (name) => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"></use></svg>`;

const els = {
  navItems: [...document.querySelectorAll(".nav-item")],
  title: $("viewTitle"),
  subtitle: $("viewSubtitle"),
  search: $("searchInput"),
  clearSearch: $("clearSearchBtn"),
  actions: $("toolbarActions"),
  workspace: $("workspace"),
  listPane: $("listPane"),
  filters: $("scopeFilters"),
  resultCount: $("resultCount"),
  head: $("listHead"),
  body: $("listBody"),
  empty: $("detailEmpty"),
  detail: $("detailContent"),
  detailName: $("detailName"),
  detailPath: $("detailPath"),
  detailType: $("detailType"),
  detailState: $("detailState"),
  detailFileIcon: $("detailFileIcon"),
  note: $("noteEditor"),
  noteSaveState: $("noteSaveState"),
  favoriteButton: $("favoriteBtn"),
  status: $("statusText"),
  toast: $("toast"),
  quickToggle: $("quickToggle"),
  quickPanel: $("quickPanel"),
  quickClose: $("quickClose"),
  quickSearch: $("quickSearch"),
  quickList: $("quickList"),
  noteDialog: $("noteDialog"),
  dialogItemName: $("dialogItemName"),
  dialogItemPath: $("dialogItemPath"),
  dialogNote: $("dialogNote"),
  renameDialog: $("renameDialog"),
  renameItemPath: $("renameItemPath"),
  renameInput: $("renameInput"),
  contextMenu: $("contextMenu"),
};

async function api(path, options = {}) {
  const init = {
    headers: { "Content-Type": "application/json" },
    ...options,
  };
  if (init.body && typeof init.body !== "string") init.body = JSON.stringify(init.body);
  const response = await fetch(path, init);
  const data = await response.json();
  if (!response.ok || data.ok === false) throw new Error(data.message || "请求失败");
  return data;
}

async function loadState({ quiet = false } = {}) {
  const selectedPath = state.selected?.path || "";
  const data = await api("/api/state");
  state.notes = data.notes || [];
  state.favorites = data.favorites || [];
  state.changes = data.changes || { dates: [], items: {} };
  state.meta = data.meta || {};
  if (!state.changeDate && state.changes.dates.length) state.changeDate = state.changes.dates[0];

  if (selectedPath) {
    const updated = allPathRows().find((row) => samePath(row.path, selectedPath));
    if (updated) state.selected = { ...state.selected, ...updated };
  }

  updateCounters();
  render();
  if (!quiet) toast("数据已刷新");
}

function allPathRows() {
  const changes = Object.values(state.changes.items || {}).flat();
  return [...state.favorites, ...state.notes, ...changes];
}

function updateCounters() {
  $("favoriteCount").textContent = state.favorites.length;
  $("noteCount").textContent = state.notes.length;
  $("changeCount").textContent = state.changes.dates.length;
  els.status.textContent = `${state.favorites.length} 常用 · ${state.notes.length} 备注`;
}

function setView(view) {
  if (state.view === view) return;
  state.view = view;
  state.selected = null;
  state.scope = "all";
  state.query = "";
  els.search.value = "";
  els.quickPanel.classList.add("hidden");
  els.quickToggle.setAttribute("aria-expanded", "false");
  els.navItems.forEach((button) => button.classList.toggle("active", button.dataset.view === view));
  render();
}

function setSelected(item) {
  state.selected = item;
  els.noteSaveState.textContent = "";
  if (window.innerWidth <= 900) setDetailCollapsed(false);
  renderRows();
  renderDetail();
}

function render() {
  renderToolbar();
  renderFilters();
  renderRows();
  ensureSelection();
  renderDetail();
  renderQuickList();
}

function renderToolbar() {
  const config = {
    favorites: { title: "常用文件", placeholder: "搜索名称或路径" },
    notes: { title: "文件备注", placeholder: "搜索备注、名称或路径" },
    changes: { title: "变更记录", placeholder: "搜索变更记录" },
    settings: { title: "数据设置", placeholder: "搜索设置项" },
  }[state.view];

  els.title.textContent = config.title;
  els.search.placeholder = config.placeholder;
  els.clearSearch.classList.toggle("hidden", !state.query);
  els.actions.innerHTML = "";

  if (state.view === "favorites") {
    addAction("添加文件夹", "folder-plus", () => pickAndFavorite("folder"), true);
    addAction("添加文件", "file-plus", () => pickAndFavorite("file"));
  } else if (state.view === "notes") {
    addAction("文件夹备注", "folder-plus", () => pickAndNote("folder"), true);
    addAction("文件备注", "file-plus", () => pickAndNote("file"));
  } else if (state.view === "changes") {
    const dateSelect = document.createElement("select");
    dateSelect.title = "日志日期";
    dateSelect.innerHTML = state.changes.dates.length
      ? state.changes.dates.map((date) => `<option value="${escapeAttr(date)}">${formatDateKey(date)}</option>`).join("")
      : "<option value=''>无日志</option>";
    dateSelect.value = state.changeDate;
    dateSelect.onchange = () => {
      state.changeDate = dateSelect.value;
      state.selected = null;
      renderRows();
      ensureSelection();
      renderDetail();
    };
    els.actions.appendChild(dateSelect);

    const typeSelect = document.createElement("select");
    typeSelect.title = "变更类型";
    typeSelect.innerHTML = ["全部", "created", "modified", "deleted", "moved"]
      .map((type) => `<option value="${type}">${eventLabel(type)}</option>`)
      .join("");
    typeSelect.value = state.changeType;
    typeSelect.onchange = () => {
      state.changeType = typeSelect.value;
      state.selected = null;
      renderRows();
      ensureSelection();
      renderDetail();
    };
    els.actions.appendChild(typeSelect);
  }

  addAction("刷新", "refresh", () => loadState(), false, true);
}

function addAction(label, iconName, handler, primary = false, optionalLabel = false) {
  const button = document.createElement("button");
  if (primary) button.classList.add("primary-btn");
  button.title = label;
  button.innerHTML = `${icon(iconName)}<span class="${optionalLabel ? "button-label-optional" : ""}">${label}</span>`;
  button.onclick = handler;
  els.actions.appendChild(button);
}

function renderFilters() {
  const filters = {
    favorites: [
      ["all", "全部"],
      ["folder", "文件夹"],
      ["file", "文件"],
      ["missing", "失效"],
    ],
    notes: [
      ["all", "全部"],
      ["exists", "有效"],
      ["missing", "失效"],
    ],
    changes: [],
    settings: [],
  }[state.view];

  els.filters.innerHTML = "";
  for (const [value, label] of filters) {
    const button = document.createElement("button");
    button.textContent = label;
    button.classList.toggle("active", state.scope === value);
    button.onclick = () => {
      state.scope = value;
      state.selected = null;
      renderFilters();
      renderRows();
      ensureSelection();
      renderDetail();
    };
    els.filters.appendChild(button);
  }
}

function currentRows() {
  let rows = [];
  if (state.view === "favorites") rows = [...state.favorites];
  if (state.view === "notes") rows = [...state.notes];
  if (state.view === "changes") rows = [...(state.changes.items[state.changeDate] || [])];
  if (state.view === "settings") rows = settingsRows();

  if (state.view === "favorites") {
    if (state.scope === "folder") rows = rows.filter((row) => row.type === "文件夹");
    if (state.scope === "file") rows = rows.filter((row) => row.type === "文件");
    if (state.scope === "missing") rows = rows.filter((row) => !row.exists);
  }
  if (state.view === "notes") {
    if (state.scope === "exists") rows = rows.filter((row) => row.exists);
    if (state.scope === "missing") rows = rows.filter((row) => !row.exists);
  }
  if (state.view === "changes" && state.changeType !== "全部") {
    rows = rows.filter((row) => row.event_type === state.changeType);
  }

  const query = state.query.trim().toLowerCase();
  if (query) rows = rows.filter((row) => JSON.stringify(row).toLowerCase().includes(query));
  return rows;
}

function settingsRows() {
  return [
    { name: "程序目录", path: state.meta.base_dir, type: "文件夹", exists: true, note: "Web 服务和资源文件所在位置" },
    { name: "备注配置", path: state.meta.config_file, type: "文件", exists: true, note: `${state.notes.length} 条文件备注` },
    { name: "常用清单", path: state.meta.favorites_json, type: "文件", exists: true, note: `${state.favorites.length} 个常用项目` },
    { name: "变更日志", path: state.meta.log_dir, type: "文件夹", exists: true, note: `${state.changes.dates.length} 天日志记录` },
  ].filter((row) => row.path);
}

function renderRows() {
  const rows = currentRows();
  const layout = {
    favorites: {
      cols: "minmax(220px, 1.15fr) minmax(220px, 1fr) 76px 68px",
      headers: ["名称", "路径", "类型", "状态"],
    },
    notes: {
      cols: "minmax(210px, 1fr) minmax(190px, .9fr) minmax(220px, 1fr) 68px",
      headers: ["名称", "备注", "路径", "状态"],
    },
    changes: {
      cols: "minmax(150px, .72fr) 72px minmax(190px, .9fr) minmax(240px, 1.15fr) 68px",
      headers: ["时间", "类型", "文件", "路径", "状态"],
    },
    settings: {
      cols: "minmax(220px, .8fr) minmax(390px, 1.6fr)",
      headers: ["项目", "位置"],
    },
  }[state.view];

  els.listPane.dataset.view = state.view;
  els.head.style.setProperty("--cols", layout.cols);
  els.head.innerHTML = layout.headers.map((header) => `<span>${header}</span>`).join("");
  els.body.innerHTML = "";
  els.resultCount.textContent = `${rows.length} 项`;
  els.subtitle.textContent = `${rows.length} 项`;

  if (!rows.length) {
    const message = state.query ? "没有匹配结果" : "这里还没有内容";
    els.body.innerHTML = `
      <div class="empty-list">
        <div class="empty-mark">${icon(state.view === "favorites" ? "star" : "search")}</div>
        <strong>${message}</strong>
        <span>${state.query ? "换个关键词再试试" : emptyHint()}</span>
      </div>`;
    return;
  }

  for (const row of rows) {
    const button = document.createElement("button");
    button.className = "list-row list-grid";
    button.style.setProperty("--cols", layout.cols);
    button.classList.toggle("selected", rowKey(row) === rowKey(state.selected));
    button.innerHTML = rowHtml(row);
    button.onclick = () => setSelected(row);
    button.ondblclick = () => row.path && postPath("/api/open", row.path);
    button.oncontextmenu = (event) => showFileContextMenu(event, row);
    els.body.appendChild(button);
  }
}

function emptyHint() {
  if (state.view === "favorites") return "点击右上角添加文件或文件夹";
  if (state.view === "notes") return "为常用路径添加一条备注";
  if (state.view === "changes") return "当前日期没有变更记录";
  return "没有可显示的设置项";
}

function ensureSelection() {
  const rows = currentRows();
  if (!rows.length) {
    state.selected = null;
    return;
  }
  if (!rows.some((row) => rowKey(row) === rowKey(state.selected))) {
    state.selected = rows[0];
    renderRows();
  }
}

function rowHtml(row) {
  if (state.view === "favorites") {
    return `
      ${nameCell(row, row.added_time ? `添加于 ${shortDate(row.added_time)}` : row.type)}
      <span class="path-text" title="${escapeAttr(row.path)}">${escapeHtml(row.path)}</span>
      <span class="type-pill">${escapeHtml(row.type || "未知")}</span>
      ${statePill(row.exists)}
    `;
  }
  if (state.view === "notes") {
    return `
      ${nameCell(row, row.type || "路径")}
      <span class="note-preview" title="${escapeAttr(row.note || "")}">${escapeHtml(row.note || "未填写")}</span>
      <span class="path-text" title="${escapeAttr(row.path)}">${escapeHtml(row.path)}</span>
      ${statePill(row.exists)}
    `;
  }
  if (state.view === "changes") {
    return `
      <span class="cell-muted">${escapeHtml(formatTimestamp(row.timestamp))}</span>
      <span class="event-pill ${escapeAttr(row.event_type || "")}">${eventLabel(row.event_type)}</span>
      ${nameCell(row, row.size_kb === "" ? "" : `${row.size_kb} KB`)}
      <span class="path-text" title="${escapeAttr(row.path || "")}">${escapeHtml(row.path || "")}</span>
      ${statePill(row.exists)}
    `;
  }
  return `${nameCell(row, row.note || row.type)}<span class="path-text" title="${escapeAttr(row.path)}">${escapeHtml(row.path)}</span>`;
}

function nameCell(row, secondary = "") {
  return `
    <span class="name-cell">
      ${rowIcon(row)}
      <span class="name-copy">
        <strong title="${escapeAttr(row.name || itemName(row.path))}">${escapeHtml(row.name || itemName(row.path))}</strong>
        <small>${escapeHtml(secondary)}</small>
      </span>
    </span>`;
}

function rowIcon(row) {
  const missing = row.exists === false;
  const isFolder = row.type === "文件夹";
  const classes = ["row-icon", isFolder ? "folder" : "file", missing ? "missing" : ""].filter(Boolean).join(" ");
  const iconName = missing ? "alert" : isFolder ? "folder" : "file";
  return `<span class="${classes}">${icon(iconName)}</span>`;
}

function renderDetail() {
  const item = state.selected;
  const hasPath = Boolean(item?.path);
  els.empty.classList.toggle("hidden", hasPath);
  els.detail.classList.toggle("hidden", !hasPath);
  if (!hasPath) return;

  const exists = item.exists !== false;
  const isFolder = item.type === "文件夹";
  const favorite = isFavorite(item.path);
  els.detailName.textContent = item.name || itemName(item.path);
  els.detailPath.textContent = item.path;
  els.detailType.textContent = item.type || eventLabel(item.event_type) || "路径";
  els.detailState.textContent = exists ? "路径有效" : "路径失效";
  els.detailState.className = `state-pill ${exists ? "ok" : "missing"}`;
  els.detailFileIcon.className = `file-mark ${isFolder ? "" : "file"} ${exists ? "" : "missing"}`.trim();
  els.detailFileIcon.innerHTML = icon(exists ? (isFolder ? "folder" : "file") : "alert");

  const note = state.notes.find((row) => samePath(row.path, item.path))?.note || "";
  if (document.activeElement !== els.note) els.note.value = note;
  els.favoriteButton.classList.toggle("is-favorite", favorite);
  els.favoriteButton.querySelector("span").textContent = favorite ? "移出常用" : "加入常用";
}

function renderQuickList() {
  const query = els.quickSearch.value.trim().toLowerCase();
  const rows = [];
  const seen = new Set();
  for (const row of [...state.favorites, ...state.notes]) {
    const key = (row.path || "").toLowerCase();
    if (!key || seen.has(key)) continue;
    seen.add(key);
    const note = state.notes.find((noteRow) => samePath(noteRow.path, row.path))?.note || row.path;
    if (query && !`${row.name} ${row.path} ${note}`.toLowerCase().includes(query)) continue;
    rows.push({ ...row, quickNote: note });
  }

  els.quickList.innerHTML = rows.slice(0, 50).map((row) => `
    <button class="quick-item" data-path="${escapeAttr(row.path)}">
      ${rowIcon(row)}
      <span class="quick-item-copy"><strong>${escapeHtml(row.name || itemName(row.path))}</strong><span>${escapeHtml(row.quickNote)}</span></span>
      ${icon("chevron")}
    </button>
  `).join("") || `
    <div class="empty-list"><div class="empty-mark">${icon("search")}</div><strong>没有匹配结果</strong></div>`;

  els.quickList.querySelectorAll(".quick-item").forEach((button) => {
    const row = rows.find((item) => samePath(item.path, button.dataset.path));
    button.onclick = () => postPath("/api/open", button.dataset.path);
    button.oncontextmenu = (event) => row && showFileContextMenu(event, row);
  });
}

function menuButton(label, iconName, handler, danger = false) {
  const button = document.createElement("button");
  if (danger) button.classList.add("danger");
  button.setAttribute("role", "menuitem");
  button.innerHTML = `${icon(iconName)}<span>${label}</span>`;
  button.onclick = async () => {
    hideContextMenu();
    await handler();
  };
  els.contextMenu.appendChild(button);
}

function menuSeparator() {
  const separator = document.createElement("div");
  separator.className = "context-menu-separator";
  els.contextMenu.appendChild(separator);
}

function positionContextMenu(event) {
  els.contextMenu.classList.remove("hidden");
  const margin = 8;
  const width = els.contextMenu.offsetWidth;
  const height = els.contextMenu.offsetHeight;
  const left = Math.max(margin, Math.min(event.clientX, window.innerWidth - width - margin));
  const top = Math.max(margin, Math.min(event.clientY, window.innerHeight - height - margin));
  els.contextMenu.style.left = `${left}px`;
  els.contextMenu.style.top = `${top}px`;
}

function showFileContextMenu(event, row) {
  event.preventDefault();
  event.stopPropagation();
  state.selected = row;
  renderRows();
  renderDetail();
  els.contextMenu.innerHTML = "";

  menuButton("打开", "open", () => postPath("/api/open", row.path));
  menuButton("在资源管理器中定位", "locate", () => postPath("/api/reveal", row.path));
  menuButton("复制路径", "copy", () => copyText(row.path));
  menuButton("在此打开终端", "terminal", () => postPath("/api/terminal", row.path));
  menuButton("编辑备注", "note", () => openNoteEditor(row.path));
  menuSeparator();

  if (isFavorite(row.path)) {
    menuButton("重命名常用项", "file", () => openRenameDialog(row));
    menuButton("从常用中移除", "trash", () => updateFavorite(row.path, true), true);
  } else {
    menuButton("加入常用", "star", () => updateFavorite(row.path, false));
  }
  positionContextMenu(event);
}

function showGlobalContextMenu(event) {
  event.preventDefault();
  event.stopPropagation();
  els.contextMenu.innerHTML = "";
  if (state.view === "favorites") {
    menuButton("添加文件夹", "folder-plus", () => pickAndFavorite("folder"));
    menuButton("添加文件", "file-plus", () => pickAndFavorite("file"));
  } else if (state.view === "notes") {
    menuButton("添加文件夹备注", "folder-plus", () => pickAndNote("folder"));
    menuButton("添加文件备注", "file-plus", () => pickAndNote("file"));
  }
  if (els.contextMenu.childElementCount) menuSeparator();
  menuButton("刷新数据", "refresh", () => loadState());
  positionContextMenu(event);
}

function hideContextMenu() {
  els.contextMenu.classList.add("hidden");
}

function setDetailCollapsed(collapsed) {
  state.detailCollapsed = collapsed;
  els.workspace.classList.toggle("detail-collapsed", collapsed);
  $("showDetailBtn").classList.toggle("hidden", !collapsed);
}

function statePill(exists) {
  return exists
    ? `<span class="state-pill ok">有效</span>`
    : `<span class="state-pill missing">失效</span>`;
}

function eventLabel(type) {
  const labels = { 全部: "全部类型", created: "创建", modified: "修改", deleted: "删除", moved: "移动" };
  return escapeHtml(labels[type] || type || "未知");
}

async function pickAndNote(kind) {
  try {
    const { path } = await api(`/api/pick?kind=${kind}`);
    if (!path) return;
    openNoteEditor(path);
  } catch (error) {
    toast(error.message);
  }
}

function openNoteEditor(path) {
  state.pendingNotePath = path;
  els.dialogItemName.textContent = itemName(path);
  els.dialogItemPath.textContent = path;
  els.dialogNote.value = state.notes.find((row) => samePath(row.path, path))?.note || "";
  els.noteDialog.showModal();
  setTimeout(() => els.dialogNote.focus(), 0);
}

function openRenameDialog(row) {
  state.pendingRenamePath = row.path;
  els.renameItemPath.textContent = row.path;
  els.renameInput.value = row.name || itemName(row.path);
  els.renameDialog.showModal();
  setTimeout(() => {
    els.renameInput.focus();
    els.renameInput.select();
  }, 0);
}

async function saveRename(event) {
  event.preventDefault();
  if (!state.pendingRenamePath) return;
  try {
    const data = await api("/api/favorite/rename", {
      method: "POST",
      body: { path: state.pendingRenamePath, name: els.renameInput.value },
    });
    state.favorites = data.favorites;
    const renamed = state.favorites.find((row) => samePath(row.path, state.pendingRenamePath));
    if (renamed) state.selected = renamed;
    state.pendingRenamePath = "";
    els.renameDialog.close();
    render();
    toast("名称已保存");
  } catch (error) {
    toast(error.message);
  }
}

async function saveDialogNote(event) {
  event.preventDefault();
  if (!state.pendingNotePath) return;
  try {
    const data = await api("/api/note", {
      method: "POST",
      body: { path: state.pendingNotePath, note: els.dialogNote.value },
    });
    state.notes = data.notes;
    state.pendingNotePath = "";
    els.noteDialog.close();
    updateCounters();
    if (state.view === "notes") {
      state.selected = null;
      render();
    } else {
      renderQuickList();
    }
    toast("备注已保存");
  } catch (error) {
    toast(error.message);
  }
}

async function pickAndFavorite(kind) {
  try {
    const { path } = await api(`/api/pick?kind=${kind}`);
    if (!path) return;
    const data = await api("/api/favorite/add", { method: "POST", body: { path } });
    state.favorites = data.favorites;
    state.selected = state.favorites.find((row) => samePath(row.path, path)) || null;
    updateCounters();
    render();
    toast("已加入常用");
  } catch (error) {
    toast(error.message);
  }
}

async function saveNote() {
  if (!state.selected?.path) return;
  try {
    const data = await api("/api/note", {
      method: "POST",
      body: { path: state.selected.path, note: els.note.value },
    });
    state.notes = data.notes;
    els.noteSaveState.textContent = "已保存";
    updateCounters();
    renderRows();
    renderQuickList();
    toast("备注已保存");
  } catch (error) {
    toast(error.message);
  }
}

async function toggleCurrentFavorite() {
  if (!state.selected?.path) return;
  await updateFavorite(state.selected.path, isFavorite(state.selected.path));
}

async function updateFavorite(path, removing) {
  const endpoint = removing ? "/api/favorite/remove" : "/api/favorite/add";
  try {
    const data = await api(endpoint, { method: "POST", body: { path } });
    state.favorites = data.favorites;
    updateCounters();
    if (removing && state.view === "favorites") state.selected = null;
    render();
    toast(removing ? "已移出常用" : "已加入常用");
  } catch (error) {
    toast(error.message);
  }
}

function isFavorite(path) {
  return state.favorites.some((row) => samePath(row.path, path));
}

async function postPath(endpoint, path) {
  if (!path) return;
  try {
    const data = await api(endpoint, { method: "POST", body: { path } });
    toast(data.message || "已完成");
  } catch (error) {
    toast(error.message);
  }
}

async function copyPath() {
  const path = state.selected?.path;
  if (!path) return;
  await copyText(path);
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch (_error) {
    const helper = document.createElement("textarea");
    helper.value = text;
    helper.style.position = "fixed";
    helper.style.opacity = "0";
    document.body.appendChild(helper);
    helper.select();
    document.execCommand("copy");
    helper.remove();
  }
  toast("路径已复制");
}

function toast(text) {
  els.toast.textContent = text;
  els.toast.classList.remove("hidden");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => els.toast.classList.add("hidden"), 1700);
}

function samePath(a, b) {
  return (a || "").toLowerCase() === (b || "").toLowerCase();
}

function rowKey(row) {
  if (!row) return "";
  return (row.path || `${row.name || row.item || ""}:${row.timestamp || ""}`).toLowerCase();
}

function itemName(path) {
  return (path || "").split(/[\\/]/).filter(Boolean).pop() || path || "";
}

function shortDate(value) {
  const match = String(value || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
  return match ? `${match[2]}-${match[3]}` : value || "";
}

function formatTimestamp(value) {
  const text = String(value || "");
  return text.replace(/^\d{4}-(\d{2})-(\d{2})[ T]/, "$1-$2 ");
}

function formatDateKey(key) {
  if (/^\d{8}$/.test(key)) return `${key.slice(0, 4)}-${key.slice(4, 6)}-${key.slice(6)}`;
  return key;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

function escapeAttr(value) {
  return escapeHtml(value).replace(/`/g, "&#96;");
}

els.navItems.forEach((button) => button.addEventListener("click", () => setView(button.dataset.view)));
els.search.addEventListener("input", () => {
  state.query = els.search.value;
  state.selected = null;
  els.clearSearch.classList.toggle("hidden", !state.query);
  renderRows();
  ensureSelection();
  renderDetail();
});
els.search.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && state.selected?.path) postPath("/api/open", state.selected.path);
});
els.clearSearch.onclick = () => {
  state.query = "";
  els.search.value = "";
  els.clearSearch.classList.add("hidden");
  renderRows();
  ensureSelection();
  renderDetail();
  els.search.focus();
};
$("reloadBtn").onclick = () => loadState();
$("saveNoteBtn").onclick = saveNote;
$("openBtn").onclick = () => postPath("/api/open", state.selected?.path);
$("revealBtn").onclick = () => postPath("/api/reveal", state.selected?.path);
$("terminalBtn").onclick = () => postPath("/api/terminal", state.selected?.path);
$("favoriteBtn").onclick = toggleCurrentFavorite;
$("copyPathBtn").onclick = copyPath;
$("closeDetailBtn").onclick = () => setDetailCollapsed(true);
$("showDetailBtn").onclick = () => setDetailCollapsed(false);
els.note.addEventListener("input", () => { els.noteSaveState.textContent = "未保存"; });
$("dialogSaveBtn").onclick = saveDialogNote;
$("renameSaveBtn").onclick = saveRename;

els.quickToggle.onclick = () => {
  const opening = els.quickPanel.classList.contains("hidden");
  els.quickPanel.classList.toggle("hidden", !opening);
  els.quickToggle.setAttribute("aria-expanded", String(opening));
  if (opening) {
    renderQuickList();
    setTimeout(() => els.quickSearch.focus(), 0);
  }
};
els.quickClose.onclick = () => {
  els.quickPanel.classList.add("hidden");
  els.quickToggle.setAttribute("aria-expanded", "false");
};
els.quickSearch.addEventListener("input", renderQuickList);

document.addEventListener("click", (event) => {
  hideContextMenu();
  if (els.quickPanel.classList.contains("hidden")) return;
  if (!els.quickPanel.contains(event.target) && !els.quickToggle.contains(event.target)) {
    els.quickPanel.classList.add("hidden");
    els.quickToggle.setAttribute("aria-expanded", "false");
  }
});

els.body.addEventListener("contextmenu", (event) => {
  if (!event.target.closest(".list-row")) showGlobalContextMenu(event);
});
els.head.addEventListener("contextmenu", showGlobalContextMenu);
window.addEventListener("blur", hideContextMenu);
window.addEventListener("resize", hideContextMenu);
els.body.addEventListener("scroll", hideContextMenu, { passive: true });

window.addEventListener("keydown", (event) => {
  if (event.ctrlKey && event.key.toLowerCase() === "f") {
    event.preventDefault();
    els.search.focus();
    els.search.select();
  }
  if (event.key === "Escape" && !els.quickPanel.classList.contains("hidden")) {
    els.quickPanel.classList.add("hidden");
    els.quickToggle.setAttribute("aria-expanded", "false");
  }
  if (event.key === "Escape") hideContextMenu();
});

loadState({ quiet: true }).catch((error) => {
  els.status.textContent = "连接失败";
  toast(error.message);
});
