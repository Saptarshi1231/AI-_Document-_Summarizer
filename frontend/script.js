const $ = (id) => document.getElementById(id);
const MIN_WORDS = 40;
let user = null, chosenFile = null, lastSummary = "", lastName = "summary", authMode = "login";

async function api(path, opts = {}) {
  let res;
  try { res = await fetch(path, { credentials: "same-origin", ...opts }); }
  catch { throw new Error("Could not reach the server. Try again."); }
  let data = null;
  try { data = await res.json(); } catch {}
  if (!res.ok) {
    const d = data && data.detail;
    throw new Error(Array.isArray(d) ? d[0].msg.replace(/^Value error, /, "") : d || "Request failed.");
  }
  return data;
}

const words = (s) => s.trim().split(/\s+/).filter(Boolean).length;
function show(which) {
  $("empty").hidden = which !== "empty";
  $("loading").hidden = which !== "loading";
  $("result").hidden = which !== "result";
}

/* ---------- summarizing ---------- */
$("text").addEventListener("input", () => {
  $("count").textContent = `${words($("text").value)} words`;
  $("err").textContent = "";
});
function setFile(f) {
  chosenFile = f;
  $("dropText").textContent = f ? f.name : "Drop a file here or choose one";
  $("err").textContent = "";
}
$("file").addEventListener("change", (e) => setFile(e.target.files[0] || null));
const drop = $("drop");
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => { if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]); });

$("clear").addEventListener("click", () => {
  setFile(null); $("file").value = ""; $("text").value = "";
  $("text").dispatchEvent(new Event("input"));
  show("empty");
});

$("go").addEventListener("click", async () => {
  const text = $("text").value.trim();
  if (!chosenFile && words(text) < MIN_WORDS) {
    $("err").textContent = `Add a file or at least ${MIN_WORDS} words of text.`;
    return;
  }
  const form = new FormData();
  if (chosenFile) form.append("file", chosenFile); else form.append("text", text);
  form.append("length", document.querySelector('input[name="length"]:checked').value);
  $("go").disabled = true;
  show("loading");
  try {
    const d = await api("/api/summarize", { method: "POST", body: form });
    render(d);
    if (d.saved) loadHistory();
  } catch (e) {
    show("empty");
    $("err").textContent = e.message;
  } finally {
    $("go").disabled = false;
  }
});

function render(d) {
  lastSummary = d.summary;
  lastName = (d.source || "summary").replace(/\.[^.]+$/, "").replace(/\s+/g, "_");
  $("sOrig").textContent = `${d.stats.original_words} words`;
  $("sSum").textContent = `${d.stats.summary_words} words`;
  $("sCut").textContent = `${d.stats.reduction_pct}%`;
  $("sTime").textContent = `${d.stats.seconds}s`;
  const box = $("summary"); box.replaceChildren();
  d.sentences.forEach((s) => { const p = document.createElement("p"); p.textContent = s; box.append(p); });
  const kw = $("keywords"); kw.replaceChildren();
  d.keywords.forEach((k) => { const c = document.createElement("span"); c.textContent = k; kw.append(c); });
  $("guestNote").hidden = !!user;
  show("result");
}

$("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(lastSummary);
    $("copy").textContent = "Copied";
    setTimeout(() => ($("copy").textContent = "Copy summary"), 1500);
  } catch { $("copy").textContent = "Copy failed"; }
});
$("download").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([lastSummary], { type: "text/plain" }));
  const a = document.createElement("a");
  a.href = url; a.download = `${lastName}_summary.txt`; a.click();
  URL.revokeObjectURL(url);
});

/* ---------- accounts ---------- */
function setUser(u) {
  user = u;
  $("guest").hidden = !!u;
  $("member").hidden = !u;
  $("who").textContent = u ? u.name : "";
  $("historyBox").hidden = !u;
  $("guestNote").hidden = !!u;
  if (u) loadHistory(); else $("historyList").replaceChildren();
}

function openAuth(mode) {
  authMode = mode;
  const signup = mode === "signup";
  $("authTitle").textContent = signup ? "Create account" : "Log in";
  $("authGo").textContent = signup ? "Sign up" : "Log in";
  $("nameRow").hidden = !signup;
  $("aPass").autocomplete = signup ? "new-password" : "current-password";
  $("switchText").textContent = signup ? "Already have an account?" : "No account yet?";
  $("authSwitch").textContent = signup ? "Log in" : "Sign up";
  $("authErr").textContent = "";
  $("authDlg").showModal();
  (signup ? $("aName") : $("aEmail")).focus();
}
$("openLogin").addEventListener("click", () => openAuth("login"));
$("openSignup").addEventListener("click", () => openAuth("signup"));
$("authSwitch").addEventListener("click", () => openAuth(authMode === "login" ? "signup" : "login"));
$("authCancel").addEventListener("click", () => $("authDlg").close());

$("authForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = { email: $("aEmail").value, password: $("aPass").value };
  if (authMode === "signup") body.name = $("aName").value;
  $("authGo").disabled = true;
  $("authErr").textContent = "";
  try {
    const d = await api(`/api/auth/${authMode}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    $("authForm").reset();
    $("authDlg").close();
    setUser(d.user);
  } catch (err) {
    $("authErr").textContent = err.message;
  } finally {
    $("authGo").disabled = false;
  }
});

$("logout").addEventListener("click", async () => {
  try { await api("/api/auth/logout", { method: "POST" }); } catch {}
  setUser(null);
});

/* ---------- history ---------- */
async function loadHistory() {
  try {
    const { items } = await api("/api/history");
    const ul = $("historyList"); ul.replaceChildren();
    $("histEmpty").hidden = items.length > 0;
    $("clearHistory").hidden = items.length === 0;
    items.forEach((it) => {
      const li = document.createElement("li");
      const open = document.createElement("button");
      open.type = "button"; open.className = "hitem";
      const t = document.createElement("span"); t.className = "htitle"; t.textContent = it.source;
      const m = document.createElement("span"); m.className = "hmeta";
      m.textContent = `${new Date(it.created_at * 1000).toLocaleString()} · ${it.length} · ${it.stats.original_words} → ${it.stats.summary_words} words`;
      const p = document.createElement("span"); p.className = "hprev"; p.textContent = it.preview + "…";
      open.append(t, m, p);
      open.addEventListener("click", async () => {
        try { render(await api(`/api/history/${it.id}`)); window.scrollTo({ top: 0, behavior: "smooth" }); }
        catch (e) { $("err").textContent = e.message; }
      });
      const del = document.createElement("button");
      del.type = "button"; del.className = "hdel"; del.textContent = "Delete";
      del.setAttribute("aria-label", `Delete summary of ${it.source}`);
      del.addEventListener("click", async () => {
        try { await api(`/api/history/${it.id}`, { method: "DELETE" }); loadHistory(); } catch (e) { $("err").textContent = e.message; }
      });
      li.append(open, del);
      ul.append(li);
    });
  } catch (e) {
    if (/log in/i.test(e.message)) setUser(null);
  }
}
$("clearHistory").addEventListener("click", async () => {
  if (!confirm("Delete all saved summaries?")) return;
  try { await api("/api/history", { method: "DELETE" }); loadHistory(); } catch (e) { $("err").textContent = e.message; }
});

/* ---------- start ---------- */
api("/api/auth/me").then((d) => setUser(d.user)).catch(() => setUser(null));
