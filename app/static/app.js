(function () {
  "use strict";
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const main = $("#main"), body = document.body;

  // The code speaks English. The page brings along the texts of its own language, if that is another one
  const TEXTS = JSON.parse(($("#texts") || {}).textContent || "{}");
  const tx = (key, gaps) => (TEXTS[key] || key).replace(/\{(\w+)\}/g, (all, name) => (gaps && name in gaps ? gaps[name] : all));
  const num = (text) => (document.documentElement.lang === "pl" ? text.replace(".", ",") : text);

  function cookie(name) {
    const m = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
    return m ? decodeURIComponent(m[1]) : "";
  }
  function remember(name, value) { document.cookie = name + "=" + value + "; path=/; max-age=31536000; samesite=lax"; }
  function toast(msg, bad) {
    const t = $("#toast");
    t.textContent = msg;
    t.classList.toggle("bad", !!bad);
    t.classList.add("show");
    clearTimeout(t._h);
    t._h = setTimeout(() => t.classList.remove("show"), bad ? 6000 : 3500);
  }
  async function api(path, data) {
    const r = await fetch(path, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": cookie("subarr_csrf") },
      body: JSON.stringify(data || {}),
    });
    let j = {};
    try { j = await r.json(); } catch (e) { /* empty */ }
    if (!r.ok) throw new Error(j.error || (j.errors ? tx("Fix these fields: {fields}", { fields: j.errors.map(fieldName).join(", ") }) : tx("It didn't work (error {n})", { n: r.status })));
    return j;
  }
  function fieldName(k) { const l = $('label[for="s-' + k + '"]'); return l ? l.textContent : k; }
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }

  // ---------------------------------------------------------- "are you sure?" in our own window: resolves to true or false
  // label null: nothing to decide, it only says something
  const BANG = "M12 8v5M12 16.5h.01M12 3a9 9 0 100 18 9 9 0 000-18", BIN = "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5";
  function ask(text, label, danger, more) {
    return new Promise((done) => {
      const tells = label === null, cut = text.search(tells ? /\.(\s|$)/ : /\?(\s|$)/) + 1, d = el("dialog", "dlg" + (danger ? " danger" : ""));
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), path = document.createElementNS(svg.namespaceURI, "path");
      svg.setAttribute("class", "i"); svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true");
      path.setAttribute("d", danger ? BIN : BANG); svg.append(path);
      const mark = el("span", "mark"), h = el("h2", "", cut ? text.slice(0, cut) : text), rest = cut ? text.slice(cut).trim() : "";
      const no = el("button", "btn", tells ? tx("Close") : tx("Cancel")), yes = el("button", "btn pri", label || "OK"), acts = el("div", "acts");
      mark.append(svg); h.id = "dlg-h"; no.type = yes.type = "button";
      d.setAttribute("role", "alertdialog"); d.setAttribute("aria-labelledby", "dlg-h");
      acts.append(no, ...(tells ? [] : [yes])); d.append(mark, h);
      if (rest) { const p = el("p", "", rest); p.id = "dlg-p"; d.setAttribute("aria-describedby", "dlg-p"); d.append(p); }
      if (more) { d.classList.add("wide"); d.append(more); }
      d.append(acts);
      let sure = false;
      no.addEventListener("click", () => d.close());
      yes.addEventListener("click", () => { sure = true; d.close(); });
      d.addEventListener("click", (e) => {        // beside the window
        const r = d.getBoundingClientRect();
        if (e.target === d && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) d.close();
      });
      d.addEventListener("close", () => { done(sure); setTimeout(() => d.remove(), 400); });
      body.append(d);
      d.showModal();
      (danger || tells ? no : yes).focus();
    });
  }
  // undoing: from which version to which
  async function askBack(id) {
    const r = await fetch("/api/changes/" + id + "/back", { credentials: "same-origin" }), b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(b.error || tx("It didn't work (error {n})", { n: r.status }));
    const time = (t) => { const c = Math.round(t * 100); return Math.floor(c / 6000) + ":" + String(Math.floor(c / 100) % 60).padStart(2, "0") + num(".") + String(c % 100).padStart(2, "0"); };
    const side = (head, v, i) => {
      const box = el("div", "ver" + (i ? " then" : "")), all = b.lines.map((x) => x[i]).filter(Boolean);
      box.append(el("small", "", head), el("b", "", v.title));
      if (v.note) box.append(el("span", "", v.note));
      if (v.when) box.append(el("small", "", v.when));
      if (all.length) { const q = el("div", "quote"); all.forEach((x) => { const p = el("p"); p.append(el("span", "mono", time(x[0])), " " + x[2]); q.append(p); }); box.append(q); }
      return box;
    };
    const vs = el("div", "versus"), arrow = el("span", "arrow", "→");
    arrow.setAttribute("aria-hidden", "true");
    vs.append(side(tx("Now"), b.now, 0), arrow, side(tx("Comes back"), b.then, 1));
    return ask((b.again ? tx("Bring back the undone version of the subtitles?") : tx("Go back to the previous version of the subtitles?")) +
      (b.conflict ? " " + tx("Someone has changed this file outside Napisync.") : "") + " " +
      tx("The current version stays in the backup, so you can reverse this."), b.again ? tx("Bring back") : tx("Go back to it"), false, vs);
  }
  const labelOf = (b) => b.dataset.ok || Array.from(b.childNodes).filter((n) => n.nodeType === 3).map((n) => n.data).join(" ").trim();

  // ---------------------------------------------------------- the entrance plays once, not after every refresh
  setTimeout(() => main && main.classList.remove("enter"), 900);

  // ---------------------------------------------------------- menu
  const mb = $("#menu-btn"), phone = window.matchMedia("(max-width:760px)");
  function openMenu(on) { body.classList.toggle("open", on); if (mb) mb.setAttribute("aria-expanded", on); }
  function toggleMenu() {
    if (phone.matches) return openMenu(!body.classList.contains("open"));
    remember("napisync_nomenu", body.classList.toggle("nomenu") ? "1" : "0");
  }
  if (mb) mb.addEventListener("click", toggleMenu);
  if ($("#scrim")) $("#scrim").addEventListener("click", () => openMenu(false));
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || $("dialog[open]")) return;
    openMenu(false);
    $$("details.tbmenu[open]").forEach((d) => { d.open = false; $("summary", d).focus(); });
  });

  // ---------------------------------------------------------- the cover grows into the title's page
  document.addEventListener("click", (e) => {
    const a = e.target.closest("a.pc");
    if (!a || body.classList.contains("selecting") || e.ctrlKey || e.metaKey) return;
    $$(".pc .art").forEach((x) => { x.style.viewTransitionName = ""; });
    $(".art", a).style.viewTransitionName = "cover";
  });

  // ---------------------------------------------------------- buttons with data-post / bulk actions
  document.addEventListener("click", async (e) => {
    if (e.target.closest(".dlg")) return;
    if (e.target.closest("[data-menu]")) return toggleMenu();
    $$("details.tbmenu[open]").forEach((d) => { if (!d.contains(e.target)) d.open = false; });
    const sm = e.target.closest("[data-select-mode]");
    if (sm) {
      const on = body.classList.toggle("selecting");
      selLabel(sm);
      if (!on) mark(false);
      selUpdate();
      return;
    }
    if (e.target.closest("[data-select-all],[data-select-none]")) {
      mark(!!e.target.closest("[data-select-all]"));
      selUpdate();
      return;
    }
    if (body.classList.contains("selecting")) {
      const pc = e.target.closest("a.pc");
      if (pc) {
        const cb = $(".sel", pc);
        if (e.target !== cb) { e.preventDefault(); cb.checked = !cb.checked; }
        selUpdate();
        return;
      }
    }
    const go = e.target.closest("a[data-clips]");
    if (go && !e.ctrlKey && !e.metaKey) {      // "Review": the click also orders the clips, the page then waits for them
      e.preventDefault();
      const d = JSON.parse(go.dataset.clips);
      try {
        const r = await (await fetch("/api/clips/" + d.app + "/" + d.file_id + "?change=" + (d.change || 0), { credentials: "same-origin" })).json();
        if (!r.ready && !r.working) await api("/api/clips", d);
      } catch (err) { /* the page has its own button */ }
      location.href = go.href;
      return;
    }
    const b = e.target.closest("[data-post],[data-bulk]");
    if (!b) return;
    e.preventDefault();
    let question = b.dataset.confirm;
    if (b.dataset.ask) {      // what the question should say, or why there's nothing to ask; no answer: the usual one
      b.disabled = true;
      let known = {};
      try { known = await (await fetch(b.dataset.ask, { credentials: "same-origin", signal: AbortSignal.timeout(12000) })).json(); } catch (err) { /* the usual one */ }
      b.disabled = false;
      if (known.missing) { await ask(known.missing, null); return; }
      question = known.confirm || question;
    }
    if (question && !(await ask(question, labelOf(b), "danger" in b.dataset))) return;
    if (b.dataset.back) {
      try { if (!(await askBack(b.dataset.back))) return; } catch (err) { toast(err.message, true); return; }
    }
    let path = b.dataset.post, data = {};
    if (b.dataset.bulk) {
      path = b.dataset.bulk;
      data = { app: $("#selbar").dataset.app, ids: $$(".sel:checked").map((c) => +c.value) };
      if (!data.ids.length) { toast(tx("Select something first"), true); return; }
      if (b.dataset.extra) Object.assign(data, JSON.parse(b.dataset.extra));
    } else if (b.dataset.body) data = JSON.parse(b.dataset.body);
    if ("fields" in b.dataset) $$("select", b.closest("[data-picks]")).forEach((s) => { data[s.name] = +s.value; });
    b.disabled = true;
    try {
      const j = await api(path, data);
      toast(j.said ? j.said : j.queued != null ? (j.queued ? tx("Added to the queue: {n}", { n: j.queued }) : tx("There was nothing to do")) + (j.left ? ". " + tx("To look at one by one: {n}", { n: j.left }) : "") : j.deleted != null ? tx("Removed: {n}", { n: j.deleted }) : j.moved ? tx("Goes first, jobs moved: {n}", { n: j.moved }) : b.dataset.done || tx("Done"));
      if (b.dataset.then) { setTimeout(() => { location.href = b.dataset.then; }, 700); return; }
      const d = b.closest("details.tbmenu"); if (d) d.open = false;
      if (b.dataset.bulk) { body.classList.remove("selecting"); mark(false); selUpdate(); }
      setTimeout(() => (form ? location.reload() : refresh()), 400);
    } catch (err) { toast(err.message, true); }
    b.disabled = false;
  });

  // ---------------------------------------------------------- small differences: the slider chooses what's on the list
  let tolerated = 0;
  function tolerate(most) {
    if (!most || !$("#tol-at")) return;
    tolerated = $("#tol-at").value = most;
    const rows = $$("article.ep"), fits = (r) => "gap" in r.dataset && +r.dataset.gap <= most + 1e-6;
    rows.forEach((r) => { r.hidden = !fits(r); r.classList.remove("top"); });
    const shown = rows.filter(fits);
    if (shown.length) shown[0].classList.add("top");        // no line above the first one
    $("#rows").hidden = !shown.length;
    $("#tol-none").hidden = !!shown.length;
    $("#tol-said").textContent = num(most.toFixed(2)) + " s";
    $("#tol-n").textContent = shown.length;
    $("#tol-ok").dataset.body = JSON.stringify({ limit: most, tab: $("#tol").dataset.tab });
    $("#tol-ok").disabled = !shown.length;
  }
  document.addEventListener("input", (e) => { if (e.target.id === "tol-at") tolerate(+e.target.value); });

  function selLabel(sm) {
    const on = body.classList.contains("selecting");
    sm.setAttribute("aria-pressed", on);
    sm.textContent = on ? tx("Done selecting") : tx("Select");
  }
  function mark(on) { $$(".sel").forEach((c) => { c.checked = on; }); if ($("#selall")) $("#selall").checked = on; }
  function selUpdate() {
    const n = $$(".sel:checked").length, bar = $("#selbar");
    if (bar) { bar.classList.toggle("show", n > 0); $("#selcount").textContent = n; fixMenu(); }
    $$(".sel-s").forEach((s) => {      // a season: all, none or some of its episodes
      const eps = $$(".sel", s.closest("details")), on = eps.filter((c) => c.checked).length;
      s.checked = on > 0 && on === eps.length;
      s.indeterminate = on > 0 && on < eps.length;
    });
  }
  function fixMenu() {      // "Fix" asks which language only when the selected titles have certain ones in more than one
    const menu = $("[data-fix-menu]"), of = {};
    if (!menu) return;
    $$(".sel:checked[data-sure]").forEach((c) => Object.entries(JSON.parse(c.dataset.sure)).forEach(([k, n]) => { of[k] = (of[k] || 0) + n; }));
    menu.hidden = Object.keys(of).length < 3;       // "all" and two languages
    $("[data-fix-all]").hidden = !menu.hidden;
    if (menu.hidden) menu.open = false;
    $$("[data-sure]", menu).forEach((b) => { b.hidden = !of[b.dataset.sure]; $("small", b).textContent = tx("Files: {n}", { n: of[b.dataset.sure] || 0 }); });
  }
  document.addEventListener("change", (e) => {
    if (e.target.id === "selall") mark(e.target.checked);
    if (e.target.matches(".sel-s")) $$(".sel", e.target.closest("details")).forEach((c) => { c.checked = e.target.checked; });
    if (e.target.matches("#selall,.sel,.sel-s")) selUpdate();
    if (e.target.matches("[data-auto] select")) e.target.form.requestSubmit();
  });
  $$("form[data-auto]").forEach((f) => f.addEventListener("submit", () => {      // short addresses
    $$("[name]", f).forEach((i) => { if (!i.value || (i.name === "show" && i.value === "all")) i.disabled = true; });
  }));

  // ---------------------------------------------------------- copy buttons (work on plain http too)
  async function copy(text) {
    try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); return true; } } catch (err) { /* the old way */ }
    const t = el("textarea"); t.value = text; t.style.position = "fixed"; t.style.opacity = "0";
    body.appendChild(t); t.select();
    let done = false;
    try { done = document.execCommand("copy"); } catch (err) { done = false; }
    t.remove();
    return done;
  }
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-copy],[data-copy-text]");
    if (!b) return;
    const from = b.dataset.copyText ? $(b.dataset.copyText) : b.dataset.copy ? $(b.dataset.copy) : $("input", b.parentElement);
    const done = await copy(b.dataset.copyText ? $$("p", from).map((p) => p.textContent).join("\n") : from.value);
    toast(done ? tx("Copied") : tx("Couldn't copy: select the text and press Ctrl+C"), !done);
  });

  // ---------------------------------------------------------- per-show word list
  document.addEventListener("click", async (e) => {
    const sw = e.target.closest("#save-words");
    if (!sw) return;
    try { const j = await api(sw.dataset.url, { words: $("#words").value }); toast(tx("Words saved: {n}", { n: j.count })); }
    catch (err) { toast(err.message, true); }
  });

  // ---------------------------------------------------------- settings
  const form = $("#settings");
  function collect() {
    const data = { notify_events: [], check_days: [], languages: [] };
    $$("input,select,textarea", form).forEach((i) => {
      if (!i.name || i.disabled) return;
      if (i.name === "notify_events") { if (i.checked) data.notify_events.push(i.value); return; }
      if (i.name === "check_days") { if (i.checked) data.check_days.push(+i.value); return; }
      if (i.name === "languages") { data.languages.push(i.value); return; }
      if (i.type === "checkbox") data[i.name] = i.checked;
      else if (i.type === "number") data[i.name] = i.value === "" ? null : Number(i.value);
      else data[i.name] = i.value;
    });
    return data;
  }
  if (form) {
    form.addEventListener("submit", (e) => { e.preventDefault(); $("#save-settings").click(); });
    let touched = false;
    form.addEventListener("input", (e) => { if (e.target.name) touched = true; });
    window.addEventListener("beforeunload", (e) => { if (touched) e.preventDefault(); });

    // one section at a time, or whatever matches the search
    const cards = $$("[data-sec]", form), find = $("#find"), pick = $("#pick");
    const known = $$("option", pick).map((o) => o.value);
    function show() {
      const q = find.value.trim().toLowerCase();
      const sec = known.includes(location.hash.slice(1)) ? location.hash.slice(1) : "look";
      let any = false;
      cards.forEach((c) => {
        const whole = q && $("h2", c).textContent.toLowerCase().includes(q);
        let hit = !q ? c.dataset.sec === sec : whole;
        $$(".f", c).forEach((f) => { const on = !q || whole || f.textContent.toLowerCase().includes(q); f.hidden = !on; if (q && on) hit = true; });
        if (q && !hit && $("#langs", c)) hit = c.textContent.toLowerCase().includes(q);
        c.hidden = !hit;
        any = any || hit;
      });
      $("#nothing").hidden = any;
      $$(".menu a", form).forEach((a) => { if (!q && a.hash === "#" + sec) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); });
      pick.value = sec;
    }
    find.addEventListener("input", show);
    pick.addEventListener("change", () => { find.value = ""; location.hash = pick.value; });
    $$(".menu a", form).forEach((a) => a.addEventListener("click", () => { find.value = ""; show(); }));
    window.addEventListener("hashchange", () => { show(); window.scrollTo(0, 0); });
    show();

    // looks: kept by this browser, at once
    $("#theme").addEventListener("change", (e) => {
      const v = e.target.value;
      if (v) document.documentElement.dataset.theme = v; else delete document.documentElement.dataset.theme;
      remember("napisync_theme", v);
    });
    $("#moves").addEventListener("change", (e) => { body.classList.toggle("still", !e.target.checked); remember("napisync_still", e.target.checked ? "0" : "1"); });

    // languages
    const langs = $("#langs"), add = $("#add-lang");
    function langsChanged() {
      const have = $$("input", langs).map((i) => i.value);
      $$("option", add).forEach((o) => { o.hidden = o.disabled = have.includes(o.value); });
      const first = $$("option", add).find((o) => !o.disabled);
      if (first && add.selectedOptions[0] && add.selectedOptions[0].disabled) add.value = first.value;
      $$("[data-del]", langs).forEach((b) => { b.disabled = have.length < 2; });
      $$("[data-up]", langs).forEach((b, i) => { b.disabled = i === 0; });
    }
    langs.addEventListener("click", (e) => {
      const row = e.target.closest(".set");
      if (e.target.closest("[data-del]")) row.remove();
      else if (e.target.closest("[data-up]") && row.previousElementSibling) { langs.insertBefore(row, row.previousElementSibling); $("[data-up]", row).focus(); }
      else return;
      touched = true;
      langsChanged();
    });
    $("#add").addEventListener("click", () => {
      const o = add.selectedOptions[0];
      if (!o || o.disabled) return;
      const row = langs.lastElementChild.cloneNode(true);
      row.dataset.lang = $("input", row).value = o.value;
      $("b", row).textContent = o.textContent;
      $("[data-del]", row).setAttribute("aria-label", tx("Remove: {x}", { x: o.textContent }));
      $("[data-up]", row).setAttribute("aria-label", tx("Move up: {x}", { x: o.textContent }));
      langs.appendChild(row);
      touched = true;
      langsChanged();
    });
    langsChanged();

    $("#save-settings").addEventListener("click", async () => {
      try { await api("/api/settings", { ...collect(), current: $("#cred-current").value }); touched = false; toast(tx("Saved. The change is in History.")); setTimeout(() => location.reload(), 700); }
      catch (err) { toast(err.message, true); }
    });
    $$("[data-test]").forEach((b) => b.addEventListener("click", async () => {
      const a = b.dataset.test, d = collect();
      try { const j = await api("/api/settings/test/" + a, { url: d[a + "_url"], api_key: d[a + "_api_key"], mappings: d.plex_path_mappings }); toast(tx("Connected: {name}", { name: a + " " + j.version })); }
      catch (err) { toast(err.message, true); }
    }));
    const rk = $("#regen-key");
    if (rk) rk.addEventListener("click", async () => {
      if (!(await ask(tx("Create a new API key? The old one stops working."), tx("Create")))) return;
      try { const j = await api("/api/settings/regenerate-key", { current: $("#cred-current").value }); $("#api-key").value = j.api_key; $("#copy-key").hidden = false; toast(tx("Copy the key now: you won't see it again")); }
      catch (err) { toast(err.message, true); }
    });
    const nh = $("#new-hook");
    nh.addEventListener("click", async () => {
      if (nh.dataset.again === "1" && !(await ask(tx("Create a new token? The old one stops working: it has to be replaced in Sonarr and Radarr."), tx("Create")))) return;
      try { const j = await api("/api/settings/webhook-token"); $("#hook-token").value = j.token; $("#hook-row").hidden = false; nh.dataset.again = "1"; toast(tx("Copy the token now: you won't see it again")); }
      catch (err) { toast(err.message, true); }
    });
    $("#test-notify").addEventListener("click", async () => {
      try { await api("/api/settings", collect()); touched = false; const j = await api("/api/settings/test-notify"); toast(j.ok ? tx("Sent") : tx("Couldn't send it: check the addresses"), !j.ok); }
      catch (err) { toast(err.message, true); }
    });
    $("#save-cred").addEventListener("click", async () => {
      try { await api("/api/settings/credentials", { username: $("#cred-user").value, password: $("#cred-pass").value, current: $("#cred-current").value }); toast(tx("Account changed")); $("#cred-pass").value = $("#cred-current").value = ""; }
      catch (err) { toast(err.message, true); }
    });
    $("#run-diag").addEventListener("click", async (e) => {
      const out = $("#diag"); out.textContent = tx("Checking… Loading the Whisper model for the first time can take a minute.");
      e.target.disabled = true;
      try {
        const j = await api("/api/diagnostics");
        out.textContent = "";
        j.checks.forEach((c) => {
          const row = el("div", "row"), t = el("div");
          row.appendChild(el("b", c.ok ? "g" : "r", c.ok ? "✓" : "✗"));
          t.appendChild(el("b", null, c.name)); t.appendChild(el("small", null, c.msg));
          row.appendChild(t); out.appendChild(row);
        });
      } catch (err) { out.textContent = err.message; } finally { e.target.disabled = false; }
    });

    const gb = (b) => num(b >= 1e9 ? (b / 1e9).toFixed(1) + " GB" : (b / 1e6).toFixed(b < 1e7 ? 1 : 0) + " MB");
    fetch("/api/backups").then((r) => r.json()).then((u) => {
      const v = u.videos, s = u.subtitles;
      $("#backup-usage").textContent = v.n || s.n ? tx("{size}. Subtitles: {n}, movies: {m}", { size: gb(v.bytes + s.bytes), n: s.n, m: v.n }) : tx("There are no backups");
    }).catch(() => { $("#backup-usage").textContent = tx("Couldn't count them"); });
  }

  // ---------------------------------------------------------- keep the view across refreshes
  // Which sections are open and how far down you were, per page, for this browser tab.
  const VIEW_KEY = "napisync:view:" + location.pathname + location.search;
  const sections = (r) => $$("details:not(.tbmenu)", r);
  const keyOf = (d, i) => d.dataset.key || "d" + i;
  function saveView() {
    try {
      const open = {};
      sections().forEach((d, i) => { open[keyOf(d, i)] = d.open; });
      sessionStorage.setItem(VIEW_KEY, JSON.stringify({ y: window.scrollY, open: open }));
    } catch (e) { /* storage off: nothing to remember */ }
  }
  function restoreView() {
    let v = null;
    try { v = JSON.parse(sessionStorage.getItem(VIEW_KEY) || "null"); } catch (e) { v = null; }
    if (!v) return;
    sections().forEach((d, i) => { const k = keyOf(d, i); if (v.open && k in v.open) d.open = v.open[k]; });
    const y = v.y || 0;
    window.scrollTo(0, y);
    requestAnimationFrame(() => window.scrollTo(0, y));   // again once images/fonts settle
    setTimeout(() => { if (Math.abs(window.scrollY - y) > 4) window.scrollTo(0, y); }, 250);
  }
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  if (!form && !location.hash) restoreView();      // a link into the manual leads to its own place
  let saveTimer = null;
  const saveSoon = () => { clearTimeout(saveTimer); saveTimer = setTimeout(saveView, 150); };
  window.addEventListener("scroll", saveSoon, { passive: true });
  document.addEventListener("toggle", (e) => {
    if (!e.target.classList.contains("tbmenu")) { saveSoon(); toggleLabels(); return; }
    const box = $("div", e.target);       // it hangs from the button's right edge: near the left edge of a phone it would stick out
    box.style.right = "";
    const left = e.target.open ? box.getBoundingClientRect().left : 8;
    if (left < 8) box.style.right = left - 8 + "px";
  }, true);
  window.addEventListener("pagehide", saveView);

  function toggleLabels() {
    $$("[data-toggle-all]").forEach((b) => {
      const ds = $$(b.dataset.toggleAll);
      b.textContent = ds.length && ds.every((d) => d.open) ? tx("Collapse all") : tx("Expand all");
    });
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-toggle-all]");
    if (!b) return;
    const ds = $$(b.dataset.toggleAll), open = !ds.every((d) => d.open);
    ds.forEach((d) => { d.open = open; });
    toggleLabels();
    saveView();
  });
  toggleLabels();

  // ---------------------------------------------------------- live status
  const live = $("#mode"), refreshable = /^\/(series|movies|queue|activity|history|item|tasks|offers)/.test(location.pathname);
  const onTasks = location.pathname.startsWith("/tasks");
  const of = onTasks ? "tasks" : (location.pathname.match(/^\/item\/(\w+\/\d+)/) || [])[1];
  let last = null, step = null, eta = {}, plan = [];
  const unfolded = {};      // which seasons in the plan you opened

  const awaiting = () => !!$("[data-awaits]", main);      // a page with nothing on it yet: it wants its answer
  // in the middle of something (choosing, typing, copying text): the next tick catches up
  const keeps = location.pathname.startsWith("/item/");      // there the selection outlives a refresh
  const box = (a) => (a && a.matches && a.matches(".sel,.sel-s") ? a : null);
  const occupied = () => (!keeps && body.classList.contains("selecting")) || (!awaiting() && String(window.getSelection() || "")) ||
    $(keeps ? "details.tbmenu[open], dialog[open]" : "input:checked.sel, details.tbmenu[open], dialog[open]") ||
    (document.activeElement && !(keeps && box(document.activeElement)) && document.activeElement.matches("input,select,textarea"));

  async function refresh() {
    const r = await fetch(location.href, { credentials: "same-origin" });
    if (!r.ok || r.redirected) return;
    const doc = new DOMParser().parseFromString(await r.text(), "text/html"), fresh = $("#main", doc);
    if (!fresh) return;
    if (refreshable) {
      const open = {}, y = window.scrollY, was = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.body : null;
      sections(main).forEach((d, i) => { open[keyOf(d, i)] = d.open; });
      const chosen = new Set($$(".sel:checked", main).map((c) => c.value)), at = box(document.activeElement), name = at && at.getAttribute("aria-label");
      main.innerHTML = fresh.innerHTML;
      if (keeps) {
        $$(".sel", main).forEach((c) => { c.checked = chosen.has(c.value); });
        $$("[data-select-mode]", main).forEach(selLabel);
        selUpdate();
      }
      sections(main).forEach((d, i) => { const k = keyOf(d, i); if (k in open) d.open = open[k]; });
      if (keeps && name) { const b = $$(".sel,.sel-s", main).find((x) => x.getAttribute("aria-label") === name); if (b) b.focus({ preventScroll: true }); }
      if (was) { const b = $$("[data-body]", main).find((x) => x.dataset.body === was); if (b) b.focus({ preventScroll: true }); }
      toggleLabels();
      tolerate(tolerated);
      progress(step);
      waits(eta);
      planned(plan);
      window.scrollTo(0, y);
    }
    $$("[data-live]").forEach((old) => { const n = $('[data-live="' + old.dataset.live + '"]', doc); if (n) old.innerHTML = n.innerHTML; });
  }

  function progress(p) {      // on the row being worked on, on Tasks, and where clips are awaited
    step = p;
    $$(".prog").forEach((e) => {
      const file = p ? p.app + "-" + p.file_id : "";
      const here = !!p && ("any" in e.dataset || (e.dataset.file === file && (!e.dataset.lang || e.dataset.lang === p.lang)));
      if (e.dataset.keep && !here) return;
      e.hidden = !here;
      const row = e.closest(".ln"), st = row && $(":scope > .st", row);
      if (st) st.hidden = here;
      if (!here) return;
      $(".ptext", e).textContent = p.text;
      const bar = $(".bar", e);
      bar.setAttribute("aria-valuemax", p.of || 1); bar.setAttribute("aria-valuenow", p.n || 0);
      bar.firstElementChild.style.width = (p.of ? Math.round(100 * p.n / p.of) : 0) + "%";
    });
  }

  function waits(e) {      // how long until it's done: the queue, the title, its seasons and files
    eta = e || {};
    $$("[data-eta]").forEach((x) => {
      const text = eta[x.dataset.eta] || "";
      if (x.textContent !== text) x.textContent = text;
      x.hidden = !text;
    });
  }

  function firstButton(f, name) {      // "First": this title or season before the other big orders
    const b = el("button", "btn sm", tx("First"));
    b.type = "button";
    b.title = tx("Do this before the other big orders");
    b.setAttribute("aria-label", tx("First") + ": " + name);
    b.dataset.post = "/api/tasks/first";
    b.dataset.body = JSON.stringify(f.body);
    if (f.ask) b.dataset.confirm = f.ask;
    return b;
  }

  function planned(p) {      // the whole title, its seasons and episodes in one place
    plan = p || [];
    $$("[data-plan]").forEach((card) => {
      const box = card.lastElementChild, now = JSON.stringify(plan);
      card.hidden = !plan.length && !(eta.all && onTasks);
      if (box.dataset.is === now) return;
      box.dataset.is = now;
      const at = document.activeElement && box.contains(document.activeElement) ? document.activeElement : null;
      const focus = at && at.parentElement.dataset.key, pressed = at && at.dataset.body;
      box.replaceChildren(...plan.map((t) => {
        const whole = el("div", "plan"), head = el("p");
        const name = onTasks ? el("a", null, t.name) : el("b", null, t.name);
        if (onTasks) name.href = t.url;
        head.append(name, el("span", "eta", t.text));
        if (t.first) head.append(firstButton(t.first, t.name));
        whole.append(head);
        t.seasons.forEach((s) => {
          const d = el("details"), sum = el("summary");
          d.dataset.key = "plan-" + s.key;
          d.open = !!unfolded[s.key];
          d.addEventListener("toggle", () => { unfolded[s.key] = d.open; });
          sum.append(el("b", null, s.name), el("span", "eta", s.text));
          d.append(sum);
          const ul = el("ul");
          s.files.forEach((f) => { const li = el("li", f.now ? "now-on" : null); li.append(el("b", null, f.name), el("span", "eta", f.text)); ul.append(li); });
          if (s.more) ul.append(el("li", "mut", tx("And {n} more.", { n: s.more })));
          d.append(ul);
          const row = el("div", "season");
          row.append(d);
          if (s.first) row.append(firstButton(s.first, t.name + ", " + s.name));
          whole.append(row);
        });
        return whole;
      }));
      if (pressed) { const b = $$("[data-body]", box).find((x) => x.dataset.body === pressed); if (b) b.focus({ preventScroll: true }); }
      if (focus) { const d = $$("details", box).find((x) => x.dataset.key === focus); if (d) d.firstElementChild.focus({ preventScroll: true }); }
    });
  }

  async function tick() {
    let wait = 4000;
    try {
      const r = await fetch("/api/status" + (of ? "?item=" + of : ""), { credentials: "same-origin" });
      if (r.ok) {
        const st = await r.json();
        $("#now").textContent = st.now;
        progress(st.progress);
        waits(st.eta);
        planned(st.plan);
        if (st.busy) wait = 1500;
        const key = [st.activity, st.results, st.current, st.queued, st.paused, st.dry_run].join("|");
        const small = [st.activity, st.results].concat(onTasks || awaiting() ? [st.current, st.queued, st.paused] : []).join("|");
        if (last && last.key !== key && !occupied()) {
          if (last.small !== small || !refreshable) await refresh();
          else $$("[data-live=menu],[data-live=tabs]").forEach((m) => {      // only the number of tasks changed
            const a = $('a[href="/tasks"]', m), n = st.queued + (st.busy ? 1 : 0);
            let em = $("em", a);
            if (n && !em) em = a.appendChild(el("em"));
            if (em) { em.textContent = n || ""; }
          });
          last = { key, small };
        } else if (!last) last = { key, small };
      }
    } catch (e) { /* next time */ }
    setTimeout(tick, document.hidden ? 15000 : wait);
  }
  if (live) tick();

  window.Napisync = { api, toast, tx, num };
})();
