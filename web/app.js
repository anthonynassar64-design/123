/* ============================================================
   FormulaBase — single-page client (vanilla JS, no build step)
   ============================================================ */

/* ---------- tiny DOM helper ---------- */
function h(tag, attrs, ...children) {
  const e = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === "class") e.className = v;
      else if (k === "html") e.innerHTML = v;
      else if (k === "onclick") e.addEventListener("click", v);
      else if (k === "oninput") e.addEventListener("input", v);
      else if (k === "onchange") e.addEventListener("change", v);
      else if (k === "onsubmit") e.addEventListener("submit", v);
      else e.setAttribute(k, v);
    }
  }
  const add = (c) => {
    if (c == null || c === false) return;
    if (Array.isArray(c)) c.forEach(add);
    else if (c instanceof Node) e.appendChild(c);
    else e.appendChild(document.createTextNode(String(c)));
  };
  children.forEach(add);
  return e;
}
const $ = (s, r = document) => r.querySelector(s);

async function api(path, opts) {
  const res = await fetch(path, opts);
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  return res.json();
}
let _CATEGORIES = null;
async function getCategories() {
  if (!_CATEGORIES) { try { _CATEGORIES = (await api("/api/categories")).categories; } catch (e) { _CATEGORIES = []; } }
  return _CATEGORIES;
}
function categoryById(list, id) { return (list || []).find((c) => c.id === id) || null; }
function categoryFields(cat) {
  const f = cat && cat.fields ? cat.fields : {};
  return { ph: f.ph !== false, spf: f.spf === true, viscosity: f.viscosity !== false };
}
const BASF_SIMULATOR_URL = "https://www.sunscreensimulator.basf.com/";
function setMain(node) {
  const m = $("#main");
  m.innerHTML = "";
  m.appendChild(node);
  window.scrollTo(0, 0);
}
function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);
const money = (v, c) => (v == null ? "—" : `${(c === "USD" || !c) ? "$" : ""}${Number(v).toFixed(2)}${c && c !== "USD" ? " " + c : ""}`);
const pct = (v) => (v == null ? "—" : `${Math.round(v)}%`);

/* ---------- shared renderers ---------- */
function statusBadge(s) { return h("span", { class: "badge " + (s || "") }, cap((s || "").replace(/_/g, " "))); }
function chip(text, cls) { return h("span", { class: "chip " + (cls || "") }, text); }
function chips(list, cls) { return h("div", { class: "chips" }, (list || []).map((t) => chip(t, cls))); }

function scoreRing(score) {
  let color = "var(--accent)";
  if (score < 70) color = "var(--muted)";
  else if (score < 88) color = "var(--amber)";
  const ring = h("div", { class: "score-ring" },
    h("div", { class: "inner" },
      h("div", { class: "sv", style: `color:${color}` }, String(score)),
      h("div", { class: "sl" }, "match")));
  ring.style.background = `conic-gradient(${color} ${score * 3.6}deg, var(--line) 0)`;
  return ring;
}

/* ---------- compare state (in-memory) ---------- */
const compare = { ids: new Set(), cache: {} };
function inCompare(id) { return compare.ids.has(id); }
function toggleCompare(summary) {
  const id = summary.id;
  if (compare.ids.has(id)) { compare.ids.delete(id); delete compare.cache[id]; }
  else {
    if (compare.ids.size >= 4) { alert("Compare up to 4 formulas at once."); return; }
    compare.ids.add(id); compare.cache[id] = summary;
  }
  updateCompareCount();
}
function updateCompareCount() { $("#compare-count").textContent = compare.ids.size ? compare.ids.size : ""; }
function compareBtn(summary) {
  const on = inCompare(summary.id);
  return h("button", {
    class: "btn sm" + (on ? " primary" : ""),
    onclick: (ev) => { ev.stopPropagation(); toggleCompare(summary); render(); },
  }, on ? "✓ In compare" : "+ Compare");
}

/* ============================================================
   Dashboard
   ============================================================ */
async function viewDashboard() {
  const s = await api("/api/stats");
  const wrap = h("div");
  wrap.appendChild(h("div", { class: "page-head" },
    h("div", { class: "eyebrow" }, "Overview"),
    h("h1", null, "Formulation knowledge base"),
    h("p", null, "Search, compare, and get explainable recommendations across your preloaded base formulas, raw materials, and actives.")));

  wrap.appendChild(h("div", { class: "tiles" },
    tile("Formulas", s.formulas, `${(s.by_status.approved || 0)} approved`),
    tile("Raw materials", s.raw_materials, `${s.actives} with active profiles`, true),
    tile("Actives", s.actives, "performance-tagged"),
    tile("Suppliers", s.suppliers, "in directory")));

  const total = s.formulas || 1;
  const colors = { approved: "var(--accent)", in_review: "var(--amber)", draft: "var(--faint)", archived: "#cfc6b3" };
  const bar = h("div", { class: "statusbar" });
  const legend = h("div", { class: "legend" });
  Object.entries(s.by_status).forEach(([k, v]) => {
    bar.appendChild(h("i", { style: `width:${(v / total) * 100}%;background:${colors[k] || "var(--muted)"}` }));
    legend.appendChild(h("span", { style: `--dot:${colors[k] || "var(--muted)"}` }, `${cap(k.replace(/_/g, " "))} · ${v}`));
  });
  wrap.appendChild(h("div", { class: "panel" },
    h("div", { class: "panel-head" }, h("h2", null, "Library status"),
      h("span", { class: "hint" }, `avg completeness ${s.avg_completeness}%`)),
    h("div", { class: "panel-body" }, bar, legend)));

  const rows = s.recent.map((f) => h("tr", { class: "clickable", onclick: () => go(`/formula/${f.id}`) },
    h("td", { class: "code-cell" }, f.code),
    h("td", null, f.name),
    h("td", null, h("span", { class: "subtle" }, `${cap(f.product_type || "")} · ${f.system_type || ""}`)),
    h("td", { class: "r num" }, (f.completeness_score ?? "—") + ""),
    h("td", null, statusBadge(f.status))));

  // Your projects
  const projBody = h("div", { class: "panel-body" });
  if (s.recent_projects && s.recent_projects.length) {
    const pgrid = h("div", { class: "proj-grid" });
    s.recent_projects.forEach((p) => pgrid.appendChild(
      h("div", { class: "proj-card", onclick: () => go(`/project/${p.id}`) },
        h("div", { class: "pc-top" }, h("h3", null, p.name), statusBadge(p.status)),
        p.description ? h("div", { class: "pc-desc" }, p.description) : h("div", { class: "pc-desc subtle" }, "No description"),
        h("div", { class: "pc-meta" }, h("span", null, `${p.item_count} formula${p.item_count === 1 ? "" : "s"}`)))));
    projBody.appendChild(pgrid);
  } else {
    projBody.appendChild(h("div", { class: "subtle" }, "No projects yet. Create one to start saving candidate formulas, your brief, and notes."));
  }
  wrap.appendChild(h("div", { class: "panel" },
    h("div", { class: "panel-head" }, h("h2", null, "Your projects"),
      h("button", { class: "btn ghost sm", onclick: () => openProjectCreate() }, "+ New project")),
    projBody));
  wrap.appendChild(h("div", { class: "panel" },
    h("div", { class: "panel-head" }, h("h2", null, "Recently updated"),
      h("button", { class: "btn ghost sm", onclick: () => go("/formulas") }, "View all →")),
    h("div", { class: "panel-body table-wrap" },
      h("table", { class: "grid" },
        h("thead", null, h("tr", null, h("th", null, "Code"), h("th", null, "Name"),
          h("th", null, "Type"), h("th", { class: "r" }, "Complete"), h("th", null, "Status"))),
        h("tbody", null, rows)))));
  setMain(wrap);
}
function tile(label, value, sub, amber) {
  return h("div", { class: "tile" + (amber ? " amber" : "") },
    h("div", { class: "t-label" }, label),
    h("div", { class: "t-value num" }, value == null ? "—" : value),
    h("div", { class: "t-sub" }, sub));
}

/* ============================================================
   Formula directory
   ============================================================ */
let dirState = { q: "", product_type: "", system_type: "", status: "", sort: "name" };
async function viewFormulas() {
  const meta = await api("/api/meta");
  const wrap = h("div");
  wrap.appendChild(h("div", { class: "page-head" },
    h("div", { class: "eyebrow" }, "Directory"), h("h1", null, "Formulas")));

  const sel = (label, key, options) => h("label", { class: "field" }, h("span", null, label),
    h("select", { onchange: (e) => { dirState[key] = e.target.value; loadRows(); } },
      [h("option", { value: "" }, "All"), ...options.map((o) => {
        const opt = h("option", { value: o }, cap(String(o).replace(/_/g, " ")));
        if (dirState[key] === o) opt.selected = true;
        return opt;
      })]));

  wrap.appendChild(h("div", { class: "toolbar" },
    h("label", { class: "field grow" }, h("span", null, "Search"),
      h("input", { type: "text", placeholder: "Code, name, type…", value: dirState.q,
        oninput: debounce((e) => { dirState.q = e.target.value; loadRows(); }, 220) })),
    sel("Product type", "product_type", meta.product_types),
    sel("System", "system_type", meta.system_types),
    sel("Status", "status", ["approved", "in_review", "draft", "archived"]),
    h("label", { class: "field" }, h("span", null, "Sort"),
      h("select", { onchange: (e) => { dirState.sort = e.target.value; loadRows(); } },
        ["name", "completeness", "cost", "naturalness"].map((o) => {
          const opt = h("option", { value: o }, cap(o)); if (dirState.sort === o) opt.selected = true; return opt;
        })))));

  const tableHost = h("div", { class: "panel" });
  wrap.appendChild(tableHost);
  setMain(wrap);

  async function loadRows() {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(dirState)) if (v) qs.set(k, v);
    const data = await api("/api/formulas?" + qs.toString());
    tableHost.innerHTML = "";
    tableHost.appendChild(h("div", { class: "panel-head" },
      h("h2", null, "Base formulas"), h("span", { class: "hint" }, `${data.count} shown`)));
    if (!data.results.length) { tableHost.appendChild(h("div", { class: "empty" }, "No formulas match these filters.")); return; }
    const rows = data.results.map((f) => h("tr", { class: "clickable", onclick: () => go(`/formula/${f.id}`) },
      h("td", { class: "code-cell" }, f.code),
      h("td", null, h("div", null, f.name), h("div", { class: "subtle" }, (f.claims || []).slice(0, 3).join(" · "))),
      h("td", null, h("span", { class: "subtle" }, cap(f.product_type || ""))),
      h("td", { class: "mono subtle" }, f.system_type || "—"),
      h("td", { class: "r num" }, pct(f.natural_origin_pct)),
      h("td", { class: "r num" }, money(f.cost_per_kg, f.cost_currency)),
      h("td", { class: "r num" }, (f.completeness_score ?? "—") + ""),
      h("td", null, statusBadge(f.status)),
      h("td", null, h("div", { class: "cmp-btn-wrap" }, compareBtn(f), projectBtn(f.id)))));
    tableHost.appendChild(h("div", { class: "panel-body table-wrap" },
      h("table", { class: "grid" },
        h("thead", null, h("tr", null,
          h("th", null, "Code"), h("th", null, "Name / claims"), h("th", null, "Type"),
          h("th", null, "System"), h("th", { class: "r" }, "Natural"), h("th", { class: "r" }, "Cost/kg"),
          h("th", { class: "r" }, "Complete"), h("th", null, "Status"), h("th", null, ""))),
        h("tbody", null, rows))));
  }
  loadRows();
}

/* ============================================================
   Guided Finder
   ============================================================ */
// Reusable brief form. Returns { node, readBrief, reset }. opts.onRun(brief) fires
// when the user clicks Recommend; opts.initialBrief pre-fills the form.
function buildFinder(meta, opts = {}) {
  const initial = opts.initialBrief || {};
  const claims = new Set(initial.claims || []);
  const free = new Set(initial.free_from || []);
  const opt = (v) => h("option", { value: v }, cap(String(v).replace(/_/g, " ")));
  const blank = () => h("option", { value: "" }, "—");

  const sysSel = h("select", null, [blank(), ...meta.system_types.map(opt)]);
  const ptSel = h("select", null, [blank(), ...meta.product_types.map(opt)]);
  const skinSel = h("select", null, [blank(), ...meta.skin_types.map(opt)]);
  const texSel = h("select", null, [blank(), ...meta.textures.map(opt)]);
  const sysReq = h("input", { type: "checkbox" });
  const phMin = h("input", { type: "number", step: "0.1", placeholder: "min" });
  const phMax = h("input", { type: "number", step: "0.1", placeholder: "max" });
  const costMax = h("input", { type: "number", step: "0.1", placeholder: "max $/kg" });
  const natMin = h("input", { type: "number", step: "1", placeholder: "min %" });
  const reqInci = h("input", { type: "text", placeholder: "e.g. Niacinamide, Squalane" });

  // pre-fill
  ptSel.value = initial.product_type || ""; sysSel.value = initial.system_type || "";
  skinSel.value = initial.skin_type || ""; texSel.value = initial.texture || "";
  sysReq.checked = initial.system_type_required != null ? !!initial.system_type_required : true;
  if (initial.ph_min != null) phMin.value = initial.ph_min;
  if (initial.ph_max != null) phMax.value = initial.ph_max;
  if (initial.cost_max != null) costMax.value = initial.cost_max;
  if (initial.naturalness_min != null) natMin.value = initial.naturalness_min;
  if (initial.required_inci && initial.required_inci.length) reqInci.value = initial.required_inci.join(", ");

  const mkToggle = (label, set, isFree) => {
    const t = h("div", { class: "toggle" + (isFree ? " free" : "") + (set.has(label) ? " on" : "") }, label);
    t.addEventListener("click", () => { if (set.has(label)) { set.delete(label); t.classList.remove("on"); } else { set.add(label); t.classList.add("on"); } });
    return t;
  };
  const claimToggles = h("div", { class: "toggle-chips" }, meta.performance_claims.map((c) => mkToggle(c, claims)));
  const freeToggles = h("div", { class: "toggle-chips" }, meta.free_from.map((c) => mkToggle(c, free, true)));
  const fld = (label, node) => h("label", { class: "field" }, h("span", null, label), node);

  function readBrief() {
    return {
      product_type: ptSel.value || null,
      system_type: sysSel.value || null,
      system_type_required: !!(sysSel.value && sysReq.checked),
      claims: [...claims], skin_type: skinSel.value || null, texture: texSel.value || null,
      ph_min: phMin.value ? parseFloat(phMin.value) : null,
      ph_max: phMax.value ? parseFloat(phMax.value) : null,
      cost_max: costMax.value ? parseFloat(costMax.value) : null,
      naturalness_min: natMin.value ? parseFloat(natMin.value) : null,
      free_from: [...free],
      required_inci: reqInci.value.split(",").map((x) => x.trim()).filter(Boolean),
      limit: 10,
    };
  }
  const body = h("div", { class: "panel-body" },
    h("div", { class: "finder-grid" },
      fld("Product type", ptSel),
      h("label", { class: "field" }, h("span", null, "System / emulsion"),
        sysSel, h("div", { class: "checkline", style: "margin-top:7px" }, sysReq, h("span", null, "Required (hard filter)"))),
      fld("Skin / hair type", skinSel),
      fld("Texture", texSel),
      h("label", { class: "field" }, h("span", null, "pH target"), h("div", { style: "display:flex;gap:8px" }, phMin, phMax)),
      fld("Max cost / kg", costMax),
      fld("Min naturalness", natMin),
      fld("Must contain (INCI, comma-sep)", reqInci)),
    h("label", { class: "field" }, h("span", null, "Claims"), claimToggles),
    h("label", { class: "field" }, h("span", null, "Free-from exclusions"), freeToggles),
    h("div", { class: "finder-actions" },
      h("button", { class: "btn primary", onclick: () => opts.onRun && opts.onRun(readBrief()) }, opts.submitLabel || "◎ Recommend formulas"),
      h("button", { class: "btn", onclick: reset }, "Reset")));

  const node = h("div", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", null, opts.title || "Brief")), body);

  function reset() {
    ptSel.value = ""; sysSel.value = ""; skinSel.value = ""; texSel.value = "";
    sysReq.checked = true; phMin.value = phMax.value = costMax.value = natMin.value = ""; reqInci.value = "";
    claims.clear(); free.clear();
    node.querySelectorAll(".toggle.on").forEach((t) => t.classList.remove("on"));
    if (opts.onReset) opts.onReset();
  }
  return { node, readBrief, reset };
}

async function viewFinder() {
  const meta = await api("/api/meta");
  const wrap = h("div");
  wrap.appendChild(h("div", { class: "page-head" },
    h("div", { class: "eyebrow" }, "Guided finder"),
    h("h1", null, "Find a base formula"),
    h("p", null, "Describe the brief. The engine filters to matching bases, scores fit against your criteria, applies quality boosts, and explains every result. It only returns formulas already in the database.")));
  const results = h("div", { id: "finder-results" });
  const finder = buildFinder(meta, {
    onRun: async (brief) => {
      results.innerHTML = ""; results.appendChild(h("div", { class: "loading" }, "Scoring formulas…"));
      try {
        const out = await api("/api/recommend", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(brief) });
        renderResults(results, out);
      } catch (e) {
        results.innerHTML = ""; results.appendChild(h("div", { class: "callout amber" }, "Could not run recommendation: " + e.message));
      }
    },
    onReset: () => { results.innerHTML = ""; },
  });
  wrap.appendChild(finder.node);
  wrap.appendChild(results);
  setMain(wrap);
}
function toggle(label, set, isFree) {
  const t = h("div", { class: "toggle" + (isFree ? " free" : "") }, label);
  t.addEventListener("click", () => {
    if (set.has(label)) { set.delete(label); t.classList.remove("on"); }
    else { set.add(label); t.classList.add("on"); }
  });
  return t;
}

/* ---------- Results rendering (shared) ---------- */
function renderResults(host, out) {
  host.innerHTML = "";
  const fo = out.filtered_out || {};
  const notes = [];
  if (fo.system_type) notes.push(`${fo.system_type} excluded by required system`);
  if (fo.exclusion) notes.push(`${fo.exclusion} excluded by free-from rules`);
  if (fo.required_inci) notes.push(`${fo.required_inci} excluded by must-contain`);
  if (fo.archived) notes.push(`${fo.archived} archived hidden`);
  if (fo.draft) notes.push(`${fo.draft} drafts hidden`);

  host.appendChild(h("div", { class: "flex-between", style: "margin:6px 0 14px" },
    h("h2", { style: "font-family:var(--serif);font-size:20px" },
      `${out.result_count} match${out.result_count === 1 ? "" : "es"}`),
    h("div", { style: "display:flex;gap:12px;align-items:center" },
      out.results && out.results.length
        ? h("button", { class: "btn sm",
            onclick: () => openProjectPicker(out.results.map((r) => r.id), out.brief) }, "+ Save to project") : null,
      h("span", { class: "hint mono", style: "color:var(--muted)" }, `${out.candidate_count} candidates scored`))));
  if (notes.length) host.appendChild(h("div", { class: "filtered-note" }, "Filtered: " + notes.join(" · ")));

  if (!out.results.length) {
    host.appendChild(h("div", { class: "empty" }, "No formulas matched. Try relaxing the most restrictive filter (often a required system type or a free-from rule)."));
    return;
  }

  const layout = h("div", { class: "grid-2" });
  const left = h("div");
  const right = h("div");
  out.results.forEach((r, i) => left.appendChild(resultCard(r, i + 1)));

  if (out.suggested_actives && out.suggested_actives.length) {
    const body = h("div", { class: "ac-body" });
    out.suggested_actives.forEach((a) => body.appendChild(
      h("div", { class: "mini", onclick: () => go(`/material/${a.raw_material_id}`) },
        h("div", { class: "m-top" }, h("span", { class: "m-name" }, a.trade_name), h("span", { class: "m-tag" }, a.dose)),
        h("div", { class: "m-sub" }, `${a.inci_name} · ${a.active_category || ""}`))));
    right.appendChild(h("div", { class: "aside-card" }, h("h3", null, "Suggested actives (from your database)"), body));
  }
  if (out.similar && out.similar.length) {
    const body = h("div", { class: "ac-body" });
    out.similar.forEach((s) => body.appendChild(
      h("div", { class: "mini", onclick: () => go(`/formula/${s.id}`) },
        h("div", { class: "m-top" }, h("span", { class: "m-name" }, s.name), h("span", { class: "m-tag" }, s.similarity + "%")),
        h("div", { class: "m-sub" }, s.code))));
    right.appendChild(h("div", { class: "aside-card" }, h("h3", null, "Similar formulas"), body));
  }
  right.appendChild(h("div", { class: "callout amber", style: "font-size:12px" },
    "Compliance and substantiation flags are decision aids — confirm with regulatory review and testing."));

  layout.appendChild(left); layout.appendChild(right);
  host.appendChild(layout);
}

function resultCard(r, rank) {
  const matched = (r.matched || []).map((m) => h("div", { class: "crit match" },
    h("span", null, `${m.criterion}: ${m.detail}`), h("span", { class: "pt" }, `+${Math.round(m.points)}`)));
  const missing = (r.missing || []).map((m) => h("div", { class: "crit miss" }, h("span", null, `${m.criterion}: ${m.reason}`)));
  const crit = h("div", { class: "crit-cols" }, [...matched, ...missing]);
  const warns = (r.warnings || []).length ? h("ul", { class: "warn-list" }, r.warnings.map((w) => h("li", null, w))) : null;

  const tech = [];
  if (r.ph_target_min != null) tech.push(`pH ${r.ph_target_min}–${r.ph_target_max}`);
  if (r.viscosity_value != null) tech.push(`${Number(r.viscosity_value).toLocaleString()} ${r.viscosity_unit || ""}`);
  if (r.natural_origin_pct != null) tech.push(`${Math.round(r.natural_origin_pct)}% natural`);
  if (r.cost_per_kg != null) tech.push(`${money(r.cost_per_kg, r.cost_currency)}/kg`);
  if (r.preservative_system) tech.push(`preservative: ${r.preservative_system}`);

  const summary = { id: r.id, code: r.code, name: r.name };

  return h("div", { class: "result" },
    h("div", { class: "rank" }, String(rank)),
    scoreRing(r.score),
    h("div", { class: "body" },
      h("div", { class: "r-title" }, h("h3", null, r.name), statusBadge(r.status)),
      h("div", { class: "r-meta" }, `${r.code} · ${r.version_label || ""} · ${cap(r.product_type || "")}${r.format ? " (" + r.format + ")" : ""} · ${r.system_type || ""}`),
      r.claims && r.claims.length ? chips(r.claims, "accent") : null,
      h("div", { class: "why" }, r.why),
      crit,
      warns,
      r.key_ingredients && r.key_ingredients.length
        ? h("div", { class: "kv-line" }, h("b", null, "Key ingredients: "), r.key_ingredients.join(" · ")) : null,
      r.active_ingredients && r.active_ingredients.length
        ? h("div", { class: "kv-line" }, h("b", null, "Actives: "), r.active_ingredients.join(" · ")) : null,
      tech.length ? h("div", { class: "kv-line" }, h("b", null, "Technical: "), tech.join("  ·  ")) : null,
      h("div", { class: "r-actions" },
        h("button", { class: "btn sm primary", onclick: () => go(`/formula/${r.id}`) }, "View formula"),
        compareBtn(summary), projectBtn(r.id))));
}

/* ============================================================
   Formula detail
   ============================================================ */
async function viewFormula(id) {
  const f = await api(`/api/formulas/${id}`);
  const wrap = h("div");
  wrap.appendChild(backLink("Formulas", "/formulas"));

  wrap.appendChild(h("div", { class: "page-head" },
    h("div", { class: "detail-head" },
      h("div", null,
        h("div", { class: "eyebrow" }, `${f.code} · ${f.version_label || ""}`),
        h("h1", null, f.name),
        h("div", { style: "margin-top:8px;display:flex;gap:8px;align-items:center;flex-wrap:wrap" },
          statusBadge(f.status),
          chip(`${cap(f.product_type || "")}${f.format ? " · " + f.format : ""}`),
          chip(f.system_type || "", "accent"))),
      h("div", { class: "cmp-btn-wrap" }, compareBtn({ id: f.id, code: f.code, name: f.name }), projectBtn(f.id)))));

  // spec grid
  const specs = [
    ["pH target", f.ph_target_min != null ? `${f.ph_target_min}–${f.ph_target_max}` : "—", true],
    ["pH measured", f.ph_measured != null ? f.ph_measured : "—", true],
    ["Viscosity", f.viscosity_value != null ? `${Number(f.viscosity_value).toLocaleString()} ${f.viscosity_unit || ""}` : "—", true],
    ["Natural origin", pct(f.natural_origin_pct), true],
    ["Cost / kg", money(f.cost_per_kg, f.cost_currency), true],
    ["Appearance", f.appearance || "—", false],
    ["Completeness", (f.completeness_score ?? "—") + (f.completeness_score != null ? "%" : ""), true],
    ["Category", f.category_label || f.product_category_name || "—", false],
  ];
  wrap.appendChild(panel("Specification",
    h("div", { class: "spec-grid" }, specs.map(([l, v, mono]) =>
      h("div", { class: "spec" }, h("div", { class: "s-label" }, l), h("div", { class: "s-value" + (mono ? " mono" : "") }, String(v)))))));

  // systems + claims/tags
  const systems = [
    ["Emulsifier", f.emulsifier_system], ["Preservative", f.preservative_system],
    ["Rheology", f.rheology_system], ["Surfactant", f.surfactant_system],
  ].filter(([, v]) => v);
  wrap.appendChild(panel("Systems & positioning",
    h("div", null,
      systems.length ? h("div", { class: "spec-grid", style: "margin-bottom:16px" }, systems.map(([l, v]) =>
        h("div", { class: "spec" }, h("div", { class: "s-label" }, l + " system"), h("div", { class: "s-value" }, v)))) : null,
      labelled("Claims", f.claims && f.claims.length ? chips(f.claims, "accent") : muted("none")),
      labelled("Tags", f.tags && f.tags.length ? chips(f.tags, f.tags.some(t => t.includes("free")) ? "free" : "") : muted("none")),
      f.target_skin_type && f.target_skin_type.length ? labelled("Skin types", chips(f.target_skin_type)) : null,
      f.target_hair_type && f.target_hair_type.length ? labelled("Hair types", chips(f.target_hair_type)) : null)));

  // phases / formula sheet
  const phaseHost = h("div");
  (f.phases || []).forEach((p) => {
    const cond = [];
    if (p.heat_temp_c != null) cond.push(`${p.heat_temp_c}°C`);
    if (p.mix_speed_rpm != null) cond.push(`${p.mix_speed_rpm} rpm`);
    if (p.mix_time_min != null) cond.push(`${p.mix_time_min} min`);
    const irows = p.ingredients.map((i) => h("tr", { class: i.is_active ? "active-row" : "" },
      h("td", null, i.inci_name || "—", i.is_active ? h("span", { class: "chip active", style: "margin-left:6px" }, "active") : null),
      h("td", { class: "subtle" }, i.trade_name || "—"),
      h("td", { class: "r" }, Number(i.percent_w_w).toFixed(2)),
      h("td", { class: "subtle" }, i.function || "")));
    phaseHost.appendChild(h("div", { class: "phase-block" },
      h("div", { class: "ph-head" },
        h("h4", null, `Phase ${p.phase_label}`),
        p.phase_name ? h("span", { class: "subtle" }, p.phase_name) : null,
        h("span", { class: "ph-type" }, p.phase_type || ""),
        cond.length ? h("span", { class: "ph-cond" }, cond.join(" · ")) : null),
      h("table", { class: "phase" },
        h("thead", null, h("tr", null, h("th", null, "INCI"), h("th", null, "Trade name"),
          h("th", { class: "r" }, "% w/w"), h("th", null, "Function"))),
        h("tbody", null, irows),
        h("tfoot", null, h("tr", null, h("td", { colspan: "2" }, "Phase subtotal"),
          h("td", { class: "r" }, p.subtotal.toFixed(2)), h("td", null, "")))),
      p.instructions ? h("div", { class: "subtle", style: "margin-top:6px" }, "▸ " + p.instructions) : null));
  });
  phaseHost.appendChild(h("div", { style: "text-align:right;font-family:var(--mono);font-weight:600;font-size:14px;padding-top:6px;border-top:1.5px solid var(--line-strong)" },
    `Total: ${(f.total_percent || 0).toFixed(2)}%`));
  wrap.appendChild(panel("Formula sheet", phaseHost,
    `${(f.phases || []).reduce((a, p) => a + p.ingredients.length, 0)} ingredients`));

  // process
  if (f.manufacturing_method || f.processing_temp_notes) {
    wrap.appendChild(panel("Manufacturing",
      h("div", null,
        f.manufacturing_method ? h("p", { class: "process" }, f.manufacturing_method) : null,
        f.processing_temp_notes ? h("p", { class: "process subtle" }, "Processing: " + f.processing_temp_notes) : null)));
  }

  // testing
  const testRows = (f.stability_tests || []).map((t) => h("tr", null,
    h("td", null, t.protocol || "—"), h("td", { class: "subtle" }, t.conditions || ""),
    h("td", null, statusBadge((t.result === "pass" ? "passed" : t.result) || "")), h("td", { class: "subtle" }, t.observations || "")));
  wrap.appendChild(panel("Testing & status",
    h("div", null,
      h("div", { class: "spec-grid", style: "margin-bottom:14px" },
        h("div", { class: "spec" }, h("div", { class: "s-label" }, "Stability"), h("div", { class: "s-value" }, statusBadge(f.stability_status))),
        h("div", { class: "spec" }, h("div", { class: "s-label" }, "Preservative challenge"), h("div", { class: "s-value" }, statusBadge(f.challenge_status))),
        h("div", { class: "spec" }, h("div", { class: "s-label" }, "Regulatory"), h("div", { class: "s-value" }, statusBadge(f.regulatory_status)))),
      testRows.length ? h("table", { class: "grid" },
        h("thead", null, h("tr", null, h("th", null, "Protocol"), h("th", null, "Conditions"), h("th", null, "Result"), h("th", null, "Observations"))),
        h("tbody", null, testRows)) : muted("No stability tests recorded."))));

  // linked raw materials
  if (f.raw_materials && f.raw_materials.length) {
    const rmRows = f.raw_materials.map((r) => h("tr", { class: "clickable", onclick: () => go(`/material/${r.id}`) },
      h("td", null, r.trade_name), h("td", { class: "subtle" }, r.inci_name),
      h("td", { class: "subtle" }, r.ingredient_category || ""), h("td", { class: "subtle" }, r.supplier || ""),
      h("td", { class: "r num" }, money(r.cost))));
    wrap.appendChild(panel("Raw materials used",
      h("div", { class: "table-wrap" }, h("table", { class: "grid" },
        h("thead", null, h("tr", null, h("th", null, "Trade name"), h("th", null, "INCI"),
          h("th", null, "Category"), h("th", null, "Supplier"), h("th", { class: "r" }, "Cost/kg"))),
        h("tbody", null, rmRows)))));
  }

  if (f.claims && f.claims.length) {
    wrap.appendChild(h("div", { class: "callout amber" },
      "Performance claims may require substantiation on finished product. Confirm testing and regulatory review before use on pack."));
  }

  // analysis: works on any formula (validate the predictor against known results, too)
  wrap.appendChild(h("div", { style: "margin-top:22px;margin-bottom:6px" },
    h("div", { class: "eyebrow", style: "color:var(--accent)" }, "Analysis")));
  wrap.appendChild(analysisPanels(f.id));

  setMain(wrap);
}

/* ============================================================
   Raw material library + detail
   ============================================================ */
let rmState = { q: "", category: "", activesOnly: false };
const RM_PAGE = 100;
async function viewMaterials() {
  const wrap = h("div");
  const head = h("div", { class: "page-head" });
  wrap.appendChild(head);

  const catSel = h("select", { onchange: (e) => { rmState.category = e.target.value; loadRows(true); } },
    h("option", { value: "" }, "All categories"));

  const segAll = h("button", {}, "All materials");
  const segAct = h("button", {}, "Actives only");
  function paintSeg() {
    segAll.className = "btn sm" + (rmState.activesOnly ? "" : " primary");
    segAct.className = "btn sm" + (rmState.activesOnly ? " primary" : "");
    head.innerHTML = "";
    head.appendChild(h("div", { class: "eyebrow" }, "Library"));
    head.appendChild(h("h1", null, rmState.activesOnly ? "Active ingredients" : "Raw materials"));
    head.appendChild(h("p", null, rmState.activesOnly
      ? "Performance actives — dosage, compatibility and synergies. Open any row for its full card and active profile."
      : "Every ingredient in your database. Search, filter by category, or switch to actives only. Open a row for full properties, supplier, and where it’s used."));
  }
  segAll.onclick = () => { rmState.activesOnly = false; paintSeg(); loadRows(true); };
  segAct.onclick = () => { rmState.activesOnly = true; paintSeg(); loadRows(true); };
  paintSeg();

  wrap.appendChild(h("div", { class: "toolbar" },
    h("label", { class: "field" }, h("span", null, "View"), h("div", { class: "seg" }, segAll, segAct)),
    h("label", { class: "field grow" }, h("span", null, "Search"),
      h("input", { type: "text", placeholder: "Trade name, INCI, category…", value: rmState.q,
        oninput: debounce((e) => { rmState.q = e.target.value; loadRows(true); }, 220) })),
    h("label", { class: "field" }, h("span", null, "Category"), catSel)));

  const host = h("div", { class: "panel" });
  wrap.appendChild(host);
  setMain(wrap);  // shell first — data streams in after

  let offset = 0, total = 0, tbody = null, catsFilled = false;
  const countHint = h("span", { class: "hint" }, "");
  const moreBtn = h("button", { class: "btn sm", style: "margin:10px auto;display:none",
    onclick: () => loadRows(false) }, "Load more");

  function rowEl(r) {
    return h("tr", { class: "clickable", onclick: () => go(`/material/${r.id}`) },
      h("td", null, h("div", null, r.trade_name, r.is_active ? h("span", { class: "chip active", style: "margin-left:6px" }, "active") : null),
        h("div", { class: "subtle" }, r.inci_name)),
      h("td", { class: "subtle" }, r.ingredient_category || ""),
      h("td", null, chips((r.functions || []).slice(0, 3))),
      h("td", { class: "subtle" }, r.supplier || "—"),
      h("td", { class: "r num subtle" }, r.use_level_max != null ? `${r.use_level_min ?? 0}–${r.use_level_max}%` : "—"),
      h("td", { class: "r num" }, r.natural_origin_index != null ? Math.round(r.natural_origin_index * 100) + "%" : "—"),
      h("td", { class: "r num" }, money(r.cost, r.currency)),
      h("td", { class: "r num" }, r.used_in));
  }

  async function loadRows(reset) {
    if (reset) {
      offset = 0; tbody = null;
      host.innerHTML = "";
      host.appendChild(h("div", { class: "panel-head" },
        h("h2", null, rmState.activesOnly ? "Actives" : "Materials"), countHint));
      host.appendChild(h("div", { class: "page-load sm" }, h("div", { class: "spinner" }), "Loading…"));
    } else {
      moreBtn.disabled = true; moreBtn.textContent = "Loading…";
    }
    const qs = new URLSearchParams({ limit: RM_PAGE, offset });
    if (rmState.q) qs.set("q", rmState.q);
    if (rmState.category) qs.set("category", rmState.category);
    if (rmState.activesOnly) qs.set("actives_only", "true");
    const data = await api("/api/raw-materials?" + qs.toString());
    total = data.count;
    if (!catsFilled && data.categories) {
      data.categories.forEach((c) => {
        const o = h("option", { value: c }, c); if (rmState.category === c) o.selected = true; catSel.appendChild(o);
      });
      catsFilled = true;
    }
    if (reset) {
      const ld = host.querySelector(".page-load"); if (ld) ld.remove();
      if (!data.results.length) {
        host.appendChild(h("div", { class: "empty" }, rmState.activesOnly
          ? "No actives match. (Actives are raw materials with an active profile.)" : "No raw materials match."));
        countHint.textContent = "0 found";
        moreBtn.style.display = "none";
        return;
      }
      tbody = h("tbody", null);
      host.appendChild(h("div", { class: "panel-body table-wrap" }, h("table", { class: "grid" },
        h("thead", null, h("tr", null, h("th", null, "Trade / INCI"), h("th", null, "Category"),
          h("th", null, "Functions"), h("th", null, "Supplier"), h("th", { class: "r" }, "Use level"),
          h("th", { class: "r" }, "Natural"), h("th", { class: "r" }, "Cost/kg"), h("th", { class: "r" }, "Used in"))),
        tbody)));
      host.appendChild(moreBtn);
    }
    data.results.forEach((r) => tbody.appendChild(rowEl(r)));
    offset += data.results.length;
    countHint.textContent = `${Math.min(offset, total)} of ${total}`;
    moreBtn.disabled = false; moreBtn.textContent = "Load more";
    moreBtn.style.display = offset < total ? "block" : "none";
  }
  loadRows(true);
}

async function viewMaterial(id) {
  const r = await api(`/api/raw-materials/${id}`);
  const wrap = h("div");
  wrap.appendChild(backLink("Raw materials", "/materials"));
  wrap.appendChild(h("div", { class: "page-head" },
    h("div", { class: "eyebrow" }, r.ingredient_category || "Raw material"),
    h("h1", null, r.trade_name),
    h("p", { class: "mono", style: "color:var(--accent);margin-top:6px" }, r.inci_name)));

  const specs = [
    ["Solubility", r.solubility], ["Use level", r.use_level_max != null ? `${r.use_level_min ?? 0}–${r.use_level_max}%` : null],
    ["pH compatibility", r.ph_compat_min != null ? `${r.ph_compat_min}–${r.ph_compat_max}` : null],
    ["Natural origin", r.natural_origin_index != null ? Math.round(r.natural_origin_index * 100) + "%" : null],
    ["Active content", r.active_content_pct != null ? r.active_content_pct + "%" : null],
    ["Addition phase", r.addition_phase], ["Appearance", r.appearance], ["Odor", r.odor],
    ["Cost / kg", money(r.cost, r.currency)],
    ["Lead time", r.lead_time_days != null ? r.lead_time_days + " days" : null],
    ["MOQ", r.moq != null ? `${r.moq} ${r.moq_unit || ""}` : null],
    ["Heat sensitive", r.heat_sensitive == null ? null : (r.heat_sensitive ? "Yes" : "No")],
    ["Electrolyte sensitive", r.electrolyte_sensitive == null ? null : (r.electrolyte_sensitive ? "Yes" : "No")],
    ["Vegan", r.is_vegan == null ? null : (r.is_vegan ? "Yes" : "No")],
    ["COSMOS", r.cosmos_status], ["ECOCERT", r.ecocert_status],
  ].filter(([, v]) => v != null && v !== "");
  wrap.appendChild(panel("Properties",
    h("div", null,
      r.functions && r.functions.length ? labelled("Functions", chips(r.functions, "accent")) : null,
      h("div", { class: "spec-grid", style: "margin-top:6px" }, specs.map(([l, v]) =>
        h("div", { class: "spec" }, h("div", { class: "s-label" }, l), h("div", { class: "s-value mono" }, String(v))))),
      r.notes ? labelled("Notes", h("div", { class: "process" }, r.notes)) : null)));

  if (r.supplier) {
    const s = r.supplier;
    wrap.appendChild(panel("Supplier",
      h("div", { class: "spec-grid" },
        h("div", { class: "spec" }, h("div", { class: "s-label" }, "Name"), h("div", { class: "s-value" }, s.name)),
        s.country ? h("div", { class: "spec" }, h("div", { class: "s-label" }, "Country"), h("div", { class: "s-value" }, s.country)) : null,
        s.contact_email ? h("div", { class: "spec" }, h("div", { class: "s-label" }, "Contact"), h("div", { class: "s-value mono" }, s.contact_email)) : null,
        s.website ? h("div", { class: "spec" }, h("div", { class: "s-label" }, "Website"), h("div", { class: "s-value" }, h("a", { href: s.website, target: "_blank" }, s.website))) : null)));
  }

  if (r.active_profile) {
    const a = r.active_profile;
    wrap.appendChild(panel("Active profile",
      h("div", null,
        labelled("Category", chip(a.active_category || "", "amber")),
        a.cosmetic_claims && a.cosmetic_claims.length ? labelled("Claims", chips(a.cosmetic_claims, "accent")) : null,
        h("div", { class: "spec-grid", style: "margin-top:6px" },
          h("div", { class: "spec" }, h("div", { class: "s-label" }, "Recommended dose"),
            h("div", { class: "s-value mono" }, `${a.recommended_dose_min ?? "?"}–${a.recommended_dose_max ?? "?"}%`)),
          a.ph_compat_min != null ? h("div", { class: "spec" }, h("div", { class: "s-label" }, "pH compatibility"),
            h("div", { class: "s-value mono" }, `${a.ph_compat_min}–${a.ph_compat_max}`)) : null,
          a.suitable_skin_types && a.suitable_skin_types.length ? h("div", { class: "spec" }, h("div", { class: "s-label" }, "Skin types"),
            h("div", { class: "s-value" }, a.suitable_skin_types.join(", "))) : null),
        a.synergistic_inci && a.synergistic_inci.length ? labelled("Synergistic with", chips(a.synergistic_inci)) : null,
        a.avoid_combining_inci && a.avoid_combining_inci.length ? labelled("Avoid combining with", chips(a.avoid_combining_inci, "free")) : null,
        a.usage_limitations ? labelled("Usage limitations", h("div", { class: "process subtle" }, a.usage_limitations)) : null)));
  }

  if (r.used_in && r.used_in.length) {
    const rows = r.used_in.map((u) => h("tr", { class: "clickable", onclick: () => go(`/formula/${u.id}`) },
      h("td", { class: "code-cell" }, u.code), h("td", null, u.name), h("td", { class: "r num" }, Number(u.percent).toFixed(2) + "%")));
    wrap.appendChild(panel(`Used in ${r.used_in_count} formula${r.used_in_count === 1 ? "" : "s"}`,
      h("div", { class: "table-wrap" }, h("table", { class: "grid" },
        h("thead", null, h("tr", null, h("th", null, "Code"), h("th", null, "Formula"), h("th", { class: "r" }, "% used"))),
        h("tbody", null, rows)))));
  }
  setMain(wrap);
}

/* ============================================================
   Standalone analysis: Stability & Regulatory tabs
   ============================================================ */
// Reusable formula/design picker. Calls onPick(formula) on selection.
function formulaSearchBox(onPick, placeholder) {
  const input = h("input", { type: "text", placeholder: placeholder || "Search a formula or design (code, name, type)…" });
  const results = h("div", { class: "rm-results", style: "display:none" });
  const doSearch = debounce(async () => {
    const q = input.value.trim();
    if (!q) { results.style.display = "none"; return; }
    const d = await api("/api/formulas?q=" + encodeURIComponent(q));
    results.innerHTML = "";
    d.results.slice(0, 10).forEach((f) => {
      const row = h("div", { class: "rr" },
        h("div", null, f.name, f.status === "draft" ? h("span", { class: "phase-tag", style: "margin-left:6px" }, "design") : null),
        h("div", { class: "rsub" }, `${f.code} · ${cap(f.product_type || "")} · ${f.system_type || ""}`));
      row.addEventListener("click", () => { input.value = `${f.code} — ${f.name}`; results.style.display = "none"; onPick(f); });
      results.appendChild(row);
    });
    results.style.display = d.results.length ? "block" : "none";
  }, 200);
  input.addEventListener("input", doSearch);
  return h("div", { class: "grow", style: "position:relative;max-width:520px" },
    h("label", { class: "field" }, h("span", null, "Formula or design"), input, results));
}

async function viewAnalysis(kind, preId) {
  const isStab = kind === "stability";
  const wrap = h("div");
  wrap.appendChild(h("div", { class: "page-head" },
    h("div", { class: "eyebrow" }, "Standalone tool"),
    h("h1", null, isStab ? "Stability predictor" : "Regulatory & claims"),
    h("p", null, isStab
      ? "Pick any formula or design to predict its pH, viscosity, and centrifuge / heat-shock / accelerated outcomes by analogy to similar formulas with known results. The same panel is built into every formula page and design."
      : "Pick any formula or design to see which claims it qualifies for, which markets it’s clear in, and which raw materials are flagged. The same panel is built into every formula page and design.")));

  const resultHost = h("div");
  function run(f) {
    resultHost.innerHTML = "";
    resultHost.appendChild(h("div", { class: "flex-between", style: "margin:4px 0 10px" },
      h("div", null, h("span", { class: "code-cell" }, f.code), h("span", { style: "margin-left:8px;font-weight:600" }, f.name)),
      h("button", { class: "btn sm", onclick: () => go(`/formula/${f.id}`) }, "Open full record")));
    const out = h("div");
    resultHost.appendChild(h("div", { class: "panel" }, h("div", { class: "panel-body" }, out)));
    if (isStab) runStability(f.id, out); else runRegulatory(f.id, out);
  }
  wrap.appendChild(h("div", { class: "toolbar" }, formulaSearchBox((f) => run(f))));
  wrap.appendChild(resultHost);
  setMain(wrap);

  if (preId) {
    try { const f = await api(`/api/formulas/${preId}`); run({ id: f.id, code: f.code, name: f.name }); } catch (e) {}
  }
}

/* ============================================================
   Compare
   ============================================================ */
async function viewCompare() {
  const wrap = h("div");
  wrap.appendChild(h("div", { class: "page-head" },
    h("div", { class: "eyebrow" }, "Side-by-side"), h("h1", null, "Compare formulas")));
  if (!compare.ids.size) {
    wrap.appendChild(h("div", { class: "empty" }, "No formulas selected. Add formulas with the “+ Compare” button in the directory, finder results, or a formula page."));
    setMain(wrap);
    return;
  }
  const ids = [...compare.ids];
  const full = await Promise.all(ids.map((id) => api(`/api/formulas/${id}`)));

  wrap.appendChild(h("div", { style: "margin-bottom:14px" },
    h("button", { class: "btn sm", onclick: () => { compare.ids.clear(); compare.cache = {}; updateCompareCount(); render(); } }, "Clear all")));

  const attr = (label, fn, mono) => ({ label, fn, mono });
  const rowsDef = [
    attr("Type", (f) => `${cap(f.product_type || "")}${f.format ? " · " + f.format : ""}`),
    attr("System", (f) => f.system_type || "—", true),
    attr("Status", (f) => f.status),
    attr("Naturalness", (f) => pct(f.natural_origin_pct), true),
    attr("Cost / kg", (f) => money(f.cost_per_kg, f.cost_currency), true),
    attr("pH target", (f) => f.ph_target_min != null ? `${f.ph_target_min}–${f.ph_target_max}` : "—", true),
    attr("Viscosity", (f) => f.viscosity_value != null ? `${Number(f.viscosity_value).toLocaleString()} ${f.viscosity_unit || ""}` : "—", true),
    attr("Claims", (f) => (f.claims || []).join(", ") || "—"),
    attr("Key actives", (f) => (f.phases || []).flatMap((p) => p.ingredients.filter((i) => i.is_active).map((i) => i.inci_name)).join(", ") || "—"),
    attr("Emulsifier", (f) => f.emulsifier_system || "—"),
    attr("Preservative", (f) => f.preservative_system || "—"),
    attr("Stability", (f) => (f.stability_status || "").replace(/_/g, " ")),
    attr("Challenge", (f) => (f.challenge_status || "").replace(/_/g, " ")),
    attr("Completeness", (f) => (f.completeness_score ?? "—") + "%", true),
  ];

  const header = h("tr", null, h("th", null, ""),
    ...full.map((f) => h("th", { class: "col" },
      h("h3", null, f.name), h("div", { class: "cm-code" }, f.code + " · " + (f.version_label || "")),
      h("div", { style: "margin-top:6px" }, h("button", { class: "btn sm",
        onclick: () => { compare.ids.delete(f.id); delete compare.cache[f.id]; updateCompareCount(); render(); } }, "Remove")))));
  const body = rowsDef.map((rd) => h("tr", null,
    h("td", { class: "rowlabel" }, rd.label),
    ...full.map((f) => {
      const v = rd.fn(f);
      if (rd.label === "Status" || rd.label === "Stability" || rd.label === "Challenge")
        return h("td", null, statusBadge(rd.label === "Status" ? f.status : (rd.label === "Stability" ? f.stability_status : f.challenge_status)));
      return h("td", { class: rd.mono ? "num" : "" }, v);
    })));
  wrap.appendChild(h("div", { class: "panel" }, h("div", { class: "panel-body table-wrap" },
    h("table", { class: "compare" }, h("thead", null, header), h("tbody", null, body)))));
  setMain(wrap);
}

/* ============================================================
   Import
   ============================================================ */
async function viewImport() {
  const { entities } = await api("/api/import/entities");
  const wrap = h("div");
  wrap.appendChild(h("div", { class: "page-head" },
    h("div", { class: "eyebrow" }, "Data on-ramp"), h("h1", null, "Import your data"),
    h("p", null, "Upload CSVs matching the templates in data/templates/. Import in dependency order (suppliers and vocabularies first, then raw materials and actives, then formulas, phases, and ingredients). Re-importing updates existing rows by their natural key.")));
  wrap.appendChild(h("div", { class: "callout" },
    "List fields are “;”-separated. Required columns: raw materials need trade_name + inci_name; formulas need code + name + system_type; ingredients need formula_code + inci_name + percent_w_w. Headers may be reordered."));

  const host = h("div", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", null, "Upload by entity")));
  const body = h("div", { class: "panel-body" });
  entities.forEach((ent) => {
    const fileInput = h("input", { type: "file", accept: ".csv" });
    const result = h("span", { class: "import-result" });
    const btn = h("button", { class: "btn sm primary" }, "Import");
    btn.addEventListener("click", async () => {
      if (!fileInput.files.length) { result.className = "import-result err"; result.textContent = "choose a file"; return; }
      const fd = new FormData();
      fd.append("file", fileInput.files[0]);
      btn.disabled = true; result.className = "import-result"; result.textContent = "importing…";
      try {
        const r = await api(`/api/import/${ent}`, { method: "POST", body: fd });
        result.className = "import-result ok";
        result.textContent = `created ${r.created} · updated ${r.updated}` + (r.errors.length ? ` · ${r.errors.length} errors` : "");
        if (r.errors.length) { result.className = "import-result err"; result.title = r.errors.slice(0, 5).join("\n"); }
      } catch (e) {
        result.className = "import-result err"; result.textContent = e.message;
      } finally { btn.disabled = false; }
    });
    body.appendChild(h("div", { class: "import-row" },
      h("span", { class: "ir-name" }, ent), fileInput, btn, result));
  });
  host.appendChild(body);
  wrap.appendChild(host);
  setMain(wrap);
}

/* ============================================================
   Shared little components
   ============================================================ */
function panel(title, bodyNode, hint) {
  return h("div", { class: "panel" },
    h("div", { class: "panel-head" }, h("h2", null, title), hint ? h("span", { class: "hint" }, hint) : null),
    h("div", { class: "panel-body" }, bodyNode));
}
function labelled(label, node) {
  return h("div", { style: "margin:10px 0" },
    h("div", { class: "s-label", style: "margin-bottom:5px" }, label), node);
}
function muted(text) { return h("div", { class: "subtle" }, text); }
function backLink(label, path) {
  return h("span", { class: "back-link", onclick: () => go(path) }, "← " + label);
}

/* ============================================================
   Modal + toast infrastructure
   ============================================================ */
function openModal(contentNode) {
  closeModal();
  const overlay = h("div", { class: "modal-overlay", id: "modal-overlay" }, contentNode);
  overlay.addEventListener("click", (e) => { if (e.target === overlay) closeModal(); });
  document.body.appendChild(overlay);
}
function closeModal() { const m = $("#modal-overlay"); if (m) m.remove(); }
function modal(title, bodyNode, footNode) {
  return h("div", { class: "modal" },
    h("div", { class: "modal-head" }, h("h3", null, title), h("button", { class: "x", onclick: closeModal }, "×")),
    h("div", { class: "modal-body" }, bodyNode),
    footNode ? h("div", { class: "modal-foot" }, footNode) : null);
}
let toastTimer;
function toast(msg) {
  let t = $("#toast");
  if (!t) { t = h("div", { class: "toast", id: "toast" }); document.body.appendChild(t); }
  t.textContent = msg;
  const raf = (typeof requestAnimationFrame === "function") ? requestAnimationFrame : (cb) => setTimeout(cb, 16);
  raf(() => t.classList.add("show"));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 2200);
}
async function refreshProjectsCount() {
  try {
    const d = await api("/api/projects");
    const el = $("#projects-count");
    if (el) el.textContent = d.count ? d.count : "";
  } catch (e) {}
}

/* ============================================================
   Add-to-project picker (used from directory, results, detail)
   ============================================================ */
async function openProjectPicker(formulaIds, brief) {
  const ids = Array.isArray(formulaIds) ? formulaIds : [formulaIds];
  let data;
  try { data = await api("/api/projects"); }
  catch (e) { toast("Could not load projects"); return; }

  const body = h("div");
  body.appendChild(h("p", { class: "subtle", style: "margin:0 0 8px" },
    ids.length === 1 ? "Add this formula to a project:" : `Add ${ids.length} formulas to a project:`));

  async function addTo(pid, projHasBrief) {
    try {
      for (const fid of ids) {
        await api(`/api/projects/${pid}/items`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ formula_id: fid }),
        });
      }
      if (brief && !projHasBrief) {
        await api(`/api/projects/${pid}`, {
          method: "PATCH", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ brief }),
        });
      }
      closeModal();
      toast(ids.length === 1 ? "Added to project" : `${ids.length} formulas added`);
      refreshProjectsCount();
      const cur = parseHash();
      if (cur.view === "project" && String(cur.arg) === String(pid)) render();
    } catch (e) { toast("Add failed: " + e.message); }
  }

  if (!data.results.length) {
    body.appendChild(h("div", { class: "subtle", style: "padding:6px 0 2px" }, "No projects yet — create one below."));
  }
  data.results.forEach((p) => {
    body.appendChild(h("div", { class: "pick-row" },
      h("div", null, h("div", { class: "pr-name" }, p.name),
        h("div", { class: "pr-sub" }, `${p.item_count} item${p.item_count === 1 ? "" : "s"} · ${cap(p.status.replace(/_/g, " "))}`)),
      h("button", { class: "btn sm primary", onclick: () => addTo(p.id, p.has_brief) }, "Add")));
  });

  const nameInput = h("input", { type: "text", placeholder: "New project name…" });
  const createAdd = h("button", { class: "btn sm" }, "Create & add");
  createAdd.addEventListener("click", async () => {
    const name = nameInput.value.trim();
    if (!name) { nameInput.focus(); return; }
    try {
      const proj = await api("/api/projects", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, brief: brief || null, target_system_type: brief ? brief.system_type : null }),
      });
      await addTo(proj.id, true);  // brief already set at creation
    } catch (e) { toast("Create failed: " + e.message); }
  });
  body.appendChild(h("div", { class: "new-proj" }, nameInput, createAdd));

  openModal(modal("Save to project", body));
}

function projectBtn(formulaId, brief) {
  return h("button", { class: "btn sm",
    onclick: (ev) => { ev.stopPropagation(); openProjectPicker(formulaId, brief); } }, "+ Project");
}

function openProjectCreate(onCreated) {
  const name = h("input", { type: "text", placeholder: "e.g. Summer Hydrating Lotion 2026" });
  const desc = h("textarea", { rows: "3", placeholder: "Goal / brief context (optional)" });
  const body = h("div", null,
    h("label", { class: "field" }, h("span", null, "Project name"), name),
    h("label", { class: "field" }, h("span", null, "Description"), desc));
  const create = h("button", { class: "btn primary" }, "Create project");
  create.addEventListener("click", async () => {
    if (!name.value.trim()) { name.focus(); return; }
    try {
      const p = await api("/api/projects", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name.value.trim(), description: desc.value.trim() || null }),
      });
      closeModal(); refreshProjectsCount();
      if (onCreated) onCreated(p); else go(`/project/${p.id}`);
    } catch (e) { toast("Create failed: " + e.message); }
  });
  openModal(modal("New project", body, h("div", null, h("button", { class: "btn", onclick: closeModal }, "Cancel"), create)));
  setTimeout(() => name.focus(), 50);
}

/* ============================================================
   Projects list
   ============================================================ */
async function viewProjects() {
  const data = await api("/api/projects");
  refreshProjectsCount();
  const wrap = h("div");
  wrap.appendChild(h("div", { class: "page-head" },
    h("div", { class: "flex-between" },
      h("div", null, h("div", { class: "eyebrow" }, "Workspace"), h("h1", null, "Projects")),
      h("button", { class: "btn primary", onclick: () => openProjectCreate() }, "+ New project")),
    h("p", null, "A project saves your shortlisted formulas, the brief you searched with, and notes — so you can pick up where you left off.")));

  if (!data.results.length) {
    wrap.appendChild(h("div", { class: "empty" }, "No projects yet. Create one, or use “+ Project” on any formula or finder result to start saving candidates."));
    setMain(wrap);
    return;
  }
  const grid = h("div", { class: "proj-grid" });
  data.results.forEach((p) => {
    grid.appendChild(h("div", { class: "proj-card", onclick: () => go(`/project/${p.id}`) },
      h("div", { class: "pc-top" }, h("h3", null, p.name), statusBadge(p.status)),
      p.description ? h("div", { class: "pc-desc" }, p.description) : h("div", { class: "pc-desc subtle" }, "No description"),
      h("div", { class: "pc-meta" },
        h("span", null, `${p.item_count} formula${p.item_count === 1 ? "" : "s"}`),
        p.has_brief ? h("span", null, "saved brief") : null,
        h("span", null, "updated " + new Date(p.updated_at).toLocaleDateString()))));
  });
  wrap.appendChild(grid);
  setMain(wrap);
}

/* ============================================================
   Project detail
   ============================================================ */
const PROJECT_STATUSES = ["active", "on_hold", "complete", "archived"];
const ITEM_STATUSES = ["candidate", "shortlisted", "selected", "rejected"];

async function viewProject(id) {
  const p = await api(`/api/projects/${id}`);
  const wrap = h("div");
  wrap.appendChild(backLink("Projects", "/projects"));

  // status selector
  const statusSel = h("select", { style: "width:auto" },
    PROJECT_STATUSES.map((s) => { const o = h("option", { value: s }, cap(s.replace(/_/g, " "))); if (p.status === s) o.selected = true; return o; }));
  statusSel.addEventListener("change", async () => {
    await api(`/api/projects/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: statusSel.value }) });
    toast("Status updated"); refreshProjectsCount();
  });

  wrap.appendChild(h("div", { class: "page-head" },
    h("div", { class: "detail-head" },
      h("div", null,
        h("div", { class: "eyebrow" }, "Project"),
        h("h1", null, p.name),
        p.description ? h("p", null, p.description) : null),
      h("div", { style: "display:flex;gap:8px;align-items:center;flex-wrap:wrap" },
        h("label", { class: "field", style: "margin:0" }, h("span", null, "Status"), statusSel),
        h("button", { class: "btn sm", onclick: () => editProject(p) }, "Edit"),
        h("button", { class: "btn sm", onclick: () => deleteProject(p) }, "Delete")))));

  // ---- Guided finder, embedded in the project ----
  const meta = await api("/api/meta");
  const hasBrief = p.brief && Object.keys(p.brief).some((k) => p.brief[k] != null && p.brief[k] !== "" && !(Array.isArray(p.brief[k]) && !p.brief[k].length));
  const startOpen = !hasBrief && !(p.items && p.items.length) && !(p.designs && p.designs.length);

  const resultsBox = h("div");
  const finder = buildFinder(meta, {
    initialBrief: p.brief || {},
    submitLabel: "◎ Search & save to project",
    onRun: async (brief) => {
      resultsBox.innerHTML = ""; resultsBox.appendChild(h("div", { class: "loading" }, "Scoring & saving brief…"));
      try {
        await api(`/api/projects/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ brief }) });
        const out = await api("/api/recommend", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(brief) });
        renderResults(resultsBox, out);
        refreshProjectsCount();
      } catch (e) { resultsBox.innerHTML = ""; resultsBox.appendChild(h("div", { class: "callout amber" }, e.message)); }
    },
    onReset: () => { resultsBox.innerHTML = ""; },
  });

  // collapsible wrapper
  const finderBody = h("div", { style: startOpen ? "" : "display:none" }, finder.node, resultsBox);
  const caret = h("span", { class: "hint", style: "font-family:var(--mono)" }, startOpen ? "▾ hide" : "▸ show");
  const finderPanel = h("div", { class: "panel" },
    h("div", { class: "panel-head", style: "cursor:pointer", onclick: () => {
      const open = finderBody.style.display === "none";
      finderBody.style.display = open ? "" : "none"; caret.textContent = open ? "▾ hide" : "▸ show";
    } },
      h("h2", null, "Guided finder"),
      h("div", { style: "display:flex;gap:10px;align-items:center" },
        hasBrief ? h("span", { class: "hint" }, "brief saved") : h("span", { class: "hint" }, "find & save base formulas"), caret)));
  finderPanel.appendChild(finderBody);
  wrap.appendChild(finderPanel);

  // run the saved brief immediately when present (and panel open) so the project opens on its results
  if (hasBrief && startOpen) finder.node.querySelector(".finder-actions .btn.primary").click();

  // designs (formulas authored in this project)
  const designsPanel = h("div", { class: "panel" });
  designsPanel.appendChild(h("div", { class: "panel-head" }, h("h2", null, "Formula designs"),
    h("div", { style: "display:flex;gap:8px" },
      h("button", { class: "btn sm", onclick: () => openArchitect(p.id) }, "✨ Generate"),
      h("button", { class: "btn sm primary", onclick: () => openDesignCreate(p.id) }, "+ New design"))));
  const dBody = h("div", { class: "panel-body" });
  if (!p.designs || !p.designs.length) {
    dBody.appendChild(h("div", { class: "subtle", style: "padding:4px 0 6px" },
      "No designs yet. Start one to build a formula, then predict its stability and check regulatory compliance."));
  } else {
    const drows = p.designs.map((d) => h("tr", { class: "clickable", onclick: () => go(`/design/${d.id}`) },
      h("td", { class: "code-cell" }, d.code),
      h("td", null, d.name),
      h("td", null, h("span", { class: "subtle" }, `${cap(d.product_type || "")} · ${d.system_type || ""}`)),
      h("td", { class: "r num" }, (d.completeness_score ?? "—") + ""),
      h("td", null, h("span", { class: "btn sm" }, "Open editor"))));
    dBody.appendChild(h("div", { class: "table-wrap" }, h("table", { class: "grid" },
      h("thead", null, h("tr", null, h("th", null, "Code"), h("th", null, "Design"), h("th", null, "Type"),
        h("th", { class: "r" }, "Complete"), h("th", null, ""))),
      h("tbody", null, drows))));
  }
  designsPanel.appendChild(dBody);
  wrap.appendChild(designsPanel);

  // items
  const itemsPanel = h("div", { class: "panel" });
  itemsPanel.appendChild(h("div", { class: "panel-head" },
    h("h2", null, "Saved formulas"),
    h("span", { class: "hint" }, `${p.item_count} item${p.item_count === 1 ? "" : "s"}`)));
  const itemsBody = h("div", { class: "panel-body" });

  if (!p.items.length) {
    itemsBody.appendChild(h("div", { class: "subtle", style: "padding:6px 0 14px" }, "No formulas saved yet. Add some below, or use “+ Project” from the directory or finder."));
  } else {
    const rows = p.items.map((it) => {
      const f = it.formula;
      const sSel = h("select", null, ITEM_STATUSES.map((s) => { const o = h("option", { value: s }, cap(s)); if (it.status === s) o.selected = true; return o; }));
      sSel.addEventListener("change", async () => {
        await api(`/api/projects/${id}/items/${it.item_id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: sSel.value }) });
        toast("Saved");
      });
      const noteIn = h("input", { class: "note-input", type: "text", value: it.note || "", placeholder: "note…" });
      noteIn.addEventListener("change", async () => {
        await api(`/api/projects/${id}/items/${it.item_id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ note: noteIn.value }) });
        toast("Note saved");
      });
      const rm = h("button", { class: "btn sm" }, "Remove");
      rm.addEventListener("click", async () => {
        await api(`/api/projects/${id}/items/${it.item_id}`, { method: "DELETE" });
        toast("Removed"); render();
      });
      return h("tr", null,
        h("td", { class: "code-cell", style: "cursor:pointer", onclick: () => go(`/formula/${f.id}`) }, f.code),
        h("td", null, h("a", { href: `#/formula/${f.id}` }, f.name), h("div", { class: "subtle" }, `${cap(f.product_type || "")} · ${f.system_type || ""}`)),
        h("td", { class: "item-status" }, sSel),
        h("td", null, noteIn),
        h("td", { class: "r num" }, (f.completeness_score ?? "—") + ""),
        h("td", null, rm));
    });
    itemsBody.appendChild(h("div", { class: "table-wrap" }, h("table", { class: "grid" },
      h("thead", null, h("tr", null, h("th", null, "Code"), h("th", null, "Formula"),
        h("th", null, "Stage"), h("th", null, "Note"), h("th", { class: "r" }, "Complete"), h("th", null, ""))),
      h("tbody", null, rows))));
    itemsBody.appendChild(h("div", { style: "margin-top:12px" },
      h("button", { class: "btn sm", onclick: () => loadCompareFromItems(p) }, "▦ Compare these")));
  }

  // add-formula search
  const searchIn = h("input", { type: "text", placeholder: "Search formulas to add (code, name, type)…" });
  const searchRes = h("div", { style: "margin-top:8px" });
  const existingIds = new Set(p.items.map((i) => i.formula.id));
  const doSearch = debounce(async () => {
    const q = searchIn.value.trim();
    if (!q) { searchRes.innerHTML = ""; return; }
    const d = await api("/api/formulas?q=" + encodeURIComponent(q));
    searchRes.innerHTML = "";
    d.results.slice(0, 8).forEach((f) => {
      const already = existingIds.has(f.id);
      const add = h("button", { class: "btn sm" + (already ? "" : " primary"), disabled: already ? "disabled" : null },
        already ? "Added" : "Add");
      add.addEventListener("click", async () => {
        await api(`/api/projects/${id}/items`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ formula_id: f.id }) });
        toast("Added"); render();
      });
      searchRes.appendChild(h("div", { class: "pick-row" },
        h("div", null, h("span", { class: "pr-name" }, f.name), h("div", { class: "pr-sub" }, `${f.code} · ${cap(f.product_type || "")} · ${f.system_type || ""}`)),
        add));
    });
    if (!d.results.length) searchRes.appendChild(h("div", { class: "subtle" }, "No matches."));
  }, 220);
  searchIn.addEventListener("input", doSearch);
  itemsBody.appendChild(h("div", { style: "margin-top:18px;padding-top:14px;border-top:1px dashed var(--line-strong)" },
    h("div", { class: "s-label", style: "margin-bottom:6px" }, "Add a formula"), searchIn, searchRes));

  itemsPanel.appendChild(itemsBody);
  wrap.appendChild(itemsPanel);

  // project notes
  const notes = h("textarea", { rows: "4", placeholder: "Project notes — decisions, next steps, open questions…" }, p.notes || "");
  const saveNotes = h("button", { class: "btn sm primary", style: "margin-top:8px" }, "Save notes");
  saveNotes.addEventListener("click", async () => {
    await api(`/api/projects/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ notes: notes.value }) });
    toast("Notes saved");
  });
  wrap.appendChild(panel("Notes", h("div", null, notes, saveNotes)));

  setMain(wrap);
}

function loadCompareFromItems(p) {
  compare.ids.clear(); compare.cache = {};
  p.items.slice(0, 4).forEach((it) => { compare.ids.add(it.formula.id); compare.cache[it.formula.id] = it.formula; });
  updateCompareCount();
  if (p.items.length > 4) toast("Comparing first 4 of " + p.items.length);
  go("/compare");
}

function editProject(p) {
  const name = h("input", { type: "text", value: p.name });
  const desc = h("textarea", { rows: "3" }, p.description || "");
  const save = h("button", { class: "btn primary" }, "Save");
  save.addEventListener("click", async () => {
    if (!name.value.trim()) { name.focus(); return; }
    await api(`/api/projects/${p.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: name.value.trim(), description: desc.value.trim() || null }) });
    closeModal(); toast("Saved"); render();
  });
  openModal(modal("Edit project",
    h("div", null, h("label", { class: "field" }, h("span", null, "Name"), name),
      h("label", { class: "field" }, h("span", null, "Description"), desc)),
    h("div", null, h("button", { class: "btn", onclick: closeModal }, "Cancel"), save)));
}

function deleteProject(p) {
  const confirmBtn = h("button", { class: "btn primary" }, "Delete project");
  confirmBtn.addEventListener("click", async () => {
    await api(`/api/projects/${p.id}`, { method: "DELETE" });
    closeModal(); toast("Project deleted"); refreshProjectsCount(); go("/projects");
  });
  openModal(modal("Delete project",
    h("p", null, `Delete “${p.name}”? This removes the project and its saved formula list. The formulas themselves are not affected.`),
    h("div", null, h("button", { class: "btn", onclick: closeModal }, "Cancel"), confirmBtn)));
}

/* ============================================================
   Analysis panels: stability prediction + regulatory (reusable)
   ============================================================ */
function pill(status, label) { return h("span", { class: "pill " + status }, label); }

function analysisPanels(formulaId) {
  return h("div", null, stabilityPanel(formulaId), regulatoryPanel(formulaId));
}

function stabilityPanel(fid) {
  const out = h("div");
  const run = h("button", { class: "btn sm primary" }, "▸ Predict stability");
  run.addEventListener("click", () => runStability(fid, out, run));
  return h("div", { class: "panel" },
    h("div", { class: "panel-head" }, h("h2", null, "Stability prediction"),
      h("span", { class: "hint" }, "by analogy + rules")),
    h("div", { class: "panel-body" }, run, out));
}
async function runStability(fid, out, btn) {
  out.innerHTML = ""; if (btn) btn.disabled = true;
  out.appendChild(h("div", { class: "loading" }, "Analysing similar formulas…"));
  try {
    const d = await api("/api/predict/stability", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ formula_id: fid }) });
    out.innerHTML = "";
    const ph = d.predicted_ph, vis = d.predicted_viscosity;
    out.appendChild(h("div", { class: "predict-stats" },
      h("div", { class: "pstat" }, h("div", { class: "pl" }, "Predicted pH"),
        h("div", { class: "pv" }, ph.point != null ? String(ph.point) : "—",
          ph.point != null ? h("span", { class: "rng" }, ` (${ph.min}–${ph.max})`) : null),
        h("div", { class: "pb" }, ph.basis)),
      h("div", { class: "pstat" }, h("div", { class: "pl" }, "Predicted viscosity"),
        h("div", { class: "pv" }, vis.point != null ? Number(vis.point).toLocaleString() : "—",
          vis.point != null ? h("span", { class: "rng" }, ` ${vis.unit}`) : null),
        h("div", { class: "pb" }, vis.basis)),
      h("div", { class: "pstat" }, h("div", { class: "pl" }, "Overall"),
        h("div", { class: "pv", style: "font-size:19px;padding-top:4px" }, pill(d.overall.level, d.overall.label)),
        h("div", { class: "pb" }, `confidence: ${d.confidence.level} · ${d.confidence.basis}`))));
    const tests = h("div");
    d.tests.forEach((t) => tests.appendChild(h("div", { class: "verdict" },
      h("div", { class: "vh" }, h("span", { class: "vt" }, t.test), pill(t.level, t.label)),
      h("ul", null, t.reasons.map((r) => h("li", null, r))))));
    out.appendChild(tests);
    if (d.neighbours && d.neighbours.length) {
      out.appendChild(h("div", { style: "margin-top:12px" },
        h("div", { class: "s-label", style: "margin-bottom:6px" }, "Evidence — most similar formulas"),
        h("div", { class: "evidence" }, d.neighbours.map((n) => h("span", { class: "ev",
          onclick: () => go(`/formula/${n.id}`) },
          `${n.code} · ${Math.round(n.similarity * 100)}% · ${n.stability_status === "passed" ? "stable" : (n.stability_status || "untested").replace(/_/g, " ")}`)))));
    }
    out.appendChild(h("div", { class: "disclaimer" }, d.disclaimer));
  } catch (e) {
    out.innerHTML = ""; out.appendChild(h("div", { class: "callout amber" }, e.message));
  } finally { if (btn) btn.disabled = false; }
}

function regulatoryPanel(fid) {
  const out = h("div");
  const run = h("button", { class: "btn sm primary" }, "▸ Check regulatory & claims");
  run.addEventListener("click", () => runRegulatory(fid, out, run));
  return h("div", { class: "panel" },
    h("div", { class: "panel-head" }, h("h2", null, "Regulatory & claims"),
      h("span", { class: "hint" }, "from ingredient data")),
    h("div", { class: "panel-body" }, run, out));
}
async function runRegulatory(fid, out, btn) {
  out.innerHTML = ""; if (btn) btn.disabled = true;
  out.appendChild(h("div", { class: "loading" }, "Evaluating ingredients…"));
  try {
    const d = await api("/api/regulatory/evaluate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ formula_id: fid }) });
    out.innerHTML = "";
    if (d.eligible_claims.length) out.appendChild(h("div", { class: "callout", style: "margin-bottom:14px" },
      "Qualifies for: " + d.eligible_claims.join(" · ")));
    // claims
    out.appendChild(h("div", { class: "s-label", style: "margin:4px 0 6px" }, "Claims"));
    const claims = h("div");
    d.claims.forEach((c) => {
      const detail = c.offending.length ? "Blocked by: " + c.offending.join(", ")
        : c.unverified.length ? "Unverified: " + c.unverified.join(", ") : (c.note || "");
      claims.appendChild(h("div", { class: "claim-row" },
        h("div", { class: "cn" }, c.claim),
        pill(c.status, cap(c.status.replace(/_/g, " "))),
        detail ? h("div", { class: "cd" }, detail) : null));
    });
    out.appendChild(claims);
    // markets
    out.appendChild(h("div", { class: "s-label", style: "margin:16px 0 8px" }, "Market compliance"));
    const grid = h("div", { class: "market-grid" });
    d.markets.forEach((m) => {
      const flags = m.flags.length ? h("div", { class: "mflag" }, m.flags.map((f) => h("div", null, f.reason))) : null;
      grid.appendChild(h("div", { class: "market" },
        h("div", { class: "mname" }, m.market, pill(m.status, m.status === "clear" ? "clear" : (m.status === "review" ? "review" : "flagged"))),
        flags));
    });
    out.appendChild(grid);
    // flagged RM
    if (d.flagged_raw_materials.length) {
      out.appendChild(h("div", { class: "s-label", style: "margin:16px 0 8px" }, "Flagged raw materials"));
      d.flagged_raw_materials.forEach((r) => out.appendChild(h("div", { class: "kv-line" },
        h("b", null, r.ingredient + ": "), r.markets.map((m) => `${m.market} (${m.severity.replace(/_/g, " ")})`).join(" · "))));
    }
    out.appendChild(h("div", { class: "disclaimer" }, d.disclaimer));
  } catch (e) {
    out.innerHTML = ""; out.appendChild(h("div", { class: "callout amber" }, e.message));
  } finally { if (btn) btn.disabled = false; }
}

/* ============================================================
   Formula architect (generate from library)
   ============================================================ */
async function openArchitect(projectId) {
  const meta = await api("/api/meta");
  const cats = await getCategories();
  const intro = h("p", { class: "subtle", style: "margin:0 0 12px" },
    "Pick a category and (optionally) describe specifics — the architect composes a complete formula from your raw-material library at sensible levels balanced to 100%, and explains every choice. It understands sunscreens (UV-filter coverage), antiperspirants (aluminium salt) and more. A starting point to review and test, not a finished product.");

  const goal = h("input", { type: "text", placeholder: "e.g. broad-spectrum SPF 50 · lightweight · for oily skin" });
  const catSel = categorySelect(cats, "cream_ow", { allowBlank: true, blankLabel: "Auto (infer from description)" });
  const natMin = h("input", { type: "number", step: "1", placeholder: "min %" });
  const costMax = h("input", { type: "number", step: "0.1", placeholder: "max $/kg" });
  const mustInci = h("input", { type: "text", placeholder: "INCI, comma-separated (optional)" });
  const spf = h("input", { type: "number", step: "1", placeholder: "target SPF" });
  const spfField = h("label", { class: "field", style: "display:none" }, h("span", null, "Target SPF"), spf);
  const marketSel = h("select", null, [h("option", { value: "EU" }, "EU"), h("option", { value: "US" }, "US"), h("option", { value: "global" }, "Global (EU+US)")]);
  const syncSpf = () => { const c = categoryById(cats, catSel.value); spfField.style.display = (c && categoryFields(c).spf) ? "" : "none"; };
  catSel.addEventListener("change", syncSpf); syncSpf();

  const claims = new Set();
  const free = new Set();
  const mkToggle = (label, set, isFree) => {
    const t = h("div", { class: "toggle" + (isFree ? " free" : "") }, label);
    t.addEventListener("click", () => { if (set.has(label)) { set.delete(label); t.classList.remove("on"); } else { set.add(label); t.classList.add("on"); } });
    return t;
  };
  const claimToggles = h("div", { class: "toggle-chips" }, meta.performance_claims.map((c) => mkToggle(c, claims)));
  const freeToggles = h("div", { class: "toggle-chips" }, meta.free_from.map((c) => mkToggle(c, free, true)));
  const fld = (l, n) => h("label", { class: "field" }, h("span", null, l), n);

  const status = h("div");
  const readBrief = () => ({
    goal: goal.value.trim() || null, category: catSel.value || null,
    product_type: goal.value.trim() || null, claims: [...claims],
    naturalness_min: natMin.value ? parseFloat(natMin.value) : null,
    cost_max: costMax.value ? parseFloat(costMax.value) : null,
    spf_target: spf.value ? parseFloat(spf.value) : null,
    market: marketSel.value || "EU",
    free_from: [...free], required_inci: mustInci.value.split(",").map((x) => x.trim()).filter(Boolean),
    project_id: projectId || null,
  });
  const briefOk = (b) => { if (!b.goal && !b.category && !b.claims.length) { goal.focus(); toast("Pick a category or describe what to make"); return false; } return true; };
  async function doBuild(brief, btn) {
    status.innerHTML = ""; status.appendChild(h("div", { class: "loading" }, "Composing a formula from your library…"));
    if (btn) btn.disabled = true;
    try {
      const resp = await api("/api/architect/build", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(brief) });
      closeModal(); refreshProjectsCount(); go(`/design/${resp.formula_id}`); toast(`Generated ${resp.code} — review & test`);
    } catch (e) {
      if (btn) btn.disabled = false;
      status.innerHTML = ""; status.appendChild(h("div", { class: "callout amber" }, "Could not generate: " + e.message));
    }
  }
  const gen = h("button", { class: "btn primary" }, "✨ Generate formula");
  gen.addEventListener("click", () => { const b = readBrief(); if (briefOk(b)) doBuild(b, gen); });

  const cmp = h("button", { class: "btn" }, "⚖ Compare 3 variants");
  cmp.addEventListener("click", async () => {
    const b = readBrief(); if (!briefOk(b)) return;
    status.innerHTML = ""; status.appendChild(h("div", { class: "loading" }, "Composing 3 variants…"));
    cmp.disabled = true;
    try {
      const d = await api("/api/architect/variants", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) });
      cmp.disabled = false; status.innerHTML = "";
      const cards = h("div", { style: "display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin-top:10px" });
      d.variants.forEach((v) => {
        const s = v.summary || {};
        const line = (k, val) => h("div", { style: "font-size:12px" }, h("b", null, k + ": "), String(val));
        const buildBtn = h("button", { class: "btn sm primary", style: "margin-top:8px" }, "Build this");
        buildBtn.addEventListener("click", () => doBuild(Object.assign({}, b, v.patch || {}), buildBtn));
        cards.appendChild(h("div", { class: "callout", style: "margin:0" },
          h("div", { style: "font-weight:700;margin-bottom:6px" }, v.label),
          s.estimated_spf != null ? line("Est. SPF", s.estimated_spf + " · UVA-PF " + s.estimated_uva_pf) : null,
          s.filter_total != null ? line("Filters", s.filter_total + "%") : null,
          s.natural_origin_pct != null ? line("Natural", s.natural_origin_pct + "%") : null,
          s.cost_per_kg != null ? line("Est. cost/kg", "$" + s.cost_per_kg) : null,
          line("Ingredients", s.ingredient_count),
          line("Watch-outs", v.warning_count),
          buildBtn));
      });
      status.appendChild(h("div", { class: "subtle", style: "font-size:11.5px" }, "Same brief, three strategies — pick one to build as a draft design."));
      status.appendChild(cards);
    } catch (e) {
      cmp.disabled = false; status.innerHTML = ""; status.appendChild(h("div", { class: "callout amber" }, "Could not compare: " + e.message));
    }
  });

  const body = h("div", null, intro,
    h("div", { style: "display:grid;grid-template-columns:2fr 1fr 1fr;gap:12px" },
      fld("Category", catSel), fld("Market", marketSel), spfField),
    fld("Describe specifics (optional)", goal),
    h("div", { style: "display:grid;grid-template-columns:1fr 1fr;gap:12px" },
      fld("Min naturalness", natMin), fld("Max cost / kg", costMax)),
    fld("Target claims (optional)", claimToggles),
    fld("Free-from (optional)", freeToggles),
    fld("Must include (optional)", mustInci),
    h("div", { style: "margin-top:6px;display:flex;gap:8px" }, gen, cmp), status);
  openModal(modal("Generate a formula", body));
  setTimeout(() => goal.focus(), 50);
}

/* ============================================================
   Design create
   ============================================================ */
function categorySelect(categories, selectedId, opts) {
  opts = opts || {};
  const groups = {};
  (categories || []).forEach((c) => { (groups[c.group] = groups[c.group] || []).push(c); });
  const children = [];
  if (opts.allowBlank) children.push(h("option", { value: "" }, opts.blankLabel || "—"));
  Object.keys(groups).forEach((g) => {
    const og = h("optgroup", { label: g });
    groups[g].forEach((c) => { const o = h("option", { value: c.id }, c.label); if (c.id === selectedId) o.selected = true; og.appendChild(o); });
    children.push(og);
  });
  return h("select", null, children);
}

async function openDesignCreate(projectId, onCreated) {
  const cats = await getCategories();
  const name = h("input", { type: "text", placeholder: "e.g. Lightweight Day Lotion v1" });
  const catSel = categorySelect(cats, "cream_ow");
  const hint = h("div", { class: "subtle", style: "font-size:11.5px;margin-top:5px" });
  const paintHint = () => { const c = categoryById(cats, catSel.value); hint.textContent = c ? c.hint : ""; };
  catSel.addEventListener("change", paintHint); paintHint();
  const create = h("button", { class: "btn primary" }, "Create & open editor");
  create.addEventListener("click", async () => {
    if (!name.value.trim()) { name.focus(); return; }
    try {
      const d = await api("/api/designs", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name.value.trim(), project_id: projectId || null, category: catSel.value || null }) });
      closeModal();
      if (onCreated) onCreated(d); else go(`/design/${d.id}`);
    } catch (e) { toast("Create failed: " + e.message); }
  });
  openModal(modal("New formula design",
    h("div", null,
      h("label", { class: "field" }, h("span", null, "Design name"), name),
      h("label", { class: "field" }, h("span", null, "Category"), catSel, hint)),
    h("div", null, h("button", { class: "btn", onclick: closeModal }, "Cancel"), create)));
  setTimeout(() => name.focus(), 50);
}

/* ============================================================
   Design editor
   ============================================================ */
const DESIGN_SYSTEMS = ["OW", "WO", "gel_cream", "anhydrous", "surfactant", "aqueous"];
async function viewDesign(id) {
  const f = await api(`/api/formulas/${id}`);
  const wrap = h("div");
  wrap.appendChild(backLink(f.project_id ? "Project" : "Formulas", f.project_id ? `/project/${f.project_id}` : "/formulas"));
  wrap.appendChild(h("div", { class: "page-head" },
    h("div", { class: "flex-between" },
      h("div", null, h("div", { class: "eyebrow" }, `${f.code} · design`), h("h1", null, f.name || "Untitled design")),
      h("div", { style: "display:flex;gap:8px" },
        f.project_id ? h("button", { class: "btn sm", onclick: () => openArchitect(f.project_id) }, "✨ Generate") : null,
        h("button", { class: "btn sm", onclick: () => go(`/formula/${f.id}`) }, "View as record"),
        h("button", { class: "btn sm", onclick: () => deleteDesign(f) }, "Delete")))));

  if (f.internal_notes) {
    const lines = String(f.internal_notes).split("\n").filter((l) => l.trim());
    wrap.appendChild(h("div", { class: "callout" },
      h("div", { style: "font-weight:600;margin-bottom:4px" }, "How this was generated"),
      h("div", { style: "font-size:12.5px;white-space:pre-wrap" }, f.internal_notes)));
    void lines;
  }

  // ---- header editor ----
  const meta = await api("/api/meta");
  const cats = await getCategories();
  let curCat = categoryById(cats, f.category);
  let fl = categoryFields(curCat);
  const fields = {};
  const mk = (key, node, val) => { fields[key] = node; if (val != null) node.value = val; return node; };
  const sysSel = h("select", null, [h("option", { value: "" }, "—"), ...DESIGN_SYSTEMS.map((s) => h("option", { value: s }, cap(s.replace(/_/g, " "))))]);
  sysSel.value = f.system_type || "";
  const catSel = categorySelect(cats, f.category, { allowBlank: true, blankLabel: "—" });

  const claimToggleSet = new Set(f.claims || []);
  const claimToggles = h("div", { class: "toggle-chips" }, meta.performance_claims.map((c) => {
    const t = h("div", { class: "toggle" + (claimToggleSet.has(c) ? " on" : "") }, c);
    t.addEventListener("click", () => { if (claimToggleSet.has(c)) { claimToggleSet.delete(c); t.classList.remove("on"); } else { claimToggleSet.add(c); t.classList.add("on"); } });
    return t;
  }));

  const phMinLabel = h("label", { class: "field" }, h("span", null, "pH target min"), mk("ph_target_min", h("input", { type: "number", step: "0.1" }), f.ph_target_min));
  const phMaxLabel = h("label", { class: "field" }, h("span", null, "pH target max"), mk("ph_target_max", h("input", { type: "number", step: "0.1" }), f.ph_target_max));
  const spfLabel = h("label", { class: "field" }, h("span", null, "Target SPF"), mk("spf_target", h("input", { type: "number", step: "1" }), f.spf_target));
  const applyFields = () => {
    phMinLabel.style.display = fl.ph ? "" : "none";
    phMaxLabel.style.display = fl.ph ? "" : "none";
    spfLabel.style.display = fl.spf ? "" : "none";
  };
  catSel.addEventListener("change", () => {
    curCat = categoryById(cats, catSel.value); fl = categoryFields(curCat);
    if (curCat) sysSel.value = curCat.system;
    applyFields();
  });
  applyFields();

  const headerForm = h("div", { class: "panel" },
    h("div", { class: "panel-head" }, h("h2", null, "Design details"),
      h("button", { class: "btn sm primary", onclick: saveHeader }, "Save details")),
    h("div", { class: "panel-body" },
      h("div", { class: "finder-grid" },
        h("label", { class: "field" }, h("span", null, "Name"), mk("name", h("input", { type: "text" }), f.name)),
        h("label", { class: "field" }, h("span", null, "Code"), mk("code", h("input", { type: "text" }), f.code)),
        h("label", { class: "field" }, h("span", null, "Category"), catSel),
        h("label", { class: "field" }, h("span", null, "System (derived)"), sysSel),
        phMinLabel, phMaxLabel, spfLabel,
        h("label", { class: "field" }, h("span", null, "Emulsifier system"), mk("emulsifier_system", h("input", { type: "text" }), f.emulsifier_system)),
        h("label", { class: "field" }, h("span", null, "Preservative system"), mk("preservative_system", h("input", { type: "text" }), f.preservative_system)),
        h("label", { class: "field" }, h("span", null, "Rheology system"), mk("rheology_system", h("input", { type: "text" }), f.rheology_system))),
      h("label", { class: "field" }, h("span", null, "Target claims"), claimToggles),
      h("label", { class: "field" }, h("span", null, "Manufacturing method"), mk("manufacturing_method", h("textarea", { rows: "2" }), f.manufacturing_method))));
  wrap.appendChild(headerForm);

  async function saveHeader() {
    const body = {
      name: fields.name.value.trim(), code: fields.code.value.trim(),
      category: catSel.value || null, system_type: sysSel.value || null,
      ph_target_min: (fl.ph && fields.ph_target_min.value) ? parseFloat(fields.ph_target_min.value) : null,
      ph_target_max: (fl.ph && fields.ph_target_max.value) ? parseFloat(fields.ph_target_max.value) : null,
      spf_target: (fl.spf && fields.spf_target.value) ? parseFloat(fields.spf_target.value) : null,
      emulsifier_system: fields.emulsifier_system.value.trim() || null,
      preservative_system: fields.preservative_system.value.trim() || null,
      rheology_system: fields.rheology_system.value.trim() || null,
      manufacturing_method: fields.manufacturing_method.value.trim() || null,
      claims: [...claimToggleSet],
    };
    try { await api(`/api/formulas/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); toast("Saved"); viewDesign(id); }
    catch (e) { toast("Save failed: " + e.message); }
  }

  // ---- ingredients (reloadable) ----
  const ingHost = h("div", { class: "panel" });
  wrap.appendChild(ingHost);
  reloadDesignIngredients(id, ingHost);

  // ---- analysis ----
  wrap.appendChild(h("div", { class: "callout amber" },
    "Build the formula to ~100%, save details, then run the analyses below. Predictions are decision aids — confirm with bench testing and a regulatory specialist."));
  wrap.appendChild(analysisPanels(id));

  setMain(wrap);
}

async function reloadDesignIngredients(id, host) {
  const f = await api(`/api/formulas/${id}`);
  host.innerHTML = "";
  host.appendChild(h("div", { class: "panel-head" }, h("h2", null, "Ingredients"),
    h("span", { class: "hint" }, `${(f.phases || []).reduce((a, p) => a + p.ingredients.length, 0)} lines`)));
  const body = h("div", { class: "panel-body" });

  const allIngs = [];
  (f.phases || []).forEach((p) => p.ingredients.forEach((i) => allIngs.push({ ...i, phase_label: p.phase_label })));

  if (!allIngs.length) {
    body.appendChild(h("div", { class: "subtle", style: "padding:4px 0 10px" }, "No ingredients yet — add them below."));
  } else {
    const rows = allIngs.map((i) => {
      const pctIn = h("input", { class: "pct", type: "number", step: "0.01", value: i.percent_w_w });
      pctIn.addEventListener("change", async () => {
        await api(`/api/formulas/${id}/ingredients/${i.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ percent_w_w: parseFloat(pctIn.value) || 0 }) });
        reloadDesignIngredients(id, host);
      });
      const actChk = h("input", { type: "checkbox" }); actChk.checked = !!i.is_active;
      actChk.addEventListener("change", async () => {
        await api(`/api/formulas/${id}/ingredients/${i.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ is_active: actChk.checked }) });
      });
      const rm = h("button", { class: "btn sm" }, "✕");
      rm.addEventListener("click", async () => {
        await api(`/api/formulas/${id}/ingredients/${i.id}`, { method: "DELETE" });
        reloadDesignIngredients(id, host);
      });
      return h("tr", null,
        h("td", null, h("span", { class: "phase-tag" }, i.phase_label)),
        h("td", null, i.inci_name || "—", h("div", { class: "subtle" }, i.trade_name || ""),
          i.notes ? h("div", { class: "ing-why" }, i.notes) : null),
        h("td", { class: "r" }, pctIn),
        h("td", { class: "subtle" }, i.function || ""),
        h("td", { style: "text-align:center" }, actChk),
        h("td", null, rm));
    });
    body.appendChild(h("div", { class: "table-wrap di-table" }, h("table", { class: "grid" },
      h("thead", null, h("tr", null, h("th", null, "Phase"), h("th", null, "INCI / trade"),
        h("th", { class: "r" }, "% w/w"), h("th", null, "Function"), h("th", { style: "text-align:center" }, "Active"), h("th", null, ""))),
      h("tbody", null, rows))));
    const total = allIngs.reduce((a, i) => a + (i.percent_w_w || 0), 0);
    const good = Math.abs(total - 100) < 0.01;
    body.appendChild(h("div", { class: "total-row " + (good ? "good" : (total > 100 ? "bad" : "")) },
      h("span", null, "Total"), h("span", null, total.toFixed(2) + "%" + (good ? "  ✓" : (total > 100 ? "  over 100%" : "  (add to 100%)")))));
    body.appendChild(h("div", { class: "design-stats" },
      h("span", null, h("b", null, "Natural origin: "), f.natural_origin_pct != null ? f.natural_origin_pct + "%" : "—"),
      h("span", null, h("b", null, "Est. cost/kg: "), f.cost_per_kg != null ? money(f.cost_per_kg, f.cost_currency) : "—")));
  }

  // add-ingredient row with raw material search
  let selectedRm = null;
  const rmInput = h("input", { type: "text", placeholder: "Search raw material…" });
  const rmResults = h("div", { class: "rm-results", style: "display:none" });
  const phaseSel = h("select", null, ["A", "B", "C", "D"].map((p) => h("option", { value: p }, "Phase " + p)));
  const pctInput = h("input", { class: "pct", type: "number", step: "0.01", placeholder: "%" });
  const activeChk = h("input", { type: "checkbox" });
  const addBtn = h("button", { class: "btn sm primary" }, "Add");

  const doRmSearch = debounce(async () => {
    const q = rmInput.value.trim();
    if (!q) { rmResults.style.display = "none"; return; }
    const d = await api("/api/raw-materials?limit=20&q=" + encodeURIComponent(q));
    rmResults.innerHTML = "";
    d.results.slice(0, 8).forEach((r) => {
      const row = h("div", { class: "rr" }, h("div", null, r.trade_name),
        h("div", { class: "rsub" }, `${r.inci_name} · ${r.ingredient_category || ""}`));
      row.addEventListener("click", () => {
        selectedRm = r; rmInput.value = r.trade_name; rmResults.style.display = "none";
        if (r.functions && r.functions.length) activeChk.checked = (r.ingredient_category || "").toLowerCase().includes("active");
        if (r.ingredient_category && /emulsif/i.test(r.ingredient_category)) phaseSel.value = "B";
        else if (r.ingredient_category && /(emollient|silicone|occlusive|antioxidant)/i.test(r.ingredient_category)) phaseSel.value = "B";
        else if (r.ingredient_category && /preservativ/i.test(r.ingredient_category)) phaseSel.value = "C";
      });
      rmResults.appendChild(row);
    });
    rmResults.style.display = d.results.length ? "block" : "none";
  }, 200);
  rmInput.addEventListener("input", () => { selectedRm = null; doRmSearch(); });

  addBtn.addEventListener("click", async () => {
    if (!selectedRm) { rmInput.focus(); toast("Pick a raw material from the list"); return; }
    try {
      await api(`/api/formulas/${id}/ingredients`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_material_id: selectedRm.id, phase_label: phaseSel.value, percent_w_w: parseFloat(pctInput.value) || 0, is_active: activeChk.checked }) });
      reloadDesignIngredients(id, host);
    } catch (e) { toast("Add failed: " + e.message); }
  });

  body.appendChild(h("div", { class: "di-add" },
    h("label", { class: "field grow" }, h("span", null, "Raw material"), rmInput, rmResults),
    h("label", { class: "field" }, h("span", null, "Phase"), phaseSel),
    h("label", { class: "field" }, h("span", null, "% w/w"), pctInput),
    h("label", { class: "field", style: "text-align:center" }, h("span", null, "Active"), h("div", { style: "padding-top:8px" }, activeChk)),
    addBtn));

  // ---- UV filters & SPF (sunscreen categories only) ----
  const catsR = await getCategories();
  const flR = categoryFields(categoryById(catsR, f.category));
  if (flR.spf) {
    const filters = allIngs.filter((i) => (i.function || "").toLowerCase().includes("filter"));
    const ftot = filters.reduce((a, i) => a + (i.percent_w_w || 0), 0);
    const spfBox = h("div", { style: "margin-top:18px;padding-top:14px;border-top:1px dashed var(--line-strong)" });
    spfBox.appendChild(h("div", { class: "s-label", style: "margin-bottom:8px" }, "UV filters & SPF"));
    if (filters.length) {
      spfBox.appendChild(h("div", { class: "evidence" }, filters.map((i) =>
        h("span", { class: "ev" }, `${i.inci_name} · ${i.percent_w_w}%`))));
      spfBox.appendChild(h("div", { class: "design-stats", style: "margin-top:8px" },
        h("span", null, h("b", null, "Total UV filters: "), ftot.toFixed(2) + "%"),
        f.spf_target != null ? h("span", null, h("b", null, "Target SPF: "), f.spf_target) : null));
    } else {
      spfBox.appendChild(h("div", { class: "subtle" }, "No UV filters in this formula yet — add filters or generate a sunscreen."));
    }
    const estDiv = h("div", { class: "subtle", style: "margin-top:8px;font-size:12px" });
    spfBox.appendChild(estDiv);
    if (filters.length) {
      api(`/api/formulas/${id}/spf_estimate`).then((e) => {
        if (e && e.spf != null) {
          estDiv.innerHTML = "";
          estDiv.appendChild(h("span", null, h("b", null, "Estimated SPF ≈ " + e.spf), ` · UVA-PF ≈ ${e.uva_pf}` +
            (e.broad_ok ? " · meets UVA ≥ ⅓ SPF (est.)" : " · UVA below ⅓ SPF (est.)") + " — in-silico, indicative only"));
        }
      }).catch(() => {});
    }
    const copyText = filters.map((i) => `${i.inci_name}\t${i.percent_w_w}`).join("\n");
    const copyBtn = h("button", { class: "btn sm" }, "Copy filters");
    copyBtn.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(copyText); toast("Filters copied"); }
      catch (e) { toast("Copy not available — select the list above"); }
    });
    const basf = h("button", { class: "btn sm primary" }, "Open BASF Sunscreen Simulator ↗");
    basf.addEventListener("click", () => window.open(BASF_SIMULATOR_URL, "_blank", "noopener"));
    spfBox.appendChild(h("div", { style: "display:flex;gap:8px;margin-top:12px;flex-wrap:wrap" }, copyBtn, basf));
    spfBox.appendChild(h("div", { class: "disclaimer" },
      "Enter these filters and levels in the BASF Sunscreen Simulator to estimate SPF / UVA-PF / critical wavelength, then record the SPF in the design details above. Final SPF and broad-spectrum must be confirmed by testing; filter approvals and maximum levels vary by market — run the Regulatory check."));
    body.appendChild(spfBox);
  }

  host.appendChild(body);
}

function deleteDesign(f) {
  const confirmBtn = h("button", { class: "btn primary" }, "Delete design");
  confirmBtn.addEventListener("click", async () => {
    await api(`/api/formulas/${f.id}`, { method: "DELETE" });
    closeModal(); toast("Design deleted");
    go(f.project_id ? `/project/${f.project_id}` : "/formulas");
  });
  openModal(modal("Delete design",
    h("p", null, `Delete the design “${f.name}”? This removes the draft formula and its ingredients.`),
    h("div", null, h("button", { class: "btn", onclick: closeModal }, "Cancel"), confirmBtn)));
}

/* ============================================================
   Router
   ============================================================ */
function go(path) { location.hash = "#" + path; }
function parseHash() {
  const raw = location.hash.replace(/^#/, "") || "/dashboard";
  const parts = raw.split("/").filter(Boolean);
  return { view: parts[0] || "dashboard", arg: parts[1] };
}
async function render() {
  const { view, arg } = parseHash();
  // nav active state
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("active", a.getAttribute("data-view") === view));
  updateCompareCount();
  // instant feedback: never leave the previous page on screen while data loads
  setMain(h("div", { class: "page-load" }, h("div", { class: "spinner" }), "Loading…"));
  try {
    if (view === "dashboard") await viewDashboard();
    else if (view === "formulas") await viewFormulas();
    else if (view === "formula") await viewFormula(arg);
    else if (view === "finder") await viewFinder();
    else if (view === "materials") { rmState.activesOnly = false; await viewMaterials(); }
    else if (view === "material") await viewMaterial(arg);
    else if (view === "actives") { rmState.activesOnly = true; await viewMaterials(); }
    else if (view === "projects") await viewProjects();
    else if (view === "project") await viewProject(arg);
    else if (view === "design") await viewDesign(arg);
    else if (view === "stability") await viewAnalysis("stability", arg);
    else if (view === "regulatory") await viewAnalysis("regulatory", arg);
    else if (view === "compare") await viewCompare();
    else if (view === "import") await viewImport();
    else await viewDashboard();
  } catch (e) {
    setMain(h("div", null,
      h("div", { class: "page-head" }, h("h1", null, "Something went wrong")),
      h("div", { class: "callout amber" }, e.message),
      h("button", { class: "btn", onclick: () => go("/dashboard") }, "← Back to dashboard")));
  }
}
window.addEventListener("hashchange", render);
window.addEventListener("DOMContentLoaded", render);
render();
refreshProjectsCount();
