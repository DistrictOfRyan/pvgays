(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const DOW = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

  function seahorses(n, label) {
    n = Math.max(1, Math.min(5, n | 0));
    return `<span class="sh s${n}" title="${n} of 5 seahorses${label ? ": " + esc(label) : ""}" aria-label="${n} of 5 seahorses">` +
      `<svg viewBox="0 0 24 32" aria-hidden="true"><use href="#sh"/></svg>${n}</span>`;
  }
  function host(u) { try { return new URL(u).hostname.replace(/^www\./, ""); } catch (e) { return "source"; } }
  function srcLinks(arr, max) { // one link per site, never the same domain twice side by side
    const seen = new Map();
    (arr || []).forEach((u) => { if (!seen.has(host(u))) seen.set(host(u), u); });
    return `<span class="srcs">${[...seen].slice(0, max || 3).map(([h, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener" title="${esc(u)}">${esc(h)} ↗</a>`).join("")}</span>`;
  }
  function ownLinks(e) { // the place's own pages: what Burly and the bars post comes from here
    const l = [];
    const ig = (String(e.instagram || "").match(/instagram\.com\/([A-Za-z0-9_.]+)/) || [])[1];
    if (ig) l.push(`<a href="${esc(e.instagram)}" target="_blank" rel="noopener">@${esc(ig.replace(/\.$/, ""))}</a>`);
    if (e.website) l.push(`<a href="${esc(e.website)}" target="_blank" rel="noopener">${esc(host(e.website))}</a>`);
    if (!l.length && e.facebook) l.push(`<a href="${esc(e.facebook)}" target="_blank" rel="noopener">Facebook</a>`);
    return l.length ? `<div class="own">${l.join("")}</div>` : "";
  }
  function brief(s, n) { // whole sentences up to about n characters; never cut a word in half
    s = String(s || "").trim();
    if (s.length <= n) return s;
    const parts = s.match(/[^.!?]+[.!?]+(\s|$)/g) || [s];
    let out = "";
    for (const p of parts) { if (out && (out + p).length > n) break; out += p; }
    return out.trim() || s;
  }
  function parseISO(s) { const [y, m, d] = s.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d)); }
  function addDays(d, n) { return new Date(d.getTime() + n * 86400000); }
  function fmtShort(d) { return `${MONTHS[d.getUTCMonth()].slice(0, 3)} ${d.getUTCDate()}`; }
  const live = DATA.filter((e) => e.status !== "closed" && e.status !== "dormant" && e.kind !== "history");
  const byId = Object.fromEntries(DATA.map((e) => [e.id, e]));

  /* ---------- stats: computed from the data, never typed in ---------- */
  const stat = (n, l) => `<div class="stat"><b>${n}</b><span>${l}</span></div>`;
  $("#stats").innerHTML =
    stat(WEEK.length, "events this week") +
    stat(new Set(WEEK.map((e) => e.venue.toLowerCase())).size, "venues this week") +
    stat(live.length, "places in the directory") +
    stat(DATA.filter((e) => e.obscure).length, "deep cuts");

  /* ---------- event of the week ---------- */
  const E = CONFIG.eotw;
  if (E) {
    $("#eotw").innerHTML = `<div class="eotw"><div class="l"><div class="badge">Event of the week</div><h3>${esc(E.name)}</h3>
      <div class="when">${esc(E.when)}</div><div class="where">${esc(E.where)}</div><p class="d">${esc(E.description)}</p>
      <div class="foot">${seahorses(E.score)}${srcLinks(E.sources, 3)}</div></div>
      <div class="r"><span class="why-h">Why this one</span><p class="quote">${esc(E.why)}</p></div></div>`;
  }

  /* ---------- the week: every scraped event, grouped by day and time of day ---------- */
  const ws = parseISO(CONFIG.week_start);
  const days = [...Array(7)].map((_, i) => { const d = addDays(ws, i); return { i, d, iso: d.toISOString().slice(0, 10) }; });
  const CATS = CONFIG.week_categories;
  const catCount = {};
  WEEK.forEach((e) => (catCount[e.category] = (catCount[e.category] || 0) + 1));
  let wDay = days[0].iso, wCat = "";
  $("#days").innerHTML = [`<button class="day-tab" role="tab" data-d="" aria-selected="false"><span class="dn">All</span><span class="dd">Week</span><span class="dct">${WEEK.length} events</span></button>`]
    .concat(days.map(({ d, iso, i }) => `<button class="day-tab" role="tab" data-d="${iso}" aria-selected="${i === 0}"><span class="dn">${DOW[i].slice(0, 3)}</span>
      <span class="dd">${d.getUTCDate()}</span><span class="dct">${WEEK.filter((e) => e.date === iso).length} events</span></button>`)).join("");
  $("#wchips").innerHTML = [`<button class="chip" data-c="" aria-pressed="true">All types<span class="c">${WEEK.length}</span></button>`]
    .concat(Object.keys(CATS).filter((c) => catCount[c]).sort((a, b) => catCount[b] - catCount[a])
      .map((c) => `<button class="chip" data-c="${esc(c)}" aria-pressed="false">${esc(CATS[c])}<span class="c">${catCount[c]}</span></button>`)).join("");

  const BLOCKS = [["Morning", "06:00", "11:59"], ["Afternoon", "12:00", "16:59"], ["Evening", "17:00", "20:59"], ["Late", "21:00", "23:59"], ["After midnight", "00:00", "05:59"]];
  const blockOf = (t) => { if (!t) return "Time not posted"; for (const [n, a, b] of BLOCKS) if (t >= a && t <= b) return n; return "Time not posted"; };
  const sortKey = (t) => (!t ? "99" : t < "06:00" ? "3" + t : "1" + t);
  const GENERIC = /^(happy hour|rooftop happy hour|live music|live dj|karaoke( night)?|game nights?|yoga class|zumba classes)$/i;
  const evRow = (e) => {
    const generic = GENERIC.test(e.title) && e.venue;
    const name = generic ? `${e.title} at ${e.venue}` : e.title;
    const where = [generic ? "" : e.venue, e.neighborhood].filter(Boolean).join(" · ");
    const hosts = [...new Set(e.sources.map(host))];
    const title = e.url ? `<a class="title" href="${esc(e.url)}" target="_blank" rel="noopener">${esc(name)}</a>` : `<span class="title">${esc(name)}</span>`;
    return `<li class="ev" data-week-event data-d="${e.date}" data-c="${esc(e.category)}" data-s="${e.score}"
      data-q="${esc([e.title, e.venue, e.neighborhood, e.description, CATS[e.category]].join(" ").toLowerCase())}">
      <span class="t">${esc(e.time_label || "")}</span>
      <div>${e.pick ? '<span class="pick">Pick</span>' : ""}${title}
        <div class="meta"><span class="cat">${esc(CATS[e.category] || "")}</span>${where ? " · " + esc(where) : ""}${e.price ? ` · <span class="pr">${esc(e.price)}</span>` : ""}</div></div>
      <div class="rt">${seahorses(e.score, e.score_reason)}${hosts.length > 1 ? `<span class="n-src" title="Listed on ${esc(hosts.join(", "))}">On ${hosts.length} calendars</span>` : ""}</div></li>`;
  };
  let agendaHTML = "";
  for (const { d, iso, i } of days) {
    const rows = WEEK.filter((e) => e.date === iso).sort((a, b) => sortKey(a.start_time).localeCompare(sortKey(b.start_time)) || b.score - a.score || a.title.localeCompare(b.title));
    agendaHTML += `<div class="agenda-day" data-day="${iso}"><h3>${DOW[i]} <small>${fmtShort(d)}</small><span class="n">${rows.length} events</span></h3>`;
    let last = null;
    for (const e of rows) {
      const b = blockOf(e.start_time);
      if (b !== last) { agendaHTML += `${last === null ? "" : "</ul></div>"}<div class="blk"><div class="block-h" data-block>${b}</div><ul class="evlist">`; last = b; }
      agendaHTML += evRow(e);
    }
    agendaHTML += (last === null ? `<p class="empty">Nothing listed yet.</p>` : "</ul></div>") + "</div>";
  }
  $("#agenda").innerHTML = agendaHTML + `<p class="empty" id="wnone" hidden>Nothing matches. Loosen a filter.</p>`;

  function filterWeek() {
    const q = $("#wq").value.trim().toLowerCase(), min = +$("#wmin").value;
    let any = 0;
    document.querySelectorAll(".agenda-day").forEach((day) => {
      let n = 0;
      day.querySelectorAll(".blk").forEach((blk) => {
        let m = 0;
        blk.querySelectorAll("[data-week-event]").forEach((li) => {
          const ok = (!wDay || li.dataset.d === wDay) && (!wCat || li.dataset.c === wCat) && +li.dataset.s >= min && (!q || li.dataset.q.includes(q));
          li.hidden = !ok; if (ok) m++;
        });
        blk.hidden = !m; n += m;
      });
      day.hidden = !n; any += n;
    });
    $("#wnone").hidden = any > 0;
  }
  $("#days").addEventListener("click", (ev) => {
    const b = ev.target.closest(".day-tab"); if (!b) return;
    wDay = b.dataset.d;
    document.querySelectorAll(".day-tab").forEach((t) => t.setAttribute("aria-selected", t === b ? "true" : "false"));
    filterWeek();
  });
  $("#wchips").addEventListener("click", (ev) => {
    const b = ev.target.closest(".chip"); if (!b) return;
    wCat = b.dataset.c;
    document.querySelectorAll("#wchips .chip").forEach((c) => c.setAttribute("aria-pressed", c === b ? "true" : "false"));
    filterWeek();
  });
  ["#wq", "#wmin"].forEach((s) => $(s).addEventListener("input", filterWeek));
  filterWeek();

  /* ---------- new on the scene ---------- */
  $("#newgrid").innerHTML = (CONFIG.new_picks || []).filter((p) => byId[p.id]).map((p) => {
    const e = byId[p.id];
    return `<article class="new"><span class="o">${esc(p.label)}</span><b>${esc(e.name)}</b><p>${esc(brief(e.description, 190))}</p>
      <div class="bot">${seahorses(e.score)}${srcLinks(e.sources, 1)}</div></article>`;
  }).join("");

  /* ---------- seahorse legend ---------- */
  $("#legend").innerHTML = CONFIG.tiers.map((t) => `<div class="tier">${seahorses(t.n)}<b>${esc(t.label)}</b><p>${esc(t.text)}</p></div>`).join("");

  /* ---------- the directory ---------- */
  const order = CONFIG.sections;
  const counts = {};
  live.forEach((e) => (counts[e.section] = (counts[e.section] || 0) + 1));
  let active = "";
  $("#chips").innerHTML = [`<button class="chip" data-s="" aria-pressed="true">Everything<span class="c">${live.length}</span></button>`]
    .concat(order.filter((s) => counts[s]).map((s) => `<button class="chip" data-s="${esc(s)}" aria-pressed="false">${esc(s)}<span class="c">${counts[s]}</span></button>`)).join("");
  const hoodCount = {};
  live.forEach((e) => { if (e.area) hoodCount[e.area] = (hoodCount[e.area] || 0) + 1; });
  $("#hood").innerHTML += (CONFIG.areas || []).filter((a) => hoodCount[a]).map((a) => `<option value="${esc(a)}">${esc(a)} (${hoodCount[a]})</option>`).join("");
  $("#dir-kicker").textContent = CONFIG.dir_kicker;

  function card(e) {
    const where = [e.venue_label && e.venue_label !== e.name ? e.venue_label : "", e.address, e.neighborhood || e.area].filter(Boolean).join(" · ");
    return `<article class="card"><div class="top"><h4>${esc(e.name)}</h4>${seahorses(e.score, e.score_reason)}</div>
      ${where ? `<div class="where">${esc(where)}</div>` : ""}${e.when ? `<div class="when">${esc(e.when)}</div>` : ""}
      ${e.day_pass ? `<div class="dp">${esc(e.day_pass)}</div>` : ""}
      <p>${esc(brief(e.description, 230))}</p>${ownLinks(e)}
      <div class="foot"><span class="tag">${esc(e.section)}</span>${e.obscure ? '<span class="tag cutt">Deep cut</span>' : ""}
      ${e.status === "unverified" ? '<span class="tag unv" title="${esc(e.unv_reason || "Listings are thin or out of date.")}">Unconfirmed</span>' : ""}
      ${e.status === "moved" ? '<span class="tag unv">Moved</span>' : ""}${srcLinks(e.sources, 2)}</div></article>`;
  }
  let shown = 30;
  function render() {
    const q = $("#q").value.trim().toLowerCase(), hood = $("#hood").value, min = +$("#minsh").value;
    const deep = $("#deeponly").checked;
    const rows = live.filter((e) => (!active || e.section === active) && (!hood || e.area === hood) && e.score >= min &&
      (!deep || e.obscure) &&
      (!q || [e.name, e.description, e.when, e.neighborhood, e.area, e.day_pass, e.address, e.section, e.subcategory].join(" ").toLowerCase().includes(q)));
    rows.sort((a, b) => order.indexOf(a.section) - order.indexOf(b.section) || b.score - a.score || (a.status === "unverified") - (b.status === "unverified") || a.name.localeCompare(b.name));
    if (!active && !q) { // deal sections like cards so the first screen isn't all bars
      const piles = order.map((s) => rows.filter((e) => e.section === s));
      const dealt = [];
      for (let k = 0; dealt.length < rows.length; k++) piles.forEach((p) => p[k] && dealt.push(p[k]));
      rows.splice(0, rows.length, ...dealt);
    }
    $("#grid").innerHTML = rows.length ? rows.slice(0, shown).map(card).join("") : `<div class="empty">Nothing matches. Loosen a filter.</div>`;
    $("#more").hidden = rows.length <= shown;
    $("#more").textContent = `Show more (${rows.length - shown} left)`;
  }
  $("#chips").addEventListener("click", (ev) => {
    const b = ev.target.closest(".chip"); if (!b) return;
    active = b.dataset.s; shown = 30;
    document.querySelectorAll("#chips .chip").forEach((c) => c.setAttribute("aria-pressed", c === b ? "true" : "false"));
    render();
  });
  ["#q", "#hood", "#minsh", "#deeponly"].forEach((s) => $(s).addEventListener("input", () => { shown = 30; render(); }));
  $("#more").addEventListener("click", () => { shown += 30; render(); });
  render();

  /* ---------- deep cuts: numbered, each with why it's here ---------- */
  $("#deepgrid").innerHTML = CONFIG.deep_picks.filter((p) => byId[p.id]).map((p, k) => {
    const e = byId[p.id];
    return `<article class="cut"><span class="n">${String(k + 1).padStart(2, "0")}</span><div><h4>${esc(e.name)}</h4>
      <p class="why">${esc(p.why)}</p><p class="det">${esc(brief(e.description, 210))}</p><div class="row">${seahorses(e.score)}${srcLinks(e.sources, 2)}</div></div></article>`;
  }).join("");

  /* ---------- the season calendar ---------- */
  const upcoming = (e) => (e.kind === "annual_event" || e.kind === "dated_event") && e.status !== "closed" && e.status !== "moved" && e.status !== "dormant" &&
    e.date_start && (e.date_end || e.date_start) >= CONFIG.preview_date;
  const ann = DATA.filter(upcoming).sort((a, b) => a.date_start.localeCompare(b.date_start));
  let cal = "", lastM = "";
  for (const e of ann) {
    const d = parseISO(e.date_start), m = `${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
    if (m !== lastM) { cal += `<div class="cal-m">${m}</div>`; lastM = m; }
    const end = e.date_end && e.date_end !== e.date_start ? `<br>to ${fmtShort(parseISO(e.date_end))}` : "";
    cal += `<div class="cal-i"><div class="d">${fmtShort(d)}${end}</div><div><h4>${esc(e.name)}</h4><p>${esc(e.description)}</p><div class="row">${seahorses(e.score)}${srcLinks(e.sources, 2)}</div></div></div>`;
  }
  const MO = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
  const moMatch = (w) => String(w || "").match(/\b(early|mid|late)?[- ]?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b/i);
  const moKey = (w) => { // calendar order, starting from this month; undated last
    const m = moMatch(w); if (!m) return 99;
    const i = (MO.indexOf(m[2].toLowerCase()) - new Date(CONFIG.today || Date.now()).getMonth() + 12) % 12;
    return i + ({ early: 0, mid: 0.3, late: 0.6 }[(m[1] || "").toLowerCase()] ?? 0.3);
  };
  const tba = DATA.filter((e) => e.kind === "annual_event" && e.status === "active" && !upcoming(e)).sort((a, b) => moKey(a.when) - moKey(b.when) || b.score - a.score || a.name.localeCompare(b.name));
  if (tba.length) {
    const gutter = (w) => { // a short label for the date column; the full note goes in the body
      const m = moMatch(w);
      return m ? `${m[1] ? m[1] + " " : ""}${m[2]}` : "TBA";
    };
    cal += `<div class="cal-m">Every year, next date not posted yet</div>` + tba.map((e) => `<div class="cal-i"><div class="tba">${esc(gutter(e.when))}</div>
      <div><h4>${esc(e.name)}</h4>${e.when ? `<div class="wh">${esc(e.when)}</div>` : ""}<p>${esc(e.description)}</p><div class="row">${seahorses(e.score)}${srcLinks(e.sources, 2)}</div></div></div>`).join("");
  }
  $("#cal").innerHTML = cal;

  /* ---------- history + last call ---------- */
  const hist = DATA.filter((e) => e.kind === "history").sort((a, b) => (a.year || 9999) - (b.year || 9999));
  $("#hist").innerHTML = hist.map((e) => {
    const y = e.year_label || e.when || "";
    return `<div class="hi"><div class="y${y.length > 6 ? " sm" : ""}">${esc(y)}</div><div><h4>${esc(e.name)}</h4><p>${esc(e.description)}</p>${srcLinks(e.sources, 2)}</div></div>`;
  }).join("");
  const closed = DATA.filter((e) => (e.status === "closed" || e.status === "dormant") && e.kind !== "history")
    .sort((a, b) => (a.status === "dormant") - (b.status === "dormant") || a.name.localeCompare(b.name));
  const closedYear = (e) => {
    const t = e.description || "";
    const m = t.match(/(?:clos\w*|ended|shut\w*|seized|until|to)\D{0,30}?((?:19|20)\d\d)(s?)/i) || t.match(/((?:19|20)\d\d)(s?)(?!.*(?:19|20)\d\d)/);
    return m ? m[1] + (m[2] || "") : "";
  };
  $("#closed").innerHTML = closed.map((e) => e.status === "dormant"
    ? `<div class="hi"><div class="y dim">${esc(e.last_heard)}</div>
    <div><h4>${esc(e.name)}</h4><p class="lh">Last heard of in ${esc(e.last_heard)}; nothing newer turned up.</p><p>${esc(e.description)}</p>${srcLinks(e.sources, 2)}</div></div>`
    : `<div class="hi"><div class="y${closedYear(e) ? "" : " dim"}">${esc(closedYear(e) || "Closed")}</div>
    <div><h4>${esc(e.name)}</h4><p>${esc(e.description)}</p>${srcLinks(e.sources, 2)}</div></div>`).join("");

  /* ---------- sources ---------- */
  $("#src-kicker").textContent = CONFIG.src_kicker;
  const feedCount = {};
  WEEK.forEach((e) => new Set(e.sources.map(host)).forEach((h) => (feedCount[h] = (feedCount[h] || 0) + 1)));
  const nameFor = (h) => CONFIG.feed_names[h] || h;
  $("#feeds").innerHTML = Object.entries(feedCount).sort((a, b) => b[1] - a[1]).map(([h, n]) => `<div class="feed">
    <a href="${esc((CONFIG.feed_urls || {})[h] || "https://" + h + "/")}" target="_blank" rel="noopener">${esc(nameFor(h))}<small>${esc(h)}</small></a><b>${n}</b></div>`).join("");
  $("#dirsrc").innerHTML = SOURCES.slice().sort((a, b) => a.name.localeCompare(b.name)).map((s) =>
    `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}<span>${esc(host(s.url))}</span></a>`).join("");

  /* ---------- back to top, once the hero is out of view ---------- */
  const tt = $("#totop");
  let lastY = scrollY; // only while scrolling back up, so it never sits on top of what you're reading
  addEventListener("scroll", () => { tt.classList.toggle("on", scrollY < lastY - 2 && scrollY > innerHeight * 1.2); lastY = scrollY; }, { passive: true });
})();
