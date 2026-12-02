const byId = id => document.getElementById(id);
const draft = byId("draft");
const marks = byId("marks");
let revision = 0;
let timer;
let activeRequest;
let issues = [];
let dismissed = new Set();
let filter = "All";
let undo = [];


function element(tag, value) {
  const node = document.createElement(tag);
  node.textContent = value;
  return node;
}

function button(label, action) {
  const node = element("button", label);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
}

function signature(issue) {
  return JSON.stringify([issue.start, issue.end, issue.category, issue.reason]);
}

function render() {
  const pending = issues.filter(issue => !dismissed.has(signature(issue)));
  const categories = ["All", ...new Set(pending.map(issue => issue.category))];
  if (!categories.includes(filter)) filter = "All";
  byId("filters").replaceChildren(...categories.map(category => {
    const count = category === "All" ? pending.length : pending.filter(issue => issue.category === category).length;
    const node = button(count ? `${category} · ${count}` : category, () => {
      filter = category;
      render();
      byId("filters").querySelector('[aria-pressed="true"]').focus();
    });
    node.setAttribute("aria-pressed", String(filter === category));
    return node;
  }));
  byId("filters").hidden = categories.length < 2;
  const visible = pending.filter(issue => filter === "All" || issue.category === filter);
  let cursor = 0;
  marks.replaceChildren();
  const text = draft.value;
  const highlights = visible
    .flatMap(issue => issue.highlights || [[issue.start, issue.end]])
    .sort((left, right) => left[0] - right[0]);
  for (const [start, end] of highlights) {
    if (start < cursor || start === end) continue;
    marks.append(text.slice(cursor, start), element("mark", text.slice(start, end)));
    cursor = end;
  }
  marks.append(text.slice(cursor) + "\n");
  marks.scrollTop = draft.scrollTop;
  byId("cards").replaceChildren(...visible.map(issue => {
    const card = element("article", "");
    const original = text.slice(issue.start, issue.end);
    const anchors = issue.highlights || [[issue.start, issue.end]];
    const label = anchors.map(([start, end]) => text.slice(start, end).trim()).join(", ");
    const locate = button(issue.category + " · " + (label || (original ? "Whitespace" : "Insertion")), () => {
      draft.focus();
      draft.setSelectionRange(anchors[0][0], anchors[0][1]);
    });
    locate.className = "locate";
    card.append(locate, element("p", issue.reason));
    const actions = element("div", "");
    actions.className = "actions";
    for (const replacement of issue.replacements) {
      const label = issue.apply_label && replacement === issue.replacements[0]
        ? "Apply " + issue.apply_label
        : replacement === "" ? "Delete" : `Apply “${replacement.trim() || "space"}”`;
      const apply = button(label, () => {
        if (draft.value !== text) return;
        undo.push({start: issue.start, original, replacement, result: text.slice(0, issue.start) + replacement + text.slice(issue.end)});
        draft.setRangeText(replacement, issue.start, issue.end, "end");
        schedule();
        draft.focus();
      });
      apply.className = "apply";
      actions.append(apply);
    }
    actions.append(button("Dismiss", () => {
      dismissed.add(signature(issue));
      render();
      (byId("cards").querySelector("button") || draft).focus();
      if (issues.every(item => dismissed.has(signature(item)))) {
        byId("status").textContent = "No remaining suggestions.";
      }
    }));
    card.append(actions);
    return card;
  }));
}

function schedule() {
  const current = ++revision;
  clearTimeout(timer);
  activeRequest?.abort();
  issues = [];
  dismissed.clear();
  const text = draft.value;
  const words = text.trim() ? text.trim().split(/\s+/u).length : 0;
  byId("words").textContent = words + (words === 1 ? " word" : " words");
  byId("undo").disabled = undo.length === 0;
  byId("undo").hidden = undo.length === 0;
  byId("status").textContent = text.trim() ? "Checking…" : "Suggestions appear as you write.";
  render();
  if (!text.trim()) return;
  timer = setTimeout(async () => {
    const controller = new AbortController();
    activeRequest = controller;
    try {
      const response = await fetch("/check", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({text, variant: "en-US"}),
        signal: controller.signal
      });
      const result = await response.json();
      if (current !== revision) return;
      if (!response.ok) throw new Error(result.error);
      issues = result.issues;
      byId("status").textContent = issues.length ? "" : "No suggestions found.";
      if (result.engine.startsWith("LanguageTool active")) {
        byId("status").textContent += (issues.length ? "" : " ") + "LanguageTool active.";
      } else if (result.engine.includes("unavailable")) {
        byId("status").textContent += (issues.length ? "" : " ") + "Using built-in checks. LanguageTool is unavailable.";
      }
      render();
    } catch (error) {
      if (current === revision) byId("status").textContent = "Couldn’t check the draft. " + error.message;
    }
  }, 450);
}

draft.addEventListener("input", () => {
  undo = [];
  schedule();
});
draft.addEventListener("scroll", () => { marks.scrollTop = draft.scrollTop; });
byId("undo").addEventListener("click", () => {
  const last = undo.pop();
  if (!last || draft.value !== last.result) return;
  draft.setRangeText(last.original, last.start, last.start + last.replacement.length, "end");
  schedule();
  draft.focus();
});
const fileInput = byId("file");
const uploadButton = byId("upload-doc");
const uploadStatus = byId("upload-status");
let documentAction = 0;

function showUploadStatus(message) {
  uploadStatus.textContent = message;
  uploadStatus.hidden = !message;
}

function openDocument(text, title) {
  undo = [];
  filter = "All";
  draft.value = text;
  draft.scrollTop = 0;
  byId("draft-title").textContent = title;
  showUploadStatus("");
  schedule();
  draft.focus();
}

function canReplaceDraft() {
  return !draft.value.trim() || confirm("Replace the current draft? Copy it first if you want to keep it.");
}

byId("new-doc").addEventListener("click", () => {
  if (!canReplaceDraft()) return;
  documentAction++;
  uploadButton.disabled = false;
  openDocument("", "Untitled document");
});

uploadButton.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", async () => {
  const file = fileInput.files[0];
  fileInput.value = "";
  if (!file) return;
  const kind = file.name.split(".").pop().toLowerCase();
  if (!["txt", "docx"].includes(kind)) {
    showUploadStatus("Choose a .txt or .docx file.");
    return;
  }
  if (file.size > 5 * 1024 * 1024) {
    showUploadStatus("Choose a file up to 5 MB.");
    return;
  }
  const action = ++documentAction;
  uploadButton.disabled = true;
  showUploadStatus("Opening document…");
  try {
    const response = await fetch("/import/" + kind, {method: "POST", body: file});
    const result = await response.json();
    if (action !== documentAction) return;
    if (!response.ok) throw new Error(result.error);
    if (canReplaceDraft()) openDocument(result.text, file.name);
    else showUploadStatus("");
  } catch (error) {
    if (action === documentAction) showUploadStatus(error.message || "Could not open the document.");
  } finally {
    if (action === documentAction) uploadButton.disabled = false;
  }
});
schedule();
