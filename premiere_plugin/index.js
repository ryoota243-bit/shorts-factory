// @ts-check
/** @import { premierepro, Sequence, Project, ProjectItem, FolderItem, Action } from "@adobe/premierepro" */

/** @type {premierepro} */
const ppro = require("premierepro");
const uxp = require("uxp");
/** @type {any} */
const fs = /** @type {any} */ (uxp.storage).localFileSystem; // documented API; missing from the type file

const logEl = /** @type {HTMLElement} */ (document.getElementById("log"));

/** @param {string} msg @param {string} [cls] */
function log(msg, cls) {
  const line = document.createElement("div");
  if (cls) line.className = cls;
  line.textContent = msg;
  logEl.appendChild(line);
}

/** @param {string} p */
function baseName(p) {
  return p.split(/[\\/]/).pop() || p;
}

/** @param {string} p */
function norm(p) {
  return p.replace(/\\/g, "/").toLowerCase();
}

/**
 * Lowest video track above V1 with nothing in [start, end) for every diagram.
 * @param {Sequence} seq
 * @param {{start: bigint, end: bigint}[]} spans
 */
async function freeVideoTrack(seq, spans) {
  const count = await seq.getVideoTrackCount();
  for (let i = 1; i < count; i++) {
    const track = await seq.getVideoTrack(i);
    const clips = await track.getTrackItems(ppro.Constants.TrackItemType.CLIP, false);
    let free = true;
    for (const c of clips) {
      const s = BigInt((await c.getStartTime()).ticks);
      const e = BigInt((await c.getEndTime()).ticks);
      if (spans.some((sp) => sp.start < e && s < sp.end)) { free = false; break; }
    }
    if (free) return { index: i, isNew: false };
  }
  return { index: count, isNew: true };
}

/**
 * @param {Project} project
 * @param {(Action | null)[]} actions
 * @param {string} undo
 */
function run(project, actions, undo) {
  let ok = false;
  project.lockedAccess(() => {
    ok = project.executeTransaction((compound) => {
      for (const a of actions) if (a) compound.addAction(a);
    }, undo);
  });
  return ok;
}

async function place() {
  logEl.textContent = "";
  const folder = await fs.getFolder();
  if (!folder) return;

  // 1. what to place
  /** @type {any} */
  let data;
  try {
    const entry = /** @type {any} */ (await folder.getEntry("premiere_items.json"));
    data = JSON.parse(await entry.read());
  } catch (e) {
    log("このフォルダに premiere_items.json がありません。zip を展開したフォルダを選んでください。", "err");
    return;
  }
  const sep = folder.nativePath.includes("\\") ? "\\" : "/";
  /** @type {string[]} */
  const paths = [];
  for (const it of data.items) {
    try {
      await folder.getEntry(it.file);
    } catch (e) {
      log(`見つかりません: ${it.file}`, "err");
      return;
    }
    paths.push(folder.nativePath.replace(/[\\/]$/, "") + sep + it.file.split("/").join(sep));
  }

  // 2. where
  const project = await ppro.Project.getActiveProject();
  const seq = project && (await project.getActiveSequence());
  if (!project || !seq) {
    log("シーケンスを開いてから押してください。", "err");
    return;
  }
  const offset = /** @type {HTMLInputElement} */ (document.getElementById("playhead")).checked
    ? BigInt((await seq.getPlayerPosition()).ticks) : 0n;
  const spans = data.items.map((/** @type {any} */ it) => ({
    start: offset + BigInt(it.start_ticks), end: offset + BigInt(it.end_ticks),
  }));
  const track = await freeVideoTrack(seq, spans);
  log(`シーケンス「${seq.name}」の V${track.index + 1} に置きます${track.isNew ? "（新しいトラック）" : ""}`);

  // 3. import into a new bin
  const root = await project.getRootItem();
  const binName = `図解 ${data.name}`.slice(0, 60);
  const before = new Set((await root.getItems()).map((i) => i.name));
  if (!run(project, [root.createBinAction(binName, true)], "図解用のビンを作成")) {
    log("ビンを作れませんでした。", "err");
    return;
  }
  const bin = (await root.getItems()).find((i) => !before.has(i.name) && i.name.startsWith(binName));
  if (!bin) {
    log("作ったビンが見つかりません。", "err");
    return;
  }
  if (!(await project.importFiles(paths, true, bin, false))) {
    log("図解ファイルを読み込めませんでした。", "err");
    return;
  }
  const imported = await ppro.FolderItem.cast(bin).getItems();
  /** @type {Map<string, ProjectItem>} */
  const byPath = new Map();
  for (const item of imported) {
    try {
      byPath.set(norm(await ppro.ClipProjectItem.cast(item).getMediaFilePath()), item);
    } catch (e) { /* not a clip */ }
  }

  // 4. place them (one undo step)
  const editor = ppro.SequenceEditor.getEditor(seq);
  const markers = /** @type {HTMLInputElement} */ (document.getElementById("markers")).checked
    ? await ppro.Markers.getMarkers(seq) : null;
  /** @type {(Action | null)[]} */
  const actions = [];
  /** @type {string[]} */
  const missing = [];
  data.items.forEach((/** @type {any} */ it, /** @type {number} */ i) => {
    const item = byPath.get(norm(paths[i])) || imported.find((p) => p.name === baseName(it.file));
    if (!item) { missing.push(it.file); return; }
    const at = ppro.TickTime.createWithTicks(spans[i].start.toString());
    actions.push(editor.createOverwriteItemAction(item, at, track.index, 0));
    if (markers) {
      const len = ppro.TickTime.createWithTicks((spans[i].end - spans[i].start).toString());
      actions.push(markers.createAddMarkerAction(it.name, ppro.Marker.MARKER_TYPE_COMMENT, at, len, it.say || ""));
    }
  });
  if (missing.length) {
    log(`読み込んだ中に見つからないファイル: ${missing.join(", ")}`, "err");
    return;
  }
  if (!run(project, actions, "図解を配置")) {
    log("配置できませんでした。トラックがロックされていないか確認してください。", "err");
    return;
  }
  log(`${data.items.length} 個の図解を置きました（Ctrl+Z でまとめて取り消せます）`, "ok");
}

const btn = /** @type {HTMLButtonElement} */ (document.getElementById("go"));
btn.addEventListener("click", async () => {
  btn.disabled = true;
  try {
    await place();
  } catch (e) {
    log(`エラー: ${e && /** @type {any} */ (e).message || e}`, "err");
  } finally {
    btn.disabled = false;
  }
});
