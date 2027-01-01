(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ES = CONFIG.lang === "es"; // the Spanish page at /es/ runs this same file
  const t = (en, es) => (ES ? es : en);
  const L = (s) => (CONFIG.labels || {})[s] || s; // section and area names on the Spanish page
  // "Today" is the visitor's night in Vallarta (UTC-6 all year; a night runs until 5am), never the day the page was built.
  // Until 2026-12-23 the build date was baked in, so the page opened on Sunday or Tuesday's list for the rest of the week.
  const PVT = () => new Date(Date.now() - 6 * 36e5); // read with getUTC*
  const nightOf = () => new Date(PVT().getTime() - 5 * 36e5).toISOString().slice(0, 10);
  CONFIG.today = nightOf();
  document.querySelectorAll("[data-until]").forEach((e) => { if (e.dataset.until < CONFIG.today) e.remove(); }); // a big week that is over
  for (let i = DATA.length; i--;) if (DATA[i].until && DATA[i].until < CONFIG.today) DATA.splice(i, 1); // and a directory row past its last day
  if ($("#bigweeks") && !$("#bigweeks li")) $("#bigweeks").remove();
  const EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const DOW = ES ? ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    : ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  const MONTHS = ES ? ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"] : EN_MONTHS;
  const cap = (x) => x.charAt(0).toUpperCase() + x.slice(1);
  const dayMonth = (d) => (ES ? `${d.getUTCDate()} de ${MONTHS[d.getUTCMonth()]}` : `${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}`);
  // the scale's words come from the page config, so each language carries its own (2026-12-11: "Bien queer" and
  // "Abierto" on the English page read as a code nobody had the key to)
  const TIER = Object.fromEntries((CONFIG.tiers || []).map((x) => [x.n, x]));
  const LABEL = Object.fromEntries((CONFIG.tiers || []).map((x) => [x.n, x.label]));

  /* the seahorse score, drawn the way the cards draw it: five glyphs and the Spanish label */
  function seahorses(n, reason, noLabel) {
    n = Math.max(1, Math.min(5, n | 0));
    const g = [0, 1, 2, 3, 4].map((i) => `<svg class="${i < n ? "on" : "off"}" viewBox="0 0 24 32" aria-hidden="true"><use href="#sh"/></svg>`).join("");
    const of5 = t(`${n} of 5`, `${n} de 5`);
    // a rating explains itself: tap it for the scale and the reason this one got its number (Hopper-style)
    return `<span class="sh s${n}" role="button" tabindex="0" data-n="${n}" data-why="${esc(reason || "")}" title="${of5}: ${esc(LABEL[n])}"` +
      ` aria-label="${t("How queer", "Qué tan queer")}: ${of5}, ${esc(LABEL[n])}. ${t("Tap for what it means", "Toca para ver qué significa")}">` +
      `${g}${noLabel ? "" : `<b>${esc(LABEL[n])}</b>`}</span>`;
  }

  /* the rating explainer: where this one sits on the scale, what that means, and why it got it */
  const pop = document.createElement("div");
  pop.className = "meter-pop"; pop.id = "meter-pop"; pop.setAttribute("role", "dialog"); pop.hidden = true;
  document.body.appendChild(pop);
  let popFor = null;
  function openMeter(el) {
    const n = +el.dataset.n, why = el.dataset.why, x = TIER[n] || {};
    const segs = [1, 2, 3, 4, 5].map((k) => `<i class="g${k}${k <= n ? " on" : ""}${k === n ? " cur" : ""}"></i>`).join("");
    pop.setAttribute("aria-label", `${n}/5 ${LABEL[n]}`);
    pop.innerHTML = `<button type="button" class="x" aria-label="${t("Close", "Cerrar")}">×</button>
      <div class="mh"><span class="mn s${n}">${n}<small>/5</small></span><div><b>${esc(LABEL[n])}</b><span>${t("How queer it is, not how good it is", "Qué tan queer es, no qué tan bueno es")}</span></div></div>
      <div class="mbar">${segs}</div><div class="mends"><span>${esc(LABEL[1])}</span><span>${esc(LABEL[5])}</span></div>
      <p class="mtxt">${esc(x.text || "")}</p>
      ${why ? `<p class="mwhy"><b>${t("Why this one", "Por qué este")}:</b> ${esc(why)}</p>` : ""}
      <a class="mlink" href="#score">${t("See the whole scale", "Ver la escala completa")} →</a>`;
    pop.hidden = false; popFor = el;
    if (matchMedia("(min-width: 700px)").matches) {
      const r = el.getBoundingClientRect(), w = pop.offsetWidth || 330, vw = document.documentElement.clientWidth;
      const below = r.bottom + 8 + pop.offsetHeight < innerHeight;
      pop.style.left = Math.min(Math.max(12, r.left), vw - w - 12) + scrollX + "px";
      pop.style.top = (below ? r.bottom + 8 : r.top - pop.offsetHeight - 8) + scrollY + "px";
    } else { pop.style.left = ""; pop.style.top = ""; }
    pop.querySelector(".x").focus({ preventScroll: true });
  }
  function closeMeter(back) {
    if (pop.hidden) return;
    pop.hidden = true;
    if (back && popFor) popFor.focus({ preventScroll: true });
    popFor = null;
  }
  document.addEventListener("click", (ev) => {
    const s = ev.target.closest(".sh[data-n]");
    if (s) { ev.preventDefault(); ev.stopPropagation(); if (popFor === s) closeMeter(true); else openMeter(s); return; }
    if (!pop.hidden && (ev.target.closest(".meter-pop .x") || ev.target.closest(".meter-pop .mlink") || !ev.target.closest(".meter-pop"))) closeMeter(!!ev.target.closest(".meter-pop .x"));
  }, true);
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") return closeMeter(true);
    const s = ev.target.closest && ev.target.closest(".sh[data-n]");
    if (s && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); openMeter(s); }
  });
  addEventListener("resize", () => closeMeter(false));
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
  function titled(t) { // "Lenchas Night: Sapphic Posada" -> the part after the colon in pink italics, as on the cover card
    const m = String(t || "").match(/^(.{3,60}?):\s+(.{3,})$/);
    return m ? `${esc(m[1])}: <em>${esc(m[2])}</em>` : esc(t);
  }
  function timeBox(label) { // "8:30pm" -> big 8:30 over a small PM, like the day cards
    label = ({ midnight: "12:00am", noon: "12:00pm" })[String(label || "").toLowerCase()] || label;
    if (/^all day$/i.test(String(label || ""))) return `<div class="tm"></div>`;
    const m = String(label || "").match(/^(\d{1,2}(?::\d\d)?)\s*(am|pm)$/i);
    if (m) return `<div class="tm"><b>${esc(m[1])}</b><small>${esc(m[2])}</small></div>`;
    return `<div class="tm"><b class="w">${esc(label || t("TBA", "Sin hora"))}</b></div>`;
  }
  function parseISO(s) { const [y, m, d] = s.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d)); }
  function addDays(d, n) { return new Date(d.getTime() + n * 86400000); }
  function fmtShort(d) { return ES ? `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()].slice(0, 3)}` : `${MONTHS[d.getUTCMonth()].slice(0, 3)} ${d.getUTCDate()}`; }
  const dowOf = (d) => DOW[(d.getUTCDay() + 6) % 7];
  // places and groups only: annual and one-off events live in the season calendar, never as directory cards
  const EVENT_KINDS = new Set(["annual_event", "dated_event", "event"]);
  // dir_hide: a show's own run (ABBA at The Palm) already sits in the agenda under its venue; the directory is places and groups
  const live = DATA.filter((e) => e.status !== "closed" && e.status !== "dormant" && e.kind !== "history" && !EVENT_KINDS.has(e.kind) && !e.dir_hide);
  const byId = Object.fromEntries(DATA.map((e) => [e.id, e]));
  const wById = Object.fromEntries(WEEK.map((e) => [e.id, e]));


  /* every list shows in full: no Show more / Show fewer (The owner, 2026-12-11: "it hides some events") */

  /* ---------- stats: computed from the data, never typed in ---------- */
  const stat = (n, l) => `<div class="stat"><b>${n}</b><span>${l}</span></div>`;
  $("#stats").innerHTML =
    stat(new Set(WEEK.map((e) => e.venue.toLowerCase())).size, t("venues this week", "lugares esta semana")) +
    stat(WEEK.filter((e) => e.score >= 5).length, t("totally gay events", "eventos totalmente gay")) + // the scale's own name for a five (round-7 review)
    stat(live.length, t("places in the directory", "lugares en el directorio")) +
    stat(live.filter((e) => e.obscure).length, t("deep cuts in the directory", "joyas escondidas en el directorio")); // the same set "Deep cuts only" shows (round-6 review: 53 vs 20)

  /* ---------- event of the week, laid out like the cover card ---------- */
  const E = CONFIG.eotw;
  // the women's page is one tap from the places a reader looks for it (round-6 review: only the 7th nav item linked it)
  const LZ_LINK = `<a class="lz-more" href="${t("lesbian/", "lesbianas/")}">${t("More for women: Lesbian PV", "Más para mujeres: PV lésbico")} →</a>`;
  if (E) {
    $("#eotw").innerHTML = `<div class="eotw"><span class="badge">${t("Event of the week", "Evento de la semana")}</span><div class="l"><h3>${titled(E.name)}</h3>
      <div class="when">${esc(E.where)} · ${esc(E.when)}</div><p class="d">${esc(E.description)}</p>
      <div class="foot">${seahorses(E.score)}${srcLinks(E.sources, 3)}</div></div>
      <div class="r"><span class="why-h">${t("Why this one", "Por qué este")}</span><p class="quote">${esc(E.why)}</p>${E.women ? LZ_LINK : ""}</div></div>`;
  }

  /* ---------- the week: every scraped event, grouped by day and time of day ---------- */
  const ws = parseISO(CONFIG.week_start);
  const days = [...Array(7)].map((_, i) => { const d = addDays(ws, i); return { i, d, iso: d.toISOString().slice(0, 10) }; });
  const CATS = CONFIG.week_categories;
  const catCount = {};
  WEEK.forEach((e) => (catCount[e.category] = (catCount[e.category] || 0) + 1));
  const today = days.find((x) => x.iso === CONFIG.today);
  let heartsReady = false;
  let wDay = (today || days[0]).iso, wCat = "", wVen = "";
  $("#days").innerHTML = [`<button class="day-tab" role="tab" data-d="" aria-selected="false"><span class="dn">${t("All", "Toda")}</span><span class="dd">${t("Week", "la semana")}</span><span class="dct">${WEEK.length} ${t("events", "eventos")}</span></button>`]
    .concat(days.map(({ d, iso, i }) => `<button class="day-tab" role="tab" data-d="${iso}" aria-selected="${iso === wDay}">${today && today.iso === iso ? '<span class="hoy">Hoy</span>' : ""}<span class="dn">${DOW[i].slice(0, 3)}</span>
      <span class="dd">${d.getUTCDate()}</span><span class="dct">${WEEK.filter((e) => e.date === iso).length} ${t("events", "eventos")}</span></button>`)).join("");
  // types with a handful of events fold into "Other", so the row stays one line of real choices
  // who the night is for is never "Other": women's, trans, bear and drag keep their own chip at any size
  const OWN = new Set(["women", "trans", "bear", "drag"]);
  const SMALL = new Set(Object.keys(catCount).filter((c) => c !== "other" && !OWN.has(c) && catCount[c] < 6));
  const otherN = (catCount.other || 0) + [...SMALL].reduce((n, c) => n + catCount[c], 0);
  const catOf = (c) => (SMALL.has(c) ? "other" : c);
  $("#wchips").innerHTML = [`<button class="chip" data-c="" aria-pressed="true">${t("All types", "Todo")}<span class="c">${WEEK.length}</span></button>`]
    .concat(Object.keys(CATS).filter((c) => c !== "other" && catCount[c] && !SMALL.has(c)).sort((a, b) => catCount[b] - catCount[a])
      .map((c) => `<button class="chip" data-c="${esc(c)}" aria-pressed="false">${esc(CATS[c])}<span class="c">${catCount[c]}</span></button>`))
    .concat(otherN ? [`<button class="chip" data-c="other" aria-pressed="false">${t("Other", "Otros")}<span class="c">${otherN}</span></button>`] : []).join("");

  const BLOCKS = ES
    ? [["Mañana", "06:00", "11:59", "6am a mediodía"], ["Tarde", "12:00", "16:59", "Mediodía a 5pm"], ["Al atardecer", "17:00", "20:59", "5pm a 9pm"],
      ["Noche", "21:00", "23:59", "9pm a medianoche"], ["Madrugada", "00:00", "05:59", "Medianoche a 6am"]]
    : [["Morning", "06:00", "11:59", "6am to noon"], ["Afternoon", "12:00", "16:59", "Noon to 5pm"], ["Evening", "17:00", "20:59", "5pm to 9pm"],
      ["Late", "21:00", "23:59", "9pm to midnight"], ["After midnight", "00:00", "05:59", "Midnight to 6am"]];
  const ALLDAY = t("All day", "Todo el día"), NOTIME = t("Time not posted", "Sin hora publicada");
  const SPAN = Object.fromEntries(BLOCKS.map((b) => [b[0], b[3]]));
  const blockOf = (tm, label) => { if (!tm) return /all day/i.test(label || "") ? ALLDAY : NOTIME; for (const [n, a, b] of BLOCKS) if (tm >= a && tm <= b) return n; return NOTIME; };
  const sortKey = (t) => (!t ? "99" : t < "06:00" ? "3" + t : "1" + t);
  const GENERIC = /^(happy hour|rooftop happy hour|live music|live dj|karaoke( night)?|game nights?|yoga class|zumba classes)$/i;
  const ACCENT = [[/\bAsesoria\b/g, "Asesoría"], [/\bRomantica\b/g, "Romántica"], [/\bPsicologica\b/g, "Psicológica"]];
  // one name per event on the whole page: the hand-written pick or event-of-the-week title wins over the scraped one
  const NAME = {};
  Object.values(CONFIG.day_picks || {}).forEach((l) => l.forEach((p) => { if (p.title) NAME[p.id] = p.title; }));
  if (CONFIG.eotw && CONFIG.eotw.id) NAME[CONFIG.eotw.id] = CONFIG.eotw.name;
  const KEEP_CAPS = /^(LGBTQ?\+?|LGBTQIA\+?|VGCC|RSVP|BBQ|HIV|VIH|ATV|NYE|USA|MXN|USD|DJS?|PV|SUP|UNICEF|COMUSIDA|SETAC|ABBA|STUDS)$/;
  const tidy = (t) => { // "MONDAY MUSICAL MASHUP Piano Bar" -> "Monday Musical Mashup Piano Bar"; "Connnections" -> "Connections"
    t = String(t || "").replace(/\b(\w*?)(\w)\2\2+(\w*)\b/g, (w, a, c, b) => (w.length >= 8 ? a + c + c + b : w));
    t = t.replace(/\b(abba|studs|vgcc|lgbtq?|nye|atv|comusida)\b/gi, (w) => w.toUpperCase());
    const shout = (t.match(/(?<!\p{L})\p{Lu}{4,}(?!\p{L})/gu) || []).filter((w) => !KEEP_CAPS.test(w));
    if (shout.length < 2) return t;
    const SMALLW = /^(de|del|la|las|los|el|y|en|con|of|the|and|at|in|on|with|for|to)$/i;
    return t.replace(/(?<!\p{L})\p{Lu}[\p{Lu}']*(?!\p{L})/gu, (w, i) => {
      if (KEEP_CAPS.test(w) || w.length < 2) return w;
      if (i > 0 && SMALLW.test(w)) return w.toLowerCase();
      return w[0] + w.slice(1).toLowerCase();
    });
  };
  const fz = (x) => String(x || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9 ]/g, "").trim();
  const VIMG = {}; WEEK.forEach((e) => { if (e.img && !VIMG[fz(e.venue)]) VIMG[fz(e.venue)] = e; }); // a venue's picture from another night this week
  // Drop a trailing venue name ("Monday Disco Night Studs" -> "Monday Disco Night"), never a real part of the title.
  // Round 5 caught the old rule cutting "The Girls From Paco's Ranch" to "The Girls From": now the tail has to BE the
  // venue (or its short name), and the title that's left can't end on a dangling word or an open bracket.
  const DANGLE = /\s(?:at|@|en|from|in|of|the|a|an|and|with|for|to|de|del|la|el|los|las|y|con|every|by|on|featuring|presents|&|\+)$/i;
  const COMMONW = new Set(["black", "blue", "the", "la", "el", "casa", "club", "bar", "beach", "sky", "top", "red", "pink", "gold", "white", "green", "sun", "sunset", "ocean", "mar", "villa", "hotel", "cafe", "house"]);
  const PLACEW = /^(?:puerto vallarta|vallarta|pv|mexico|beach club|rooftop(?: bar)?|bar|club)?$/;
  const dropVenue = (t, venue) => {
    const v = fz(venue);
    if (v.length < 4) return t;
    const w = t.split(/\s+/);
    for (let k = 1; k < w.length; k++) {
      const raw = w.slice(0, k).join(" ");
      const explicit = /\s(?:at|@|en)$/i.test(raw);
      const head = raw.replace(/\s+(?:at|@|en)$/i, "").replace(/[\s,:|-]+$/, "");
      const tail = fz(w.slice(k).join(" ").replace(/^(?:at|@|en)\s+/i, ""));
      if (head.length < 4 || tail.length < 4) continue;
      let ok = false;
      if (tail === v || (tail.startsWith(v + " ") && PLACEW.test(tail.slice(v.length).trim()))) ok = true;
      else if (v.startsWith(tail + " ")) {
        const first = v.split(" ")[0];
        ok = explicit || tail.length >= 0.6 * v.length || (tail === first && first.length >= 5 && !COMMONW.has(first));
      }
      if (!ok || DANGLE.test(" " + head) || (head.match(/\(/g) || []).length !== (head.match(/\)/g) || []).length || head.split(" ").length < 2) continue;
      return head;
    }
    return t;
  };
  // "Meet The Artist Night" -> "Meet the Artist Night", but a word right after a colon or dash keeps its capital
  // ("Freddie: A Legendary Tribute", as The Palm prints it)
  const smallWords = (t) => t.replace(/(\S)\s+(At|Of|And|In|On|With|For|To|A|The)\s+(?=\S)/g, (w, a, b) => (/[:\-–—|(!?&]/.test(a) ? w : `${a} ${b.toLowerCase()} `)) // '&' keeps band names: 'Mama Tits & The Underwires'
    .replace(/([!?]\s+)([a-z])/g, (w, a, b) => a + b.toUpperCase()); // "Absolutely Divine! The Legendary..." (round-6 review)
  const splitTitle = (t, venue) => { // "Ladies Night. 2x1 Wings, 3x2 Beer 8-9" -> a clean name, and the deal as the detail line
    t = smallWords(dropVenue(tidy(ACCENT.reduce((s, [a, b]) => s.replace(a, b), String(t || ""))), venue));
    const m = t.match(/^(.{6,}?[a-z)!])\.\s+(.{3,90})$/);
    return m ? [m[1], m[2].replace(/\.$/, "")] : [t, ""];
  };
  // the heart: saves an event to "Your week" (kept on the phone, see the block after the filters)
  const svBtn = (id, name) => `<button type="button" class="sv" data-sv="${esc(id)}" aria-pressed="false" aria-label="${esc(t("Save to your week: ", "Guardar en tu semana: ") + name)}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.5S3.5 15.4 3.5 9.2A4.7 4.7 0 0 1 12 6.4a4.7 4.7 0 0 1 8.5 2.8C20.5 15.4 12 20.5 12 20.5Z"/></svg></button>`;
  const evRow = (e, rank, dayRank) => {
    const [name, detail] = NAME[e.id] ? [smallWords(dropVenue(NAME[e.id], e.venue)), ""] : splitTitle(e.title, e.venue);
    let price = String(e.price || "");
    if (/^\$[\d,]+(\.\d\d)?(-\$[\d,]+(\.\d\d)?)? (MXN|USD)$/.test(price) && e.sources.some((u) => /eventbrite/.test(u)) &&
        (/\.\d\d/.test(price) || +price.replace(/[^\d]/g, "").slice(0, 6) % 5)) price += t(" with fees (Eventbrite)", " con cargos (Eventbrite)");
    price = price.replace(/\$([\d,]+(?:\.\d\d)?)(?:-\$([\d,]+(?:\.\d\d)?))? (MXN|USD)\b/g, (m, a, b, c) => { const k = c === "MXN" ? "MX$" : "US$"; return k + a + (b ? "-" + k + b : ""); })
      .replace(/(^|[^A-Za-z$])\$(?=\d)/g, "$1MX$"); // one price format site-wide: "MX$757", "US$159" (round-6 review)
    const shortPrice = price && price.length <= 26 ? price : "";
    const capRest = [(e.neighborhood || "").replace(/ /g, "\u00a0"), shortPrice, e.lg].filter(Boolean).map(esc).join(" · ");
    const caps = [e.venue ? `<button type="button" class="vnb" data-ven="${esc(fz(e.venue))}" title="${t("Everything here this week", "Todo lo de aquí esta semana")}">${esc(e.venue)}</button>` : "", capRest].filter(Boolean).join(" · ");
    const meta = [e.hh && e.hh.deal ? "" : (detail || e.note), price && !shortPrice ? price : ""].filter(Boolean).join(" · ");
    const hosts = [...new Set(e.sources.map(host))];
    const title = e.url ? `<a class="title" href="${esc(e.url)}" target="_blank" rel="noopener">${esc(name)}</a>` : `<span class="title">${esc(name)}</span>`;
    return `<li class="ev" data-week-event data-v="${esc(fz(e.venue))}" data-d="${e.date}" data-c="${esc(e.category)}" data-s="${e.score}" data-r="${rank}" data-dr="${dayRank}"${e.pick ? " data-pick" : ""}
      data-q="${esc(fz([e.title, name, e.venue, e.neighborhood, e.description, e.line, CATS[e.category]].join(" ")))}">
      ${timeBox(e.time_label)}
      <div title="${esc(CATS[e.category] || "")}">${e.pick ? `<span class="pick">${t("Event of the week", "Evento de la semana")}</span>` : ""}${title}${e.men_only ? ` <span class="mo">${t("Men only", "Solo hombres")}</span>` : ""}${e.projected ? ` <span class="mo proj" title="${t("Copied from an earlier week's listing; this week's is not out yet. Confirm with the venue", "Copiado de una semana anterior; la de esta semana aún no sale. Confírmalo con el lugar")}">${t("Past weeks' schedule, confirm", "Programa de semanas pasadas, confirma")}</span>` : ""}
        ${e.line ? `<p class="ln">${esc(e.line)}</p>` : ""}${e.hh ? `<div class="hhw"><b>${t("Happy hour", "Happy hour")} ${esc(e.hh.window)}</b>${e.hh.deal ? ` · ${esc(e.hh.deal)}` : ""}</div>` : ""}${caps ? `<div class="vn">${caps}</div>` : ""}${meta ? `<div class="meta">${esc(meta)}</div>` : ""}</div>
      <div class="rt">${(() => { const im = e.img ? e : VIMG[fz(e.venue)]; // no flyer: the venue's own picture from another night this week, else its initial (round 7)
        return im ? `<a class="th" href="${esc(im.img_src)}" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true"><img src="/${esc(im.img)}" alt="" loading="lazy" decoding="async" width="64" height="64"></a>`
          : `<span class="th th-ph" aria-hidden="true">${esc((String(e.venue || e.title).replace(/^(the|la|el|los|las)\s+/i, "").match(/[\p{L}\d]/u) || ["·"])[0].toUpperCase())}</span>`; })()}${svBtn(e.id, name)}${seahorses(e.score, e.score_reason)}${hosts.length > 1 ? `<span class="n-src" title="${t("Listed on", "Publicado en")} ${esc(hosts.join(", "))}">${t(`On ${hosts.length} calendars`, `En ${hosts.length} calendarios`)}</span>` : ""}</div></li>`;
  };
  let agendaHTML = "";
  for (const { d, iso, i } of days) {
    const rows = WEEK.filter((e) => e.date === iso).sort((a, b) => sortKey(a.start_time).localeCompare(sortKey(b.start_time)) || b.score - a.score || a.title.localeCompare(b.title));
    agendaHTML += `<div class="agenda-day" data-day="${iso}" data-dow="${DOW[i]}"><h3><span class="hd">${DOW[i]} <small>${dayMonth(d)}</small></span><span class="n" data-total="${rows.length}">${rows.length} ${t("events", "eventos")}</span></h3>`;
    // strongest first: the day's hand picks, then nights out before services, then seahorses, then time
    const pickIds = new Set(((CONFIG.day_picks || {})[iso] || []).map((p) => p.id));
    const strength = (x, y) => (!!y.pick - !!x.pick) || ((y.tier === 2) - (x.tier === 2)) || (pickIds.has(y.id) - pickIds.has(x.id)) || (!!x.service - !!y.service) ||
      y.score - x.score || sortKey(x.start_time).localeCompare(sortKey(y.start_time));
    const dayRank = new Map(rows.slice().sort(strength).map((e, k) => [e.id, k]));
    const groups = new Map();
    const ORDER = [...BLOCKS.map((b) => b[0]), ALLDAY, NOTIME];
    rows.forEach((e) => { const b = blockOf(e.start_time, e.time_label); if (!groups.has(b)) groups.set(b, []); groups.get(b).push(e); });
    for (const b of ORDER.filter((x) => groups.has(x))) {
      const list = groups.get(b);
      const rank = new Map(list.slice().sort(strength).map((e, k) => [e.id, k]));
      agendaHTML += `<div class="blk" data-blk="${iso}|${b}"><div class="block-h">${b}${SPAN[b] ? `<span>${SPAN[b]}</span>` : ""}</div><div><ul class="evlist">` +
        list.map((e) => evRow(e, rank.get(e.id), dayRank.get(e.id))).join("") + `</ul></div></div>`;
    }
    agendaHTML += (groups.size ? "" : `<p class="empty">${t("Nothing listed yet.", "Todavía no hay nada.")}</p>`) + "</div>";
  }
  $("#agenda").innerHTML = agendaHTML + `<p class="empty" id="wnone" hidden>${t("Nothing matches. Loosen a filter.", "Nada coincide. Quita algún filtro.")}</p>`;

  /* ---------- the day's three: hand-written picks for the chosen day ---------- */
  function renderPicks(show) {
    const box = $("#daypicks");
    const rows = show ? ((CONFIG.day_picks || {})[wDay] || []).map((p) => ({ p, e: wById[p.id] })).filter((x) => x.e)
      .sort((a, b) => b.e.tier - a.e.tier || sortKey(a.e.start_time).localeCompare(sortKey(b.e.start_time))) : [];  // specials first, then the clock
    if (!rows.length) { box.hidden = true; box.innerHTML = ""; return; }
    const d = parseISO(wDay), n = WEEK.filter((e) => e.date === wDay).length;
    box.hidden = false;
    box.innerHTML = `<div class="dp-head"><h3><b>${t("Our three", "Nuestros tres")}</b>${t(`for ${dowOf(d)}`, `del ${dowOf(d).toLowerCase()}`)}</h3><small>${fmtShort(d)}, ${t("chosen from the full list below", "elegidos de la lista completa de abajo")}</small></div>` +
      rows.map(({ p, e }, k) => {
        const where = [e.venue, (e.neighborhood || "").replace(/ /g, "\u00a0"), e.lg].filter(Boolean).join(" · "); // "Zona Romántica" never splits
        const link = e.url || e.sources[0];
        return `<article class="dpick${p.top ? " top" : ""}">${p.top ? `<span class="tag">${t("Top pick", "El favorito")}</span>` : ""}
          <div class="hd">${timeBox(e.time_label)}<span class="n">${String(k + 1).padStart(2, "0")}</span></div>
          ${e.why ? `<div class="why w${e.tier}">${esc(e.why)}</div>` : ""}<h4><a href="${esc(link)}" target="_blank" rel="noopener">${titled(p.title || splitTitle(e.title, e.venue)[0])}</a>${e.men_only ? ` <span class="mo">${t("Men only", "Solo hombres")}</span>` : ""}</h4>
          ${where ? `<div class="vn">${esc(where)}</div>` : ""}${p.hook ? `<p class="hk">${esc(p.hook)}</p>` : ""}<p>${esc(p.pitch || brief(e.description, 200))}</p>
          <div class="bot">${seahorses(e.score, e.score_reason)}${srcLinks([link], 1)}</div>
          <div class="axs">${svBtn(e.id, p.title || e.title)}<button type="button" class="ax" data-cal="${esc(e.id)}">${t("Calendar", "Calendario")}</button><button type="button" class="ax" data-sh="${esc(e.id)}">${t("Send to a friend", "Mandar a alguien")}</button></div></article>`;
      }).join("");
  }

  /* ---------- filters: a day, a type, a score and a search narrow the list; nothing is folded away ---------- */
  // The venue list (2026-12-29: "if I want to look up just Palm Cabaret, I can't do that"). The search box found it, but only
  // more than three phone screens down, with nothing saying which venues there are.
  const VEN = {};
  WEEK.forEach((e) => { const k = fz(e.venue); if (k) (VEN[k] = VEN[k] || { name: e.venue, n: 0 }).n++; });
  const venSort = (k) => k.replace(/^(the|la|el|los|las) /, "");
  const venOrder = Object.keys(VEN).sort((a, b) => venSort(a).localeCompare(venSort(b)));
  $("#wven").innerHTML = `<option value="">${t("Every venue", "Todos los lugares")}</option>` +
    venOrder.map((k) => `<option value="${esc(k)}">${esc(VEN[k].name)} (${VEN[k].n})</option>`).join("");
  // every word typed has to be there, in any order; "the" and "bar" alone never decide, and "Act II" is Act2PV
  const words = (x) => fz(x).replace(/\bact (ii|2)\b/g, "act2").split(/\s+/).filter((w) => w && !/^(the|and|y|at|en)$/.test(w));
  const near = (a, b) => { // one or two slips of the thumb
    const lim = a.length > 5 ? 2 : a.length > 3 ? 1 : 0;
    if (Math.abs(a.length - b.length) > lim) return false;
    let p = [...Array(b.length + 1).keys()];
    for (let i = 1; i <= a.length; i++) { const c = [i]; for (let j = 1; j <= b.length; j++) c[j] = Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (a[i - 1] !== b[j - 1])); p = c; }
    return p[b.length] <= lim;
  };
  const guess = (ws) => ws.length ? venOrder.find((k) => ws.every((w) => k.split(" ").some((v) => near(w, v)))) : "";
  function setVenue(k, quiet) {
    wVen = VEN[k] ? k : ""; $("#wven").value = wVen;
    if (wVen) { $("#wq").value = ""; $("#wmin").value = "0"; setCat(""); wDay = ""; if (!quiet) track("pick_venue", { venue: VEN[k].name, search_term: VEN[k].name }); }
    else wDay = (today || days[0]).iso;
    try { const u = new URL(location.href); wVen ? u.searchParams.set("venue", wVen.replace(/ +/g, "-")) : u.searchParams.delete("venue"); history.replaceState(null, "", u); } catch (_) { /* the link is a nicety */ }
    filterWeek();
  }
  function filterWeek() {
    const typed = $("#wq").value.trim(), qw = words(typed), q = typed && (qw.length ? typed : ""), min = +$("#wmin").value;
    const hitQ = (li) => !q || qw.every((w) => li.dataset.q.includes(w)), hitV = (li) => !wVen || li.dataset.v === wVen;
    // filters stack: a day, then a type, then a score (2026-12-11: picking "Live music" used to drop the day you'd picked).
    // Only a search reaches across the whole week.
    const day = q ? "" : wDay;
    const narrow = !!(q || wCat || min || wVen);
    // one state at a time: while searching, no day tile is selected
    document.querySelectorAll(".day-tab").forEach((t) => t.setAttribute("aria-selected", !q && t.dataset.d === wDay ? "true" : "false"));
    // each type chip counts what it would show for the day and score already picked
    const pool = [...document.querySelectorAll("[data-week-event]")].filter((li) => (!day || li.dataset.d === day) && +li.dataset.s >= min && hitV(li) && hitQ(li));
    const per = {};
    pool.forEach((li) => { const c = catOf(li.dataset.c); per[c] = (per[c] || 0) + 1; });
    document.querySelectorAll("#wchips .chip").forEach((c) => {
      const k = c.dataset.c, n = k ? per[k] || 0 : pool.length;
      c.querySelector(".c").textContent = n;
      c.classList.toggle("zero", !n && k !== wCat && k !== "women");  // the women's chip stays, at 0, so the filter is never missing (round 10)
    });
    // and each day tile counts that day's events of the type and score picked ("4 live music" on a quiet Monday)
    const perDay = {}; let all = 0;
    document.querySelectorAll("[data-week-event]").forEach((li) => {
      if ((wCat && catOf(li.dataset.c) !== wCat) || +li.dataset.s < min || !hitV(li)) return;
      perDay[li.dataset.d] = (perDay[li.dataset.d] || 0) + 1; all++;
    });
    document.querySelectorAll(".day-tab").forEach((tab) => {  // the type names run long ("Bar nights & happy hours"), so the tile keeps "events"
      const n = tab.dataset.d ? perDay[tab.dataset.d] || 0 : all;
      tab.querySelector(".dct").textContent = `${n} ${n === 1 ? t("event", "evento") : t("events", "eventos")}`;
      tab.classList.toggle("zero", !n);
    });
    let any = 0;
    document.querySelectorAll(".agenda-day").forEach((dayEl) => {
      let n = 0, total = 0;
      dayEl.querySelectorAll(".blk").forEach((blk) => {
        const lis = [...blk.querySelectorAll("[data-week-event]")];
        const hits = lis.filter((li) => (!day || li.dataset.d === day) && (!wCat || catOf(li.dataset.c) === wCat) && +li.dataset.s >= min && hitV(li) && hitQ(li));
        total += hits.length;
        const keep = new Set(hits);
        lis.forEach((li) => { li.hidden = !keep.has(li); });
        blk.hidden = !keep.size; n += keep.size;
      });
      const cnt = dayEl.querySelector("h3 .n"), tot = +cnt.dataset.total, hd = dayEl.querySelector("h3 .hd");
      cnt.textContent = narrow ? `${n} ${t("of", "de")} ${tot}` : `${tot} ${t("events", "eventos")}`;
      const picked = !!day && !narrow && ((CONFIG.day_picks || {})[day] || []).length > 0 && dayEl.dataset.day === day;
      if (!hd.dataset.orig) hd.dataset.orig = hd.innerHTML;
      hd.innerHTML = picked ? t(`The full ${esc(dayEl.dataset.dow)} list`, `La lista completa del ${esc(dayEl.dataset.dow.toLowerCase())}`) : hd.dataset.orig;
      dayEl.hidden = !n; any += n;
    });
    $("#wnone").hidden = any > 0;
    const s = $("#wsearching");
    s.hidden = !q && !wVen;
    // a type chip still narrows a search, so the message names it and offers the way out (round-8 review: "0 matches across
    // the whole week" while Live music was on and 48 drag rows existed)
    const catName = wCat ? (wCat === "other" ? t("Other", "Otros") : CATS[wCat] || wCat) : "";
    // the message is rebuilt only when it changes: a blur re-runs this, and replacing the buttons between mousedown and
    // click swallowed the first tap on "Search every type" and "Clear search" (round-10 review)
    const maybe = q && !any ? guess(qw) : "";
    const msg = !q ? (!wVen ? "" : t(`${any} ${any === 1 ? "event" : "events"} at ${esc(VEN[wVen].name)} ${wDay ? "that day" : "this week"}`, `${any} ${any === 1 ? "evento" : "eventos"} en ${esc(VEN[wVen].name)} ${wDay ? "ese día" : "esta semana"}`) +
      ` <button type="button" class="clear" id="wvenclear">${t("Every venue", "Todos los lugares")}</button>`) : (wCat
      ? t(`${any} ${any === 1 ? "match" : "matches"} for “${esc(q)}” in ${esc(catName)} this week`, `${any} ${any === 1 ? "resultado" : "resultados"} para “${esc(q)}” en ${esc(catName)} esta semana`) +
        ` <button type="button" class="clear" id="wallcats">${t("Search every type", "Buscar en todos los tipos")}</button>`
      : t(`${any} ${any === 1 ? "match" : "matches"} for “${esc(q)}” across the whole week`, `${any} ${any === 1 ? "resultado" : "resultados"} para “${esc(q)}” en toda la semana`)) +
      (maybe ? ` <button type="button" class="clear" data-ven="${esc(maybe)}">${t("Did you mean", "¿Quisiste decir")} ${esc(VEN[maybe].name)}?</button>` : "") +
      ` <button type="button" class="clear" id="wclear">${t("Clear search", "Borrar búsqueda")}</button>`;
    if (msg && s.dataset.msg !== msg) { s.innerHTML = msg; s.dataset.msg = msg; }
    if (!msg) s.dataset.msg = "";
    $("#feedcta").hidden = !!(q || wVen);  // someone looking for one place gets the answer first
    renderPicks(!!day && !narrow);
    if (typeof syncHearts === "function") syncHearts();
  }
  const setCat = (c) => { wCat = c; document.querySelectorAll("#wchips .chip").forEach((x) => x.setAttribute("aria-pressed", x.dataset.c === c ? "true" : "false")); };
  $("#wsearching").addEventListener("click", (ev) => {
    if (ev.target.closest("#wclear")) { $("#wq").value = ""; filterWeek(); $("#wq").focus(); }
    if (ev.target.closest("#wallcats")) { setCat(""); filterWeek(); }
  });
  $("#days").addEventListener("click", (ev) => {
    const b = ev.target.closest(".day-tab"); if (!b) return;
    wDay = b.dataset.d;
    if ($("#wq").value) $("#wq").value = "";
    filterWeek();
  });
  $("#wchips").addEventListener("click", (ev) => {
    const b = ev.target.closest(".chip"); if (!b) return;
    setCat(b.dataset.c && b.dataset.c === wCat ? "" : b.dataset.c);  // a second click on an active type turns it off
    filterWeek();
  });
  $("#wven").addEventListener("change", (ev) => setVenue(ev.target.value));
  $("#week").addEventListener("click", (ev) => { // a venue's name on any event opens everything there this week
    const b = ev.target.closest("[data-ven]");
    if (b) { setVenue(b.dataset.ven); $("#wtools").scrollIntoView({ block: "start" }); $("#wven").focus({ preventScroll: true }); }
    if (ev.target.closest("#wvenclear")) { setVenue(""); $("#wven").focus({ preventScroll: true }); }
  });
  $("#wq").addEventListener("input", () => { if (wVen && $("#wq").value) { setVenue(""); } });  // a search covers every venue
  // What people look for, and what we don't have. Only the words, two seconds after they stop typing,
  // and nothing that looks like an email or a phone number.
  const noteSearch = (box, found) => { let wait, last = ""; $(box).addEventListener("input", () => { clearTimeout(wait); wait = setTimeout(() => {
    const s = $(box).value.trim().toLowerCase().slice(0, 40);
    if (s.length < 3 || s === last || /@|\d{4}/.test(s)) return;
    last = s; track(found() ? "site_search" : "search_none", { search_term: s });
  }, 2000); }); };
  noteSearch("#wq", () => $("#wnone").hidden);
  noteSearch("#q", () => !$("#grid .empty"));
  $("#wq").addEventListener("input", filterWeek);  // typing; "change" on blur only re-ran the same filter
  ["input", "change"].forEach((ev) => $("#wmin").addEventListener(ev, filterWeek));
  filterWeek();
  { // a venue's own link: pvgays.com/?venue=the-palm-cabaret-and-bar (a shortened name works too: ?venue=palm)
    const want = words((new URLSearchParams(location.search).get("venue") || "").replace(/-/g, " "));
    const k = want.length ? venOrder.find((x) => want.every((w) => x.split(" ").includes(w))) || guess(want) : "";
    if (k) { setVenue(k, true); addEventListener("load", () => $("#wtools").scrollIntoView({ block: "start" }), { once: true }); }
  }

  /* ---------- reasons to come back: tonight, your week, a friend's link, your calendar (2026-12-23) ---------- */
  // GA4 said 9 of 112 visitors ever came back, and the page itself kept showing the day it was built. Everything here
  // reads the visitor's own clock (Vallarta time) and their own phone; nothing is sent to us but a count.
  const track = (n, p) => { try { if (typeof gtag === "function") gtag("event", n, p || {}); } catch (e) { /* blocked */ } };
  const nowMin = () => { const d = PVT(), m = d.getUTCHours() * 60 + d.getUTCMinutes(); return m < 300 ? m + 1440 : m; }; // minutes into tonight
  const startMin = (e) => { const m = /^(\d\d):(\d\d)$/.exec(e.start_time || ""); return m ? +m[1] * 60 + +m[2] + (+m[1] < 6 ? 1440 : 0) : null; };
  const tillMin = (e) => { const m = startMin(e); return m == null ? null : e.till || m + 45; }; // week.py stays(): a show is worth walking to for 45 minutes, a party until it ends
  const nameOf = (e) => NAME[e.id] ? smallWords(dropVenue(NAME[e.id], e.venue)) : splitTitle(e.title, e.venue)[0];
  const linkOf = (e) => e.url || e.sources[0];
  const dayName = (iso) => { const d = parseISO(iso); return ES ? `${dowOf(d).toLowerCase()} ${d.getUTCDate()} de ${MONTHS[d.getUTCMonth()]}` : `${dowOf(d)}, ${fmtShort(d)}`; };
  const code = (id) => { let h = 5381; for (let i = 0; i < id.length; i++) h = ((h * 33) ^ id.charCodeAt(i)) >>> 0; return h.toString(36); }; // calendar_feed.py makes the same one
  const byCode = {}; WEEK.forEach((e) => { byCode[code(e.id)] = e; });
  const HEART = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.5S3.5 15.4 3.5 9.2A4.7 4.7 0 0 1 12 6.4a4.7 4.7 0 0 1 8.5 2.8C20.5 15.4 12 20.5 12 20.5Z"/></svg>';
  const T_NOW = CONFIG.today, W0 = days[0].iso, W6 = days[6].iso;

  // what they saved lives on their phone only; nights that have passed drop off
  const KEY = "pvg-saved";
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { saved = {}; }
  Object.keys(saved).forEach((id) => { if (!saved[id] || !saved[id].date || saved[id].date < T_NOW) delete saved[id]; });
  const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch (e) { /* private window: lasts until it closes */ } };
  const mine = () => Object.values(saved).sort((a, b) => a.date.localeCompare(b.date) || sortKey(a.start_time).localeCompare(sortKey(b.start_time)));
  const pack = (e) => ({ id: e.id, date: e.date, start_time: e.start_time || "", time_label: e.time_label || "", name: nameOf(e), venue: e.venue || "", address: e.address || "", url: linkOf(e) });
  const find = (id) => (wById[id] ? pack(wById[id]) : saved[id]);

  const act = (kind, id, label, icon) => `<button type="button" class="ax" data-${kind}="${esc(id)}">${icon || ""}${label}</button>`;
  const rowOf = (e, extra, why) => `<li>${timeBox(e.time_label)}<div><a class="tt" href="${esc(e.url || linkOf(e))}" target="_blank" rel="noopener">${esc(e.name || nameOf(e))}</a>
    ${why ? `<span class="hk">${esc(why)}</span>` : ""}<span class="tv">${esc(e.venue)}${e.lg ? ` · ${esc(e.lg)}` : ""}${extra ? ` · <i>${extra}</i>` : ""}</span></div>${svBtn(e.id, e.name || nameOf(e))}</li>`;

  /* first thing on the page: what is on this week that isn't on every week, by day, each with why. The weekday leads each
     row, and a midnight show says so in words: "12:00 AM, Friday 1" reads as Thursday night (2026-12-30) */
  const clock = (label) => ({ midnight: t("midnight", "12 noche"), noon: t("noon", "mediodía") })[String(label || "").toLowerCase()] || label || "";
  function specials() {
    const box = $("#specials"); if (!box) return;
    // the five, best first; when it is too late for one (tillMin, as below) the next best steps in, so Saturday isn't left with one row
    const cut = PVT().getTime(), at = (e, m = startMin(e)) => parseISO(e.date).getTime() + (m == null ? 1439 : m) * 6e4;
    // a stand-in is never a second bar night or party for the same day, as in the five themselves (2027-01-01)
    const rows = [...(CONFIG.specials || []), ...(CONFIG.specials_next || []).map((id) => ({ id, next: 1 }))].map((x) => ({ x, e: wById[x.id] }))
      .filter((r) => r.e && at(r.e, tillMin(r.e)) >= cut)
      .filter((r, i, all) => !r.x.next || !r.e.b || !all.slice(0, i).some((o) => o.e.b && o.e.date === r.e.date)).slice(0, 5).sort((a, b) => at(a.e) - at(b.e));
    if (!rows.length) { box.innerHTML = ""; box.style.minHeight = 0; return; }
    box.innerHTML = `<div class="tn ff"><div class="tn-h"><b>${t("Special this week", "Lo especial de la semana")}</b></div><ul class="el sp">${rows.map(({ x, e }) => {
      const d = addDays(parseISO(e.date), startMin(e) >= 1560 ? 1 : 0), name = ES ? nameOf(e) : x.t || nameOf(e); // 4 AM closes Friday night, and it is Saturday
      return `<li><div class="tm"><b>${esc(dowOf(d).slice(0, 3))}</b><small>${esc(clock(e.time_label))}</small></div><div><a class="tt" href="${esc(linkOf(e))}" target="_blank" rel="noopener">${esc(name)}</a>
        <span class="tv${e.lg ? " lg" : ""}">${[e.why ? `<i>${esc(e.why)}</i>` : "", esc(x.v || e.venue), esc(e.lg || "")].filter(Boolean).join(" · ")}</span></div>${svBtn(e.id, name)}</li>`; }).join("")}</ul></div>`;
  }

  /* then tonight: what you saved, then the day's three while they are ahead, each with its reason to go (the slides and the stories show the
     same three, 2027-01-01), then tonight's other specials, then the queerest things still to start */
  function tonight() {
    const box = $("#tonight"); if (!box) return;
    if (T_NOW > W6) { box.innerHTML = `<div class="tn"><p class="tn-m">${t("The new week goes up Sunday evening.", "La nueva semana se publica el domingo por la noche.")}</p></div>`; return; }
    const now = nowMin(), why = {};
    const pickList = (iso, at) => {
      const pk = Object.fromEntries(((CONFIG.day_picks || {})[iso] || []).map((p) => [p.id, p.top ? 2 : 1]));
      ((CONFIG.day_picks || {})[iso] || []).forEach((p) => { why[p.id] = p.hook; });
      const all = WEEK.filter((e) => e.date === iso && !e.service && startMin(e) != null && tillMin(e) >= at && (!e.mid || saved[e.id] || pk[e.id]));
      // e.w is picks.weight(): special, then one-off, then regular. Among equals, what is starting now beats what began a while ago
      const w = (e) => (saved[e.id] ? 1000000 : 0) + e.w + (pk[e.id] ? 100000 + pk[e.id] * 200 : 0) - (startMin(e) < at - 45 ? 50 : 0);
      const seen = new Set(), shows = new Set(), out = [];
      all.sort((a, b) => w(b) - w(a) || startMin(a) - startMin(b));
      // one bar night or party at most, what they saved aside; a second one only fills a box that has nothing else left tonight (2027-01-01)
      [false, true].forEach((full) => all.forEach((e) => {
        const v = e.venue.toLowerCase();
        if (out.length < 3 && !out.includes(e) && (saved[e.id] || (!seen.has(v) && !shows.has(e.show) && (full || !e.b || !out.some((o) => o.b))))) { seen.add(v); shows.add(e.show); out.push(e); }
      }));
      return { rows: out.sort((a, b) => b.tier - a.tier || startMin(a) - startMin(b) || a.id.localeCompare(b.id)), n: WEEK.filter((e) => e.date === iso).length }; // same count as the day tab it opens
    };
    let iso = T_NOW, got = T_NOW >= W0 ? pickList(T_NOW, now) : { rows: [], n: 0 }, live = true;
    if (!got.rows.length) { live = false; iso = T_NOW < W0 ? W0 : addDays(parseISO(T_NOW), 1).toISOString().slice(0, 10); got = pickList(iso, 0); }
    if (!got.rows.length) { box.innerHTML = ""; box.style.minHeight = 0; return; }
    const tomorrow = addDays(parseISO(T_NOW), 1).toISOString().slice(0, 10);
    const head = live ? (now >= 960 ? t("Tonight", "Esta noche") : t("Today", "Hoy")) : iso === tomorrow ? t("Tomorrow", "Mañana") : t("First up", "Lo primero");
    const when = (e) => {
      const bits = saved[e.id] ? [t("saved", "guardado")] : [];
      const m = live ? startMin(e) - now : 999;
      if (m < -45) bits.push(t("on now", "ahora mismo")); else if (m <= 0) bits.push(t("just started", "acaba de empezar")); else if (m <= 90) bits.push(t(`in ${m} min`, `en ${m} min`));
      return [esc(e.why || ""), bits.join(", ")].filter(Boolean).join(" · ");
    };
    box.innerHTML = `<div class="tn" data-day="${iso}"><div class="tn-h"><b>${head}</b><span>${esc(dayName(iso))}</span></div>
      <ul class="el">${got.rows.map((e) => rowOf(e, when(e), why[e.id])).join("")}</ul>
      <a class="tn-a" href="#week" data-goday="${iso}">${t(`See all ${got.n} events`, `Ver los ${got.n} eventos`)}</a></div>`;
  }

  /* your week */
  function myWeek() {
    const box = $("#myweek"), rows = mine(), pill = $("#mypill");
    box.hidden = !rows.length; pill.hidden = !rows.length;
    pill.innerHTML = `${HEART}${t("Your week", "Tu semana")} <b>${rows.length}</b>`;
    if (!rows.length) { box.innerHTML = ""; return; }
    let last = "";
    box.innerHTML = `<div class="mw"><div class="mw-h"><h3>${t("Your week", "Tu semana")}</h3><small>${t("Saved on this phone or computer. No account needed.", "Se guarda en este teléfono o computadora. Sin cuenta.")}</small></div>
      <ul class="el">${rows.map((e) => { const h = e.date !== last ? `<li class="dh">${esc(cap(dayName(e.date)))}</li>` : ""; last = e.date; return h + rowOf(e); }).join("")}</ul>
      <div class="axs">${INAPP ? "" : act("calall", "1", t("Add all to my calendar", "Agregar todo a mi calendario"))}${act("plan", "1", t("Send my week to a friend", "Mandar mi semana"))}</div></div>`;
  }
  function syncHearts() { if (!heartsReady) return; document.querySelectorAll("[data-sv]").forEach((b) => { const on = !!saved[b.dataset.sv]; b.setAttribute("aria-pressed", on); b.classList.toggle("on", on); }); }
  const sync = syncHearts;
  const redraw = () => { specials(); tonight(); myWeek(); sync(); };

  /* the note after a tap: what happened, and the next useful thing */
  let toastT = 0;
  function toast(msg, buttons) {
    const b = $("#toast"); b.innerHTML = `<span>${msg}</span>${buttons || ""}`; b.classList.add("on");
    clearTimeout(toastT); toastT = setTimeout(() => b.classList.remove("on"), buttons ? 7000 : 2800);
  }

  /* calendar: the real start time and no made-up end time, because listings rarely give one */
  const UA = navigator.userAgent || "", INAPP = /Instagram|FBAN|FBAV|FB_IAB/.test(UA), APPLE = /iPhone|iPad|Macintosh/.test(UA);
  const stamp = (e) => { // Vallarta is UTC-6 all year; "12am Friday" on the list means the end of Friday night
    if (!e.start_time) return null;
    const d = parseISO(e.date); d.setUTCMinutes(startMin(e) + 360);
    return d.toISOString().replace(/[-:]|\.\d+/g, "");
  };
  const icsEsc = (s) => String(s || "").replace(/([\\;,])/g, "\\$1").replace(/\n/g, "\\n");
  const ics = (list) => ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//PV Gays//pvgays.com//EN", "CALSCALE:GREGORIAN"].concat(...list.map((e) => {
    const s = stamp(e), day = e.date.replace(/-/g, "");
    return ["BEGIN:VEVENT", `UID:${e.id}@pvgays.com`, `DTSTAMP:${new Date().toISOString().replace(/[-:]|\.\d+/g, "")}`, s ? `DTSTART:${s}` : `DTSTART;VALUE=DATE:${day}`,
      `SUMMARY:${icsEsc(e.name)}`, `LOCATION:${icsEsc([e.venue, e.address, "Puerto Vallarta"].filter(Boolean).join(", "))}`, `DESCRIPTION:${icsEsc(t("Check with the venue before you go: ", "Confirma con el lugar antes de ir: ") + e.url)}`, "END:VEVENT"];
  }), "END:VCALENDAR").join("\r\n");
  function toCalendar(list) {
    track("add_calendar", { items: list.length });
    if (list.length > 1 || (APPLE && !INAPP)) {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([ics(list)], { type: "text/calendar;charset=utf-8" })); a.download = "pv-gays.ics";
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
      return;
    }
    const e = list[0], s = stamp(e), day = e.date.replace(/-/g, ""), next = addDays(parseISO(e.date), 1).toISOString().slice(0, 10).replace(/-/g, "");
    open("https://calendar.google.com/calendar/render?" + new URLSearchParams({ action: "TEMPLATE", text: e.name, dates: s ? `${s}/${s}` : `${day}/${next}`,
      location: [e.venue, e.address, "Puerto Vallarta"].filter(Boolean).join(", "), details: t("Check with the venue before you go: ", "Confirma con el lugar antes de ir: ") + e.url }), "_blank", "noopener");
  }

  /* sharing: a link that opens this page on that event, so the friend lands on the guide too */
  const shareUrl = (list) => `${location.origin}${location.pathname}?e=${list.map((e) => code(e.id)).join(".")}&utm_source=friend&utm_medium=share`;
  async function share(list) {
    const one = list.length === 1 ? list[0] : null, url = shareUrl(list);
    const text = one ? `${one.name}, ${[dayName(one.date), one.time_label, one.venue].filter(Boolean).join(", ")}` : t("My week in Vallarta", "Mi semana en Vallarta");
    track("share_event", { items: list.length });
    if (navigator.share) { try { await navigator.share({ title: "PV Gays", text, url }); } catch (e) { /* they closed it */ } return; }
    if (matchMedia("(pointer:coarse)").matches) { open("https://wa.me/?text=" + encodeURIComponent(`${text} ${url}`), "_blank", "noopener"); return; }
    try { await navigator.clipboard.writeText(`${text} ${url}`); toast(t("Link copied. Paste it to a friend.", "Enlace copiado. Pégaselo a alguien.")); }
    catch (e) { open("https://wa.me/?text=" + encodeURIComponent(`${text} ${url}`), "_blank", "noopener"); }
  }

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-sv],[data-cal],[data-sh],[data-calall],[data-plan],[data-saveall],[data-goday]"); if (!b) return;
    const d = b.dataset;
    if (d.goday) { if (wVen) setVenue(""); wDay = d.goday; if ($("#wq").value) $("#wq").value = ""; filterWeek(); sync(); return; } // the link itself scrolls
    ev.preventDefault();
    if (d.sv) {
      if (saved[d.sv]) { delete saved[d.sv]; toast(t("Taken off your week.", "Quitado de tu semana.")); }
      else {
        const e = find(d.sv); if (!e) return;
        saved[d.sv] = e; track("save_event", { event_name_saved: e.name, venue: e.venue });
        toast(t("Saved to your week.", "Guardado en tu semana."), act("cal", e.id, t("Add to calendar", "Al calendario")) + act("sh", e.id, t("Send to a friend", "Mandar a alguien")));
      }
      keep(); redraw();
    } else if (d.cal) { const e = find(d.cal); if (e) toCalendar([e]); }
    else if (d.sh) { const e = find(d.sh); if (e) share([e]); }
    else if (d.calall) toCalendar(mine());
    else if (d.plan) share(mine());
    else if (d.saveall) { incoming.forEach((e) => { saved[e.id] = pack(e); }); keep(); redraw(); toast(t("Saved to your week.", "Guardado en tu semana.")); }
  });

  /* keep it on the phone: asked once, on a second day, never inside Instagram or Facebook and never if already there */
  let installEvt = null;
  addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installEvt = e; });
  (() => {
    const K = "pvg-home"; let h;
    try { h = JSON.parse(localStorage.getItem(K) || "{}") || {}; } catch (e) { return; }
    if (h.done || INAPP || navigator.standalone || matchMedia("(display-mode: standalone)").matches) return;
    const today = new Date().toDateString(), returning = !!h.first && h.first !== today;
    if (!h.first) h.first = today;
    try { localStorage.setItem(K, JSON.stringify(h)); } catch (e) { return; }
    if (!returning || !matchMedia("(pointer:coarse)").matches) return;
    setTimeout(() => {
      const iOS = /iPhone|iPad/.test(UA);
      if (!iOS && !installEvt) return;
      h.done = 1; try { localStorage.setItem(K, JSON.stringify(h)); } catch (e) { /* private mode */ }
      track("home_screen_offer", { platform: iOS ? "ios" : "android" });
      if (iOS) { toast(t("Back again? Tap Share, then Add to Home Screen, and tonight is one tap away.", "¿De regreso? Toca Compartir y luego Agregar a inicio, y esta noche queda a un toque."), act("homeok", "1", t("Got it", "Entendido"))); clearTimeout(toastT); }
      else { toast(t("Back again? Keep tonight's picks on your home screen.", "¿De regreso? Deja los picks de esta noche en tu pantalla de inicio."), act("home", "1", t("Add it", "Agregar")) + act("homeok", "1", t("No thanks", "No, gracias"))); clearTimeout(toastT); }
    }, 4000);
  })();
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-home],[data-homeok]"); if (!b) return;
    ev.preventDefault(); $("#toast").classList.remove("on");
    if (b.dataset.home && installEvt) { installEvt.prompt(); track("home_screen_add", {}); installEvt = null; }
  });

  /* a friend's link: open on the event they sent; if the night has passed, say so and show tonight */
  const sent = (new URLSearchParams(location.search).get("e") || "").split(".").filter(Boolean);
  const incoming = sent.map((c) => byCode[c]).filter((e) => e && e.date >= T_NOW);
  if (sent.length) {
    const box = $("#fromfriend"); box.hidden = false;
    track("open_shared", { items: incoming.length });
    if (incoming.length) {
      wDay = incoming[0].date; filterWeek();
      let last = "";
      box.innerHTML = `<div class="tn ff"><div class="tn-h"><b>${t("A friend sent you this", "Te mandaron este plan")}</b></div><ul class="el">${incoming.map((e) => {
        const h = e.date !== last ? `<li class="dh">${esc(cap(dayName(e.date)))}</li>` : ""; last = e.date; return h + rowOf(pack(e)); }).join("")}</ul>
        <div class="axs">${act("saveall", "1", incoming.length > 1 ? t("Save all to my week", "Guardar todo en mi semana") : t("Save to my week", "Guardar en mi semana"))}${incoming.length === 1 ? act("cal", incoming[0].id, t("Add to calendar", "Al calendario")) : ""}</div></div>`;
    } else box.innerHTML = `<p class="tn-m">${t("The event your friend sent has passed. Here's what's on now.", "El evento que te mandaron ya pasó. Esto es lo que hay ahora.")}</p>`;
  }

  /* the picks in their own calendar app: subscribe once, a new week arrives every Sunday, no email and no account */
  (() => {
    const box = $("#feedcta"); if (!box) return;
    const f = `${(CONFIG.site_host || "pvgays.com")}/${ES ? "es/" : ""}picks.ics`;
    const ap = `<a class="ax" href="webcal://${f}" data-feed="apple">${t("iPhone or Mac calendar", "Calendario de iPhone o Mac")}</a>`;
    const go = `<a class="ax" href="https://calendar.google.com/calendar/u/0/r?cid=${encodeURIComponent("webcal://" + f)}" target="_blank" rel="noopener" data-feed="google">Google Calendar</a>`;
    box.innerHTML = `<div class="fc"><p><b>${t("Our three picks a day, in your calendar", "Nuestros tres de cada día, en tu calendario")}</b>${t("Subscribe once and a new week arrives every Sunday. No email, no account.", "Suscríbete una vez y cada domingo llega la semana nueva. Sin correo ni cuenta.")}</p><div class="axs">${APPLE ? ap + go : go + ap}</div></div>`;
    box.addEventListener("click", (ev) => { const a = ev.target.closest("[data-feed]"); if (a) track("subscribe_calendar", { app: a.dataset.feed }); });
  })();
  heartsReady = true;
  redraw();
  setInterval(() => { tonight(); sync(); }, 60000);
  // a phone keeps tabs open for days: when they come back on a new day, load the new day
  const wake = () => { if (document.visibilityState === "visible" && nightOf() !== T_NOW) location.reload(); };
  document.addEventListener("visibilitychange", wake); addEventListener("pageshow", (ev) => { if (ev.persisted) wake(); });

  /* ---------- new on the scene ---------- */
  const opened = (p) => { const m = String(p.label_en || p.label || "").match(/([A-Z][a-z]+) (\d{1,2}), (\d{4})/) || String(p.label_en || p.label || "").match(/([A-Z][a-z]+)() (\d{4})/);
    return m ? `${m[3]}-${String(EN_MONTHS.indexOf(m[1]) + 1).padStart(2, "0")}-${String(m[2] || 1).padStart(2, "0")}` : ""; };
  const newCut = addDays(ws, -274).toISOString().slice(0, 10);
  const fresh = (CONFIG.new_picks || []).filter((p) => byId[p.id] && opened(p) && opened(p) >= newCut).sort((a, b) => (opened(b) || "0").localeCompare(opened(a) || "0"));
  $("#newgrid").innerHTML = fresh.slice(0, fresh.length >= 6 ? 6 : Math.min(fresh.length, 3)).map((p) => { // full rows of three
    const e = byId[p.id];
    return `<article class="new"><span class="o">${esc(p.label)}</span><b>${esc(e.name)}</b><p>${esc(brief(e.description, 190))}</p>
      <div class="bot">${seahorses(e.score, "", true)}${srcLinks(e.sources, 1)}</div></article>`;
  }).join("");

  /* ---------- seahorse legend ---------- */
  // one meter, left to right: less queer to more queer
  $("#legend").innerHTML = CONFIG.tiers.slice().sort((a, b) => a.n - b.n).map((x) =>
    `<div class="tier t${x.n}"><i class="seg"></i>${seahorses(x.n, "", true)}<b>${esc(x.label)}</b><p>${esc(x.text)}</p></div>`).join("");
  $("#legend").insertAdjacentHTML("beforebegin", `<div class="meter-ends" aria-hidden="true"><span>← ${t("Less queer", "Menos queer")}</span><span>${t("More queer", "Más queer")} →</span></div>`);

  /* ---------- the directory ---------- */
  const order = CONFIG.sections;
  const counts = {};
  live.forEach((e) => (counts[e.section] = (counts[e.section] || 0) + 1));
  let active = "";
  $("#chips").innerHTML = [`<button class="chip" data-s="" aria-pressed="true">${t("Everything", "Todo")}<span class="c">${live.length}</span></button>`]
    .concat(order.filter((s) => counts[s]).map((s) => `<button class="chip" data-s="${esc(s)}" aria-pressed="false">${esc(L(s))}<span class="c">${counts[s]}</span></button>`)).join("");
  const hoodCount = {};
  live.forEach((e) => { if (e.area) hoodCount[e.area] = (hoodCount[e.area] || 0) + 1; });
  $("#hood").innerHTML += (CONFIG.areas || []).filter((a) => hoodCount[a]).map((a) => `<option value="${esc(a)}">${esc(L(a))} (${hoodCount[a]})</option>`).join("");
  $("#dir-kicker").textContent = CONFIG.dir_kicker;

  function card(e, more) {
    const area = e.area && !fz(e.address).includes(fz(e.area)) && !fz(e.address).includes(fz(L(e.area))) ? L(e.area) : "";
    const where = [e.venue_label && e.venue_label !== e.name ? e.venue_label : "", e.address, area].filter(Boolean).join(" · ");
    // a place (a beach, a village) is never "unconfirmed"; a business is, only with a reason a reader can check
    const placeLike = /\b(beach|playa|village|pueblo|island|isla|cove|waterfall|cascada|botanical|parque|park|malec[oó]n|plaza|bay|bah[ií]a)\b/i.test(e.name) &&
      !/\b(club|bar|hotel|restaurant|cantina|caf[eé]|spa|resort|grill|tours?)\b/i.test(e.name);
    const unvWhy = e.unv_reason || "";
    const tags = (e.obscure ? `<span class="tag cutt">${t("Deep cut", "Joya escondida")}</span>` : "") +
      (e.status === "unverified" && !placeLike && unvWhy ? `<button type="button" class="tag unv" aria-expanded="false" data-why="${esc(unvWhy)}">${t("Unconfirmed", "Sin confirmar")}</button>` : "") +
      (e.status === "moved" ? `<span class="tag unv">${t("Moved", "Se mudó")}</span>` : "");
    return `<article class="card${more ? " more" : ""}"><div class="top"><span class="sec">${esc(L(e.section))}</span>${seahorses(e.score, e.score_reason, true)}</div>
      <h4>${esc(e.name)}</h4>
      ${where ? `<div class="where">${esc(where)}</div>` : ""}${e.when ? `<div class="when">${esc(e.when)}</div>` : ""}
      ${e.day_pass ? `<div class="dp">${esc(e.day_pass)}</div>` : ""}
      ${e.nights && e.nights.length ? `<div class="nights"><b>${t("Regular nights", "Noches fijas")}</b> ${esc(e.nights.join(" · "))}</div>` : ""}
      <p>${esc(brief(e.description, 230))}</p>${ownLinks(e)}
      <div class="foot">${tags}${srcLinks(e.sources, 2)}</div></article>`;
  }
  const DIR_CAP = 6, openSecs = new Set();
  function render() {
    const q = $("#q").value.trim().toLowerCase(), hood = $("#hood").value, min = +$("#minsh").value;
    const deep = $("#deeponly").checked;
    const rows = live.filter((e) => (!active || e.section === active) && (!hood || e.area === hood) && e.score >= min &&
      (!deep || e.obscure) &&
      (!q || [e.name, e.description, e.when, e.neighborhood, e.area, L(e.area), e.day_pass, e.address, e.section, L(e.section), e.subcategory, (e.nights || []).join(" ")].join(" ").toLowerCase().includes(q)));
    // within a section: places hosting this week's picks first, then the queerest, then the busiest this week (round 9)
    // a place that hasn't opened yet follows the open ones in its section (round-10 review: The Connie, opening spring 2027, sat in the top six)
    rows.sort((a, b) => order.indexOf(a.section) - order.indexOf(b.section) || !!a.opening - !!b.opening || (b.hot || 0) - (a.hot || 0) || b.score - a.score ||
      (b.wk || 0) - (a.wk || 0) || (a.status === "unverified") - (b.status === "unverified") || a.name.localeCompare(b.name));
    // Every card shows (no folds), grouped by section under a heading, with a jump index on top (round 5: 809 cards
    // in one run had no way to get to boats or beaches without scrolling the whole lot)
    const secs = order.filter((s) => rows.some((e) => e.section === s));
    // Desktop shows each section's strongest cards and a button for the rest (round-8 review: the directory was 69% of the
    // page and 287 one-seahorse places sat in it). Any filter or search shows every match. Phones keep the full sideways row.
    const filtered = !!(q || hood || min || deep || active);
    const sid = (s) => "dir-s" + order.indexOf(s);
    // one chip row: the section chips above filter, so the separate jump list is gone (round-9 review: two identical rows)
    if (filtered) document.getElementById("directory").classList.add("open");  // a phone fold never hides what you asked for
    $("#grid").innerHTML = !rows.length ? `<div class="empty">${t("Nothing matches. Loosen a filter.", "Nada coincide. Quita algún filtro.")}</div>`
      : secs.length > 1 ? secs.map((s) => { const rs = rows.filter((e) => e.section === s);
          // phones: each section is one sideways row, every card still on the page (round-7 review: 78% of the phone page was directory)
          return `<h3 class="dir-h" id="${sid(s)}"><b>${esc(L(s))}</b><span>${rs.length}</span>${rs.length > 1 ? `<em class="swipe">${t("swipe", "desliza")} →</em>` : ""}<a href="#directory">${t("All sections ↑", "Secciones ↑")}</a></h3>` +
            (s === "Women, trans & nonbinary" ? `<p class="dir-lz">${LZ_LINK}</p>` : "") +
            `<div class="dir-row${openSecs.has(s) ? " open" : ""}">${rs.map((e, i) => card(e, !filtered && i >= DIR_CAP)).join("")}</div>` +
            (!filtered && rs.length > DIR_CAP && !openSecs.has(s) ? `<button type="button" class="dir-more" data-s="${esc(s)}">${t(`Show all ${rs.length} in ${esc(L(s))}`, `Ver los ${rs.length} de ${esc(L(s))}`)}</button>` : ""); }).join("")
      : rows.map(card).join("");
  }
  $("#chips").addEventListener("click", (ev) => {
    const b = ev.target.closest(".chip"); if (!b) return;
    active = b.dataset.s;
    document.querySelectorAll("#chips .chip").forEach((c) => c.setAttribute("aria-pressed", c === b ? "true" : "false"));
    render();
  });
  ["#q", "#hood", "#minsh", "#deeponly"].forEach((s) => $(s).addEventListener("input", render));
  $("#grid").addEventListener("click", (ev) => { const mb = ev.target.closest(".dir-more"); if (mb) { openSecs.add(mb.dataset.s); render(); } });
  $("#grid").addEventListener("click", (ev) => { // "Unconfirmed" opens its reason in place
    const pc = ev.target.closest(".card p"); if (pc && !ev.target.closest("a,button")) pc.closest(".card").classList.toggle("open"); // phones: tap a clipped blurb to read it all
    const t = ev.target.closest(".tag.unv[data-why]"); if (!t) return;
    const card = t.closest(".card"), had = card.querySelector(".unv-why");
    if (had) { had.remove(); t.setAttribute("aria-expanded", "false"); return; }
    const p = document.createElement("p"); p.className = "unv-why"; p.textContent = t.dataset.why;
    card.querySelector(".foot").before(p); t.setAttribute("aria-expanded", "true");
  });
  render();

  /* ---------- deep cuts: numbered, each with why it's here ---------- */
  $("#deepgrid").innerHTML = CONFIG.deep_picks.filter((p) => byId[p.id] && byId[p.id].kind !== "history").map((p, k) => {
    const e = byId[p.id];
    // a sentence that shares three telling words (or numbers) with the headline, or half its words, is a repeat
    const toks = (x) => new Set(fz(x).split(" ").filter((w) => w.length > 4 || /^\d{2,}$/.test(w)));
    const said = toks(p.why + " " + e.name);
    const fresh = (String(e.description || "").match(/[^.!?]+[.!?]+(\s|$)/g) || []).filter((sn) => {
      const w = [...toks(sn)], sh = w.filter((x) => said.has(x)).length;
      return !(sh >= 3 || (w.length && sh / w.length >= 0.45));
    }).join("").trim();
    const det = brief(fresh, 210);
    return `<article class="cut"><span class="n">${String(k + 1).padStart(2, "0")}</span><div><h4>${esc(e.name)}</h4>
      <p class="why">${esc(p.why)}</p>${det ? `<p class="det">${esc(det)}</p>` : ""}<div class="row">${seahorses(e.score)}${srcLinks(e.sources, 2)}</div></div></article>`;
  }).join("");

  /* ---------- the season calendar ---------- */
  const upcoming = (e) => (e.kind === "annual_event" || e.kind === "dated_event" || e.season) && e.status !== "closed" && e.status !== "moved" && e.status !== "dormant" &&
    e.date_start && (e.date_end || e.date_start) >= CONFIG.week_start;
  const ann = DATA.filter(upcoming).sort((a, b) => a.date_start.localeCompare(b.date_start));
  let cal = "", lastM = "";
  for (const e of ann) {
    const d = parseISO(e.date_start), m = `${cap(MONTHS[d.getUTCMonth()])} ${d.getUTCFullYear()}`;
    if (m !== lastM) { cal += `<div class="cal-m">${m}</div>`; lastM = m; }
    const end = e.date_end && e.date_end !== e.date_start ? `<br>${t("to", "al")} ${fmtShort(parseISO(e.date_end))}` : "";
    cal += `<div class="cal-i"><div class="d">${fmtShort(d)}${end}</div><div><h4>${esc(e.name)}</h4><p>${esc(e.description)}</p><div class="row">${seahorses(e.score)}${srcLinks(e.sources, 2)}</div></div></div>`;
  }
  const MO = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
  const moMatch = (w) => String(w || "").match(/\b(early|mid|late)?[- ]?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b/i);
  const moKey = (w) => { // calendar order, starting from this month; undated last
    const m = moMatch(w); if (!m) return 99;
    const i = (MO.indexOf(m[2].toLowerCase()) - new Date(CONFIG.today || Date.now()).getMonth() + 12) % 12;
    return i + ({ early: 0, mid: 0.3, late: 0.6 }[(m[1] || "").toLowerCase()] ?? 0.3);
  };
  const tba = DATA.filter((e) => e.kind === "annual_event" && e.status === "active" && !upcoming(e) && !e.just_past).sort((a, b) => moKey(a.when_en || a.when) - moKey(b.when_en || b.when) || b.score - a.score || a.name.localeCompare(b.name));
  if (tba.length) {
    const gutter = (w) => { // a short label for the date column; the full note goes in the body
      const m = moMatch(w);
      if (m && ES) return `${m[1] ? { early: "inicios de", mid: "mediados de", late: "fines de" }[m[1].toLowerCase()] + " " : ""}${["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"][MO.indexOf(m[2].toLowerCase())]}`;
      return m ? `${m[1] ? m[1] + " " : ""}${m[2]}` : t("TBA", "Por confirmar");
    };
    cal += `<div class="cal-m">${t("Every year, next date not posted yet", "Cada año, todavía sin fecha nueva")}</div>` + tba.map((e) => `<div class="cal-i"><div class="tba">${esc(gutter(e.when_en || e.when))}</div>
      <div><h4>${esc(e.name)}</h4>${e.when ? `<div class="wh">${esc(e.when)}</div>` : ""}<p>${esc(e.description)}</p><div class="row">${seahorses(e.score)}${srcLinks(e.sources, 2)}</div></div></div>`).join("");
  }
  $("#cal").innerHTML = cal;
  const calHeads = () => { // a month heading shows only while one of its events does
    let head = null, seen = false;
    [...$("#cal").children].forEach((el) => {
      if (el.classList.contains("cal-m")) { if (head) head.hidden = !seen; head = el; seen = false; } else if (!el.hidden) seen = true;
    });
    if (head) head.hidden = !seen;
  };
  calHeads();

  /* ---------- months at a glance: what the venues have already booked, from the day after this week to four months out ---------- */
  const AH = (CONFIG.ahead || {}).months || [];
  if (AH.length) {
    const ahMonth = (m) => { const [y, mo] = m.ym.split("-").map(Number); return { y, mo }; };
    const dayList = (dates) => { // "Jan 4, 7, 9" / "4, 7, 9 ene"
      const d0 = parseISO(dates[0]), mon = MONTHS[d0.getUTCMonth()].slice(0, 3), ds = dates.map((x) => +x.slice(8)).join(", ");
      return ES ? `${ds} ${mon}` : `${cap(mon)} ${ds}`;
    };
    const range = (a, b) => (a === b ? fmtShort(parseISO(a)) : `${fmtShort(parseISO(a))} ${t("to", "al")} ${fmtShort(parseISO(b))}`);
    const ahTab = (k) => {
      const m = AH[k], { mo, y } = ahMonth(m);
      return `<button class="ah-tab" role="tab" type="button" data-k="${k}" aria-selected="${k === 0}"><b>${m.from ? t(`Rest of ${cap(MONTHS[mo - 1])}`, `Lo que queda de ${MONTHS[mo - 1]}`) : cap(MONTHS[mo - 1])}</b>` +
        `<span>${m.big.length ? `${m.big.length} ${t("big dates", "fechas grandes")} · ` : ""}${m.oneoff.length} ${t("set nights", "con fecha")} · ${m.weekly.length} ${t("weekly", "semanales")}</span></button>`;
    };
    const ahBody = (k) => {
      const m = AH[k], { mo, y } = ahMonth(m), mname = cap(MONTHS[mo - 1]);
      let h = "";
      if (m.big.length) {
        h += `<h3 class="ah-h">${t("Big dates", "Fechas grandes")}</h3><div class="ah-big">` + m.big.map((b) =>
          `<a class="ah-big-i" href="${esc(b.url)}" target="_blank" rel="noopener"><span class="d">${range(b.date_start, b.date_end)}</span><b>${esc(b.name)}</b></a>`).join("") + `</div>`;
      }
      // what happens on set nights comes before what runs every week, here as everywhere on the site (2026-12-31)
      if (m.oneoff.length) {
        h += `<h3 class="ah-h">${t("Booked for set nights", "Con fecha fija")}</h3><ul class="ah-runs">` + m.oneoff.map((o) =>
          `<li class="ah-run"><span class="d">${dayList(o.dates)}</span><span><a href="${esc(o.url)}" target="_blank" rel="noopener">${esc(splitTitle(o.title, o.venue)[0])}</a>` +
          `<span class="vn2">${esc(o.venue)}${o.times.length > 1 && o.at ? o.at.map(([tm, ds]) => " · " + esc(tm) + ": " + dayList(ds)).join("") : o.times.length ? " · " + esc(o.times[0]) : ""}</span></span></li>`).join("") + `</ul>`;
      }
      if (m.weekly.length) {
        h += `<h3 class="ah-h">${t(`Every week in ${mname}`, `Cada semana de ${MONTHS[mo - 1]}`)}</h3>` +
          `<p class="ah-note">${t("Each one is on its venue's or GayGuide Vallarta's calendar on every, or all but one, of that weekday's dates this month.",
            "Cada uno aparece en el calendario del lugar o de GayGuide Vallarta en todas, o todas menos una, de las fechas de ese día este mes.")}</p><div class="ah-wk">` +
          DOW.map((dn, wd) => {
            const items = m.weekly.filter((w) => w.wd === wd);
            return `<div class="ah-day"><h4>${dn}</h4>` + (items.length ? items.map((w) =>
              `<a class="ah-wk-i" href="${esc(w.url)}" target="_blank" rel="noopener" title="${esc(t(`Listed ${w.listed} of ${w.of} ${dn}s`, `En ${w.listed} de ${w.of} ${dn.toLowerCase()}`))}"><span class="tm">${esc(w.time_label)}</span><b>${esc(splitTitle(w.title, w.venue)[0])}</b><span class="vn2">${esc(w.venue)}</span></a>`).join("")
              : `<p class="ah-note">${t("Nothing weekly listed yet.", "Nada semanal todavía.")}</p>`) + `</div>`;
          }).join("") + `</div>`;
      }
      h += `<p class="ah-src">${t(`From the venues' own calendars (The Palm Cabaret, Coco Cabaret) and GayGuide Vallarta's, read ${fmtShort(parseISO(CONFIG.ahead.built))}. Shows can still change, so check the venue's page before you book.`,
        `De los calendarios de los propios lugares (The Palm Cabaret, Coco Cabaret) y el de GayGuide Vallarta, leídos el ${fmtShort(parseISO(CONFIG.ahead.built))}. Los shows pueden cambiar, así que revisa la página del lugar antes de reservar.`)}</p>`;
      return h;
    };
    $("#ahtabs").innerHTML = AH.map((m, k) => ahTab(k)).join("");
    $("#ahbody").innerHTML = ahBody(0);
    $("#ahtabs").addEventListener("click", (ev) => {
      const b = ev.target.closest(".ah-tab"); if (!b) return;
      document.querySelectorAll(".ah-tab").forEach((x) => x.setAttribute("aria-selected", x === b ? "true" : "false"));
      $("#ahbody").innerHTML = ahBody(+b.dataset.k);
    });
  } else {
    $("#ahead").hidden = true;
  }

  /* ---------- history + last call ---------- */
  const hist = DATA.filter((e) => e.kind === "history").sort((a, b) => (a.year || 9999) - (b.year || 9999));
  $("#hist").innerHTML = hist.map((e) => {
    const y = e.year_label || e.when || "";
    return `<div class="hi"><div class="y${y.length > 6 ? " sm" : ""}">${esc(y)}</div><div><h4>${esc(e.name)}</h4><p>${esc(e.description)}</p>${srcLinks(e.sources, 2)}</div></div>`;
  }).join("");
  const closedYear = (e) => {
    // a phone number is not a year ("(322) 224-1974"), and neither is the year a place opened ("opened in 2009")
    const tx = String(e.description_en || e.description || "").replace(/\(?\d{3}\)?[\s.-]*\d{3}[\s.-]\d{4}/g, "")
      .replace(/\b(?:open\w*|found\w*|start\w*|launch\w*|since|began)\b\D{0,20}?(?:19|20)\d\d/gi, "");
    const m = tx.match(/(?:clos\w*|ended|shut\w*|seized|until|to)\D{0,30}?((?:19|20)\d\d)(s?)/i) || tx.match(/((?:19|20)\d\d)(s?)(?!.*(?:19|20)\d\d)/);
    return m ? m[1] + (m[2] || "") : "";
  };
  const lastYear = (e) => (e.status === "dormant" ? String(e.last_heard || "").match(/(?:19|20)\d\d/) : closedYear(e).match(/(?:19|20)\d\d/)) || ["0"];
  const closed = DATA.filter((e) => (e.status === "closed" || e.status === "dormant") && e.kind !== "history")
    .sort((a, b) => +lastYear(b)[0] - +lastYear(a)[0] || a.name.localeCompare(b.name));
  $("#closed").innerHTML = closed.map((e) => e.status === "dormant"
    ? `<div class="hi"><div class="y dim">${esc(e.last_heard || t("Quiet", "Sin noticias"))}</div>
    <div><h4>${esc(e.name)}</h4>${e.last_heard ? `<p class="lh">${t(`Quiet since ${esc(e.last_heard)}.`, `Sin actividad desde ${esc(e.last_heard)}.`)}</p>` : `<p class="lh">${t("No recent activity.", "Sin actividad reciente.")}</p>`}<p>${esc(e.description)}</p>${srcLinks(e.sources, 2)}</div></div>`
    : `<div class="hi"><div class="y${closedYear(e) ? "" : " dim"}">${esc(closedYear(e) || t("Closed", "Cerró"))}</div>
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

  /* ---------- phones fold the long reference sections ---------- */
  // Round-9 review: the phone page was 80,000 px tall and the season calendar alone 18,034. On phones each long section
  // shows its opening stretch (the nearest months, the first places) with a button for the rest; a link into one, a
  // directory filter or a search opens it. Desktop is unchanged.
  const FOLD = { everyday: 1800, directory: 3200, deep: 2200, ahead: 2200, calendar: 2000, history: 1400, sources: 1200 };
  Object.entries(FOLD).forEach(([id, h]) => {
    const s = document.getElementById(id); if (!s) return;
    s.classList.add("pf"); s.style.setProperty("--pf", h + "px");
    const nm = (s.querySelector(".shead h2") || {}).textContent || "";
    s.insertAdjacentHTML("beforeend", `<button type="button" class="pf-more" aria-label="${esc(t("Show all of ", "Ver todo: ") + nm)}">${t("Show the rest", "Ver el resto")}</button>`);
  });
  const pfOpen = (el) => { const s = el && el.closest ? el.closest(".s.pf") : null; if (s) s.classList.add("open"); };
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest(".pf-more"); if (b) pfOpen(b);
    const a = ev.target.closest('a[href^="#"]');
    if (a && a.getAttribute("href").length > 1) { try { pfOpen(document.querySelector(a.getAttribute("href"))); } catch (e) { /* not a selector */ } }
  });
  if (location.hash.length > 1) { try { pfOpen(document.querySelector(location.hash)); } catch (e) { /* not a selector */ } }

  /* ---------- back to top, once the hero is out of view ---------- */
  const tt = $("#totop");
  let lastY = scrollY; // only while scrolling back up, so it never sits on top of what you're reading
  addEventListener("scroll", () => { tt.classList.toggle("on", scrollY < lastY - 2 && scrollY > innerHeight * 1.2); lastY = scrollY; }, { passive: true });
})();
