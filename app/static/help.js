// The manual: opening what a link leads to, searching, and the small "?" next to a setting, which shows its description in a window.
(function () {
  "use strict";
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const { tx } = window.Napisync;
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }

  // ---------------------------------------------------------- the page itself
  const find = $("#hfind");
  if (find) {
    const manual = $("#manual"), found = $("#hfound"), list = $("ol", found), count = $("#hcount");
    const go = () => {
      const at = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1)));
      if (!at) return;
      if (at.matches("details")) at.open = true;
      else if (!at.hasAttribute("tabindex")) at.tabIndex = -1;      // a heading can take the focus only this way
      at.scrollIntoView();
      ($("summary", at) || at).focus({ preventScroll: true });
    };
    const plain = (s) => s.toLowerCase().replace(/\u0142/g, "l").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\s+/g, " ");
    // what can be found: every button and setting, and every part of a chapter between two headings
    const all = [];
    $$("section", manual).forEach((sec) => {
      const h2 = $("h2", sec);
      let part = null;
      Array.from(sec.children).forEach((e, i) => {
        if (e.matches("details")) { all.push({ at: e, title: $("summary", e).textContent, text: e.textContent, of: h2.textContent }); return; }
        if (e.matches("h2,h3")) {
          if (!e.id) e.id = h2.id + "-" + i;
          part = { at: e, title: e.textContent, text: "", of: e === h2 ? "" : h2.textContent };
          all.push(part);
        }
        if (part && !e.matches(".up")) part.text += " " + e.textContent;
      });
    });
    all.forEach((x) => { x.name = plain(x.title); x.all = plain(x.text); });

    function search() {
      const words = plain(find.value).split(" ").filter(Boolean), on = words.length > 0;
      manual.hidden = on; found.hidden = !on;
      if (!on) return;
      const has = (s) => words.every((w) => s.includes(w));
      const inName = all.filter((x) => has(x.name)), rest = all.filter((x) => !has(x.name) && has(x.all));
      const hits = inName.sort((a, b) => a.name.length - b.name.length).concat(rest);
      count.textContent = hits.length ? tx("Found: {n}", { n: hits.length }) : tx("Nothing found. Try another word, or only its beginning.");
      list.replaceChildren(...hits.map((x) => {
        const li = el("li"), a = el("a", null, x.title);
        a.href = "#" + x.at.id;
        li.append(a);
        if (x.of) li.append(el("small", null, x.of));
        return li;
      }));
    }
    find.addEventListener("input", search);
    find.addEventListener("keydown", (e) => {
      const first = $("a", list);
      if (e.key === "Enter" && !found.hidden && first) { e.preventDefault(); first.click(); }
    });
    document.addEventListener("click", (e) => {
      const a = e.target.closest('a[href^="#"]');
      if (!a) return;
      if (find.value) { find.value = ""; search(); }
      if (a.hash === location.hash) { e.preventDefault(); go(); }      // the same address again changes nothing by itself
    });
    window.addEventListener("hashchange", go);
    search();
    go();
    window.addEventListener("load", () => setTimeout(go));      // the browser goes there by itself once more, and takes the focus away
  }

  // ---------------------------------------------------------- "?" next to a setting: here, so that nothing typed is lost
  let book = null;
  document.addEventListener("click", async (e) => {
    const q = e.target.closest("a.hlp");
    if (!q || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    try {
      if (!book) {
        const r = await fetch("/help", { credentials: "same-origin" });
        if (!r.ok || r.redirected) throw new Error();
        book = new DOMParser().parseFromString(await r.text(), "text/html");
      }
      const entry = book.getElementById(q.hash.slice(1)), d = el("dialog", "dlg wide told"), h = el("h2", null, $("summary", entry).textContent);
      const said = document.importNode($(".said", entry), true), acts = el("div", "acts"), more = el("a", "btn", tx("Open in the manual")), ok = el("button", "btn pri", tx("Close"));
      $$('a[href^="#"]', said).forEach((a) => { a.href = "/help" + a.getAttribute("href"); a.target = "_blank"; });
      more.href = "/help" + q.hash; more.target = "_blank";
      h.id = "told-h"; d.setAttribute("aria-labelledby", "told-h"); ok.type = "button";
      said.tabIndex = 0;       // so that the keyboard can scroll it
      acts.append(more, ok); d.append(h, said, acts);
      ok.addEventListener("click", () => d.close());
      d.addEventListener("click", (ev) => {        // beside the window
        const r = d.getBoundingClientRect();
        if (ev.target === d && (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom)) d.close();
      });
      d.addEventListener("close", () => { q.focus({ preventScroll: true }); setTimeout(() => d.remove(), 400); });
      document.body.append(d);
      d.showModal();
      ok.focus({ preventScroll: true });
      d.scrollTop = 0;
    } catch (err) { window.open(q.href, "_blank"); }
  });
})();
