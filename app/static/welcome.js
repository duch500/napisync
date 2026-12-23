// The first steps after installing: each page saves its own few settings and goes on to the next one.
(function () {
  "use strict";
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const { api, tx } = window.Napisync;
  const form = $("#welcome"), next = $("#next"), problem = $("#problem");
  if (!next) return;
  const say = (text) => { problem.textContent = text; problem.hidden = !text; };

  function collect() {
    const data = {};
    $$("input,select,textarea", form).forEach((i) => { if (i.name && !i.disabled) data[i.name] = i.value.trim(); });
    return data;
  }

  // Sonarr and Radarr: only an address that answers is saved
  async function connect() {
    let good = 0, bad = 0;
    for (const p of $$(".result", form)) {
      const app = p.dataset.app, url = $("#s-" + app + "_url").value.trim(), key = $("#s-" + app + "_api_key").value.trim();
      p.className = "result"; p.textContent = "";
      if (!url && !key) continue;
      try {
        const j = await api("/api/settings/test/" + app, { url: url, api_key: key });
        p.textContent = tx("Connected: {name}", { name: app + " " + j.version }); p.classList.add("g"); good++;
      } catch (err) { p.textContent = err.message; p.classList.add("r"); bad++; }
    }
    if (bad) throw new Error(tx("Correct the connection marked in red, or leave its fields empty."));
    if (!good) throw new Error(tx("Enter the address and the API key of Sonarr or Radarr."));
  }

  const box = $("#folders");
  async function folders() {
    box.textContent = tx("Checking…");
    try {
      const j = await api("/api/welcome/folders", collect());
      box.textContent = "";
      j.folders.forEach((f) => {
        const p = document.createElement("p"), b = document.createElement("b"), s = document.createElement("span");
        b.textContent = f.path + (f.local !== f.path ? " → " + f.local : "");
        s.textContent = f.text; s.className = f.ok ? "g" : "r";
        p.append(b, document.createElement("br"), s);
        box.appendChild(p);
      });
    } catch (err) { box.textContent = err.message; }
  }
  if (box) { folders(); $("#again").addEventListener("click", folders); }

  const zone = $("#s-time_zone");
  if (zone && !zone.value) {        // suggest the zone of this browser
    const here = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (here !== zone.options[0].textContent.replace(/^.*\((.*)\)$/, "$1") && $$("option", zone).some((o) => o.value === here)) zone.value = here;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    say(""); next.disabled = true;
    try {
      if (form.dataset.step === "connect") await connect();
      await api("/api/settings", collect());
      location.href = form.dataset.next;
    } catch (err) { say(err.message); next.disabled = false; }
  });
})();
