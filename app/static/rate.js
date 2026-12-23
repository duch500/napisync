// The player on "Review" and "Before and after": a short clip, its lines drawn over it, and the same lines on a time axis.
(function () {
  "use strict";
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const { api, toast, tx, num } = window.Napisync;

  // ---------------------------------------------------------- waiting for the clips
  const box = $("#noclips");
  if (box) {
    const url = "/api/clips/" + box.dataset.app + "/" + box.dataset.file + "?change=" + (box.dataset.change || 0);
    const btn = $("#make"), again = !!$("#rate"), bar = $(".prog", box);
    let quiet = 0;
    const waiting = () => {
      btn.disabled = true;
      bar.dataset.keep = "1"; bar.hidden = false;
      if (!$(".ptext", bar).textContent) $(".ptext", bar).textContent = tx("They wait in the queue");
    };
    async function look() {
      const s = await (await fetch(url, { credentials: "same-origin" })).json();
      if (s.working) { quiet = 0; waiting(); } else if (s.ready) return location.reload();
      else if (++quiet > 2) {
        btn.disabled = false; bar.hidden = true;
        toast(tx("Couldn't make the clips. The reason is in Activity."), true);
        return;
      }
      setTimeout(() => look().catch(() => setTimeout(look, 4000)), 1500);
    }
    btn.addEventListener("click", async () => {
      const d = { app: box.dataset.app, file_id: +box.dataset.file };
      if (box.dataset.change) d.change = +box.dataset.change;
      try { await api("/api/clips", d); waiting(); setTimeout(look, 1000); } catch (err) { toast(err.message, true); }
    });
    if (!again) fetch(url, { credentials: "same-origin" }).then((r) => r.json()).then((s) => { if (s.working) { waiting(); look(); } });
  }

  const raw = $("#clipdata");
  if (!raw) return;
  const D = JSON.parse(raw.textContent), C = D.clip, times = C.times, len = C.length;
  const video = $("#video"), seek = $("#seek"), play = $("#play"), head = $("#hd");
  let n = 0, shift = [0, 0], part = "all", version = 1;

  const pn = (x, d) => (x > 0 ? "+" : x < 0 ? "−" : "") + num(Math.abs(x).toFixed(d == null ? 1 : d)) + " s";
  const t0 = times[0], t1 = times[times.length - 1];
  const move = (t) => (t1 > t0 ? shift[0] + (shift[1] - shift[0]) * (t - t0) / (t1 - t0) : shift[0]);

  function lines(track) {      // [[start, end, text]] within this clip, in seconds from its beginning
    const mine = track === 0;
    const all = (mine && C.both ? C.both[version] : C.subs[D.tracks[track]])[n] || [];
    return all.map(([a, b, text]) => mine ? [a + move(a) - times[n], b + move(b) - times[n], text] : [a - times[n], b - times[n], text]);
  }
  function blocks(el, list) {
    el.textContent = "";
    list.forEach(([a, b]) => {
      if (b <= 0 || a >= len) return;
      const i = document.createElement("i");
      i.style.left = 100 * Math.max(0, a) / len + "%";
      i.style.width = 100 * (Math.min(len, b) - Math.max(0, a)) / len + "%";
      el.appendChild(i);
    });
  }
  function tracks() {
    const speech = (C.speech || [])[n] || [];
    $("#t-speech").hidden = !speech.length;
    blocks($("#t-speech div"), speech.map(([a, b]) => [a - times[n], b - times[n]]));
    $$("[data-track]").forEach((e) => blocks(e, lines(+e.dataset.track)));
    captions();
  }
  function captions() {
    const at = video.currentTime;
    $$("[data-sub]").forEach((e) => {
      const text = lines(+e.dataset.sub).filter(([a, b]) => at >= a && at < b).map((x) => x[2]).join("\n");
      if (e.textContent !== text) e.textContent = text;
    });
    head.style.left = Math.min(100, 100 * at / len) + "%";
    if (document.activeElement !== seek || !video.paused) seek.value = at;
  }
  function frame() { captions(); if (!video.paused) requestAnimationFrame(frame); }
  const ICON = { play: "M7 4l13 8-13 8z", stop: "M7 5v14M17 5v14" };
  function label() {
    $("path", play).setAttribute("d", video.paused ? ICON.play : ICON.stop);
    $("span", play).textContent = video.paused ? tx("Play") : tx("Stop");
  }
  function toggle() {
    if (!video.paused) return video.pause();
    if (video.ended || video.currentTime > len - .2) video.currentTime = 0;
    video.play().catch(() => toast(tx("The browser couldn't play the clip"), true));
  }
  function clip(i, start) {
    n = i;
    video.src = C.url + n + "?v=" + C.made;
    $$("[data-clip]").forEach((b) => b.setAttribute("aria-pressed", +b.dataset.clip === n));
    tracks();
    label();
    if (start) video.play().catch(() => {});
  }

  play.addEventListener("click", toggle);
  video.addEventListener("click", toggle);
  video.addEventListener("play", () => { label(); requestAnimationFrame(frame); });
  ["pause", "ended"].forEach((e) => video.addEventListener(e, label));
  video.addEventListener("seeked", captions);
  video.addEventListener("error", () => toast(tx("Couldn't load the clip. Reload the page."), true));
  seek.max = len;
  seek.addEventListener("input", () => { video.currentTime = +seek.value; captions(); });
  $$(".tr div").forEach((e) => e.addEventListener("click", (ev) => {
    const r = e.getBoundingClientRect();
    video.currentTime = len * (ev.clientX - r.left) / r.width;
  }));

  // ---------------------------------------------------------- moving the lines
  const sum = $("#sum"), max = D.max || 0;
  const limit = Math.max(.1, .1 * (t1 - t0));
  function summary() {
    if (!sum) return;
    const [a, b] = shift, moved = a || b;
    sum.textContent = !moved ? tx("No correction") : Math.abs(a - b) < .05 ? tx("Whole movie: {shift}", { shift: pn(a) }) : tx("Start: {a}, end: {b}, gradual in between", { a: pn(a), b: pn(b) });
    $("#zero").hidden = !moved;
    $("#okt").textContent = moved ? tx("Save this shift") : tx("The subtitles match");
    $("#oks").textContent = !moved ? tx("I change nothing. The file leaves “Needs review”, and “Check” won't override your verdict.") : D.dry
      ? tx("{shift}. Dry run is on, so the fix goes to the list in History.", { shift: sum.textContent })
      : tx("{shift}. The original stays in the backup, and this can be undone.", { shift: sum.textContent });
  }
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const d = b.dataset;
    if (d.clip) clip(+d.clip, !video.paused);
    else if (d.part) {
      part = d.part;
      $$("[data-part]").forEach((x) => x.setAttribute("aria-pressed", x === b));
      if (part !== "all") clip(part === "a" ? 0 : times.length - 1, !video.paused);
    } else if (d.n) {
      const s = shift.slice(), x = +d.n;
      if (part !== "b") s[0] = +(s[0] + x).toFixed(2);
      if (part !== "a") s[1] = +(s[1] + x).toFixed(2);
      if (Math.max(Math.abs(s[0]), Math.abs(s[1])) > max || Math.abs(s[1] - s[0]) > limit) return toast(tx("No further: {max} s at most", { max: max }), true);
      shift = s;
      tracks(); summary();
    } else if (b.id === "zero") { shift = [0, 0]; tracks(); summary(); } else if (d.b) {
      version = +d.b;
      $$("[data-b]").forEach((x) => x.setAttribute("aria-pressed", x === b));
      tracks();
    } else if (b.id === "wrongb") {
      const w = $("#wrong");
      w.hidden = !w.hidden;
      b.setAttribute("aria-expanded", !w.hidden);
    } else if (b.id === "okb") {
      const moved = shift[0] || shift[1], at = { app: D.app, file_id: D.file, lang: D.lang };
      b.disabled = true;
      try {
        const j = await api("/api/rate/" + (moved ? "shift" : "good"), moved ? { ...at, start: shift[0], end: shift[1] } : at);
        toast(!moved ? tx("Subtitles marked as good") : j.planned ? tx("The fix goes to the list in History") : tx("Saving the shift"));
        setTimeout(() => { location.href = $("#rate").dataset.next; }, 900);
      } catch (err) { b.disabled = false; toast(err.message, true); }
    }
  });
  clip(0);
  summary();
})();
