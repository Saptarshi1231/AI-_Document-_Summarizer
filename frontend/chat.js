const $ = (id) => document.getElementById(id);
let selectedFile = null, documents = [], activeId = null, signedIn = false;
async function api(path, options = {}) {
  let response;
  try { response = await fetch(path, { credentials: "same-origin", ...options }); }
  catch { throw new Error("Could not reach the server. Try again."); }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "Request failed.");
  return data;
}
function clearAuthState() {
  signedIn = false; activeId = null; documents = [];
  $("account").textContent = "Not signed in";
  $("uploadButton").disabled = true;
  $("question").disabled = true; $("askButton").disabled = true;
  $("uploadError").textContent = "Please log in on the main page, then return here.";
  $("documents").replaceChildren();
  $("messages").textContent = "Sign in to upload documents and start chatting.";
}
function renderDocuments() {
  const list = $("documents"); list.replaceChildren();
  documents.forEach((doc) => {
    const item = document.createElement("li"); item.className = "doc-item";
    const select = document.createElement("button"); select.type = "button";
    select.className = "doc-select" + (activeId === doc.id ? " current" : "");
    const title = document.createElement("strong"); title.textContent = doc.filename;
    const meta = document.createElement("span"); meta.textContent = doc.chunk_count + " sections";
    select.append(title, meta); select.addEventListener("click", () => chooseDocument(doc.id));
    const remove = document.createElement("button"); remove.type = "button"; remove.className = "delete-doc";
    remove.textContent = "×"; remove.setAttribute("aria-label", "Delete " + doc.filename);
    remove.addEventListener("click", async () => {
      if (!confirm("Delete " + doc.filename + " and its chat history?")) return;
      try { await api("/api/documents/" + encodeURIComponent(doc.id), { method: "DELETE" }); activeId = activeId === doc.id ? null : activeId; await loadDocuments(); }
      catch (error) { $("uploadError").textContent = error.message; }
    });
    item.append(select, remove); list.append(item);
  });
}
async function loadDocuments() {
  const data = await api("/api/documents"); documents = data.documents || []; renderDocuments();
  if (!documents.length) {
    activeId = null; $("selectedName").textContent = "Upload a document to begin.";
    $("messages").textContent = "Once indexed, ask for summaries, explanations, findings or important dates.";
    $("question").disabled = true; $("askButton").disabled = true; return;
  }
  if (!documents.some((doc) => doc.id === activeId)) activeId = documents[0].id;
  await chooseDocument(activeId);
}
function renderMessages(items) {
  const root = $("messages"); root.replaceChildren();
  if (!items.length) { const empty = document.createElement("p"); empty.className = "muted empty"; empty.textContent = "Document ready. Ask a question to get started."; root.append(empty); return; }
  items.forEach((item) => {
    const question = document.createElement("article"); question.className = "bubble question-bubble";
    const qlabel = document.createElement("small"); qlabel.textContent = "YOU";
    const qtext = document.createElement("p"); qtext.textContent = item.question;
    question.append(qlabel, qtext); root.append(question);
    const answer = document.createElement("article"); answer.className = "bubble answer-bubble";
    const alabel = document.createElement("small"); alabel.textContent = "DISTILL AI";
    const atext = document.createElement("p"); atext.className = "answer-text"; atext.textContent = item.answer;
    answer.append(alabel, atext);
    if (item.citations && item.citations.length) {
      const heading = document.createElement("small"); heading.className = "sources-label"; heading.textContent = "SOURCES"; answer.append(heading);
      const tags = document.createElement("div"); tags.className = "source-tags";
      item.citations.forEach((source) => { const tag = document.createElement("span"); tag.textContent = source.source_id + " · " + source.filename + " · p. " + source.page; tags.append(tag); });
      answer.append(tags);
    }
    root.append(answer);
  });
  root.scrollTop = root.scrollHeight;
}
async function chooseDocument(id) {
  const document = documents.find((doc) => doc.id === id); if (!document) return;
  activeId = id; renderDocuments(); $("selectedName").textContent = document.filename;
  $("question").disabled = false; $("askButton").disabled = false; $("chatError").textContent = "";
  const data = await api("/api/documents/" + encodeURIComponent(id) + "/messages"); renderMessages(data.messages || []);
}
$("uploadFile").addEventListener("change", (event) => {
  selectedFile = event.target.files[0] || null; $("filename").textContent = selectedFile ? selectedFile.name : "Choose a document to index";
  $("uploadError").textContent = "";
});
$("uploadDrop").addEventListener("dragover", (event) => { event.preventDefault(); $("uploadDrop").classList.add("over"); });
$("uploadDrop").addEventListener("dragleave", () => $("uploadDrop").classList.remove("over"));
$("uploadDrop").addEventListener("drop", (event) => { event.preventDefault(); $("uploadDrop").classList.remove("over"); if (event.dataTransfer.files[0]) { selectedFile = event.dataTransfer.files[0]; $("filename").textContent = selectedFile.name; } });
$("uploadButton").addEventListener("click", async () => {
  if (!selectedFile) { $("uploadError").textContent = "Choose a file first."; return; }
  const form = new FormData(); form.append("file", selectedFile);
  $("uploadButton").disabled = true; $("uploadButton").textContent = "Indexing…"; $("uploadError").textContent = "";
  try {
    const data = await api("/api/documents", { method: "POST", body: form });
    selectedFile = null; $("uploadFile").value = ""; $("filename").textContent = "Choose a document to index";
    await loadDocuments(); if (data.document) await chooseDocument(data.document.id);
  } catch (error) { $("uploadError").textContent = error.message; }
  finally { $("uploadButton").disabled = false; $("uploadButton").textContent = "Upload & index document"; }
});
$("askForm").addEventListener("submit", async (event) => {
  event.preventDefault(); const question = $("question").value.trim(); if (!question || !activeId) return;
  const id = activeId; $("askButton").disabled = true; $("askButton").textContent = "Thinking…"; $("chatError").textContent = "";
  try {
    await api("/api/documents/" + encodeURIComponent(id) + "/chat", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question })
    });
    $("question").value = ""; if (activeId === id) await chooseDocument(id);
  } catch (error) { $("chatError").textContent = error.message; }
  finally { $("askButton").disabled = !activeId; $("askButton").textContent = "Ask document ↗"; }
});
(async function start() {
  try {
    const data = await api("/api/auth/me");
    if (!data.user) { clearAuthState(); return; }
    signedIn = true; $("account").textContent = "Signed in as " + data.user.name;
    $("uploadButton").disabled = false; await loadDocuments();
  } catch { clearAuthState(); }
})();
