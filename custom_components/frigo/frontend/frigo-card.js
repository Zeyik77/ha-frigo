/* Carte Frigo et congélateur, servie par l'intégration frigo. */
const VERSION = "1.0.1";
const DOMAIN = "frigo";
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const NAMES = { frigo: "Frigo", congelateur: "Congélateur" };
const WORDS = /frigo|fridge|refrig|congel|freezer/i;

// Bleu quand tout va bien, orange à surveiller, rouge en alerte, gris sans mesure.
const [BLUE, ORANGE, RED, GREY] = ["#2196f3", "#ff9800", "#f44336", "#78909c"];
const TINTS = { normal: BLUE, porte: ORANGE, surveillance: ORANGE, alerte: RED, muet: GREY };

const num = (v, digits = 1) => Number(v).toLocaleString("fr-FR", { maximumFractionDigits: digits }).replace(/^-/, "−").replace(/^−0$/, "0");
const deg = (v) => `${num(v)}\u00a0°C`;
const lasting = (ms) => {
  const n = Math.max(1, Math.floor(ms / 6e4));
  return n < 60 ? `${n} min` : n < 2880 ? `${Math.floor(n / 60)}:${String(n % 60).padStart(2, "0")}` : `${Math.floor(n / 1440)} jours`;
};
const clock = (iso) => { const d = new Date(iso); return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`; };
const day = (iso) => {
  const d = new Date(iso); const t = new Date();
  const n = Math.round((new Date(t.getFullYear(), t.getMonth(), t.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 864e5);
  return n === 0 ? "Aujourd'hui" : n === 1 ? "Hier" : d.toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
};
// Après une heure, l'heure de début : « depuis 3:16 » se lirait comme une heure.
const since = (iso) => {
  const ms = Date.now() - new Date(iso);
  if (ms < 36e5) return ms < 6e4 ? "moins d'une minute" : lasting(ms);
  const d = day(iso);
  return `${d === "Aujourd'hui" ? "" : d === "Hier" ? "hier " : `le ${d} à `}${clock(iso)}`;
};
const local = (iso) => { const d = new Date(iso); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

/* ---------- dessins ---------- */
const line = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
const DOOR = line('<path d="M4 21h16M6 21V4l9-1.5V21M15 5h3v16"/><path d="M12 12v.01"/>');
const RANGE = line('<path d="M14 14.5V5a2.5 2.5 0 0 0-5 0v9.5a4.5 4.5 0 1 0 5 0z"/><path d="M11.5 9v8M18 5h2M18 9h2M18 13h2"/>');
const PLUG = line('<path d="M13 3 5.5 13.5H12L11 21l7.5-10.5H12z"/>');
const CHART = line('<path d="M4 20h16M7 16v-4M12 16V6M17 16v-7"/>');
const CHEVRON = line('<path d="m6 9 6 6 6-6"/>').replace("<svg", '<svg class="chev"');
const TOOTH = "M10.6 2h2.8l.5 2.6 1.9.8 2.2-1.5 2 2-1.5 2.2.8 1.9 2.7.5v2.8l-2.7.5-.8 1.9 1.5 2.2-2 2-2.2-1.5-1.9.8-.5 2.8h-2.8l-.5-2.7-1.9-.8-2.2 1.5-2-2 1.5-2.2-.8-1.9L2 13.4v-2.8l2.7-.5.8-1.9L4 6l2-2 2.2 1.5 1.9-.8z";
const GEAR = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${TOOTH}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><circle cx="12" cy="12" r="3.2" fill="none" stroke="currentColor" stroke-width="1.8"/></svg>`;

// Emblème de 120 x 64 : l'appareil, entouré d'un segment par jour sur 30 jours (le dernier, en haut, est aujourd'hui).
const [CX, CY, R] = [73, 32, 23];
const at = (deg_) => `${(CX + R * Math.sin(deg_ * Math.PI / 180)).toFixed(2)} ${(CY - R * Math.cos(deg_ * Math.PI / 180)).toFixed(2)}`;
const FLAKE = '<path class="ink" d="M0-4.6v9.2M-4-2.3l8 4.6M-4 2.3l8-4.6"/>';
const BODY = {
  frigo: { shut: '<rect class="box" x="-8" y="-13.5" width="16" height="26" rx="2.5"/><path class="ink" d="M-8-4H8M-4.5-9.5v2.5M-4.5-.5v5"/>',
    open: '<rect class="in" x="-10" y="-13.5" width="15" height="26" rx="2"/><path class="ink" d="M-8-6.500h11M-8 .5h11M-8 7h11"/><path class="box" d="M5-13.500 13-10.500V15.500L5 12.500z"/>' },
  congelateur: { shut: `<rect class="box" x="-9" y="-13.500" width="18" height="26" rx="2.500"/>${FLAKE}`,
    open: `<rect class="in" x="-11" y="-13.500" width="16" height="26" rx="2"/><g transform="translate(-3 0)">${FLAKE}</g><path class="box" d="M5-13.500 13-10.500V15.500L5 12.500z"/>` },
};
const badDays = (u) => new Set([...u.incidents, ...(u.alert ? [u.alert] : [])].map((i) => local(i.at)));
function scene(u, stage) {
  const bad = badDays(u);
  const ring = u.days.map((d, i) => {
    const mood = bad.has(d.date) ? " bad" : d.max === undefined ? " none" : i === u.days.length - 1 ? " now" : "";
    return `<path class="seg${mood}" d="M${at(i * 12 + 2)}A${R} ${R} 0 0 1 ${at(i * 12 + 10)}"/>`;
  }).join("");
  return `<g class="${stage}"><circle class="halo" cx="${CX}" cy="${CY}" r="30"/><circle class="halo far" cx="${CX}" cy="${CY}" r="41"/>${ring}<g transform="translate(${CX} ${CY + 0.4})">${BODY[u.key][u.door ? "open" : "shut"]}</g></g>`;
}

const CSS = `
:host{display:block;--moon:#f2b632;
--line:var(--divider-color,#8883);--soft:color-mix(in srgb,var(--primary-text-color,#222) 7%,transparent);--ink:var(--primary-text-color,#222);--mut:var(--secondary-text-color,#666);--card:var(--card-background-color,#fff);--tint:#2196f3}
*{box-sizing:border-box}ha-card{--accent:var(--tint);overflow:hidden;color:var(--ink);font-size:14px;line-height:1.4}
button{font:inherit;color:inherit;cursor:pointer;border:0;background:none;padding:0}
:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.hero{--pale:color-mix(in srgb,var(--tint) 62%,var(--ink));position:relative;display:flex;align-items:center;min-height:64px;padding:8px 112px 8px 16px;overflow:hidden;background:radial-gradient(circle at calc(100% - 47px) 50%,color-mix(in srgb,var(--tint) 50%,var(--card)),color-mix(in srgb,var(--tint) 15%,var(--card)) 75%)}
.hero svg{position:absolute;right:0;top:50%;width:120px;height:64px;margin-top:-32px;overflow:visible}.head{min-width:0}
.big{font-size:18px;line-height:1.25;font-weight:600;overflow-wrap:break-word}.sub{font-size:13px;color:color-mix(in srgb,var(--ink) 80%,transparent);overflow-wrap:anywhere}
.bar{height:4px;background:var(--tint)}
.halo{fill:none;stroke:var(--ink);stroke-opacity:.12}.far{stroke-opacity:.07}.seg{fill:none;stroke:var(--pale);stroke-width:3;stroke-opacity:.6}.seg.now{stroke-opacity:1}.seg.none{stroke-opacity:.18}.seg.bad{stroke:#ff9800;stroke-opacity:1;stroke-width:4.5}.alerte .seg.bad{stroke:#fff}
.box{fill:var(--tint);stroke:var(--pale);stroke-width:1.3;stroke-linejoin:round}.in{fill:color-mix(in srgb,#fff 82%,var(--tint));stroke:var(--pale);stroke-width:1.3}.scene .ink,.hero .ink{fill:none;stroke:#fff;stroke-width:1.7;stroke-linecap:round}.hero .in~.ink,.hero .in~g .ink{stroke:color-mix(in srgb,var(--tint) 75%,#000);stroke-width:1.3}.muet .box{fill:color-mix(in srgb,var(--tint) 60%,transparent)}
.tabs{display:flex;padding:0 8px;border-bottom:1px solid var(--line)}.tabs button{flex:1;min-height:44px;color:var(--mut);border-bottom:3px solid transparent;white-space:nowrap}.tabs em{font-style:normal;font-size:13px;margin-left:5px;font-variant-numeric:tabular-nums}.tabs .hot em{color:color-mix(in srgb,#f44336 75%,var(--ink));font-weight:600}
.tabs .gear{flex:0 0 52px;display:grid;place-items:center}.gear svg{width:22px;height:22px}.tabs button[aria-selected=true]{color:var(--ink);font-weight:600;border-color:var(--accent)}.tabs button[aria-selected=true] em{font-weight:400}
.body{padding:14px 16px 16px;display:grid;gap:14px}
.ghost{min-height:44px;padding:6px 14px;border-radius:12px;background:var(--soft)}
.warn{border-radius:12px;padding:10px 12px;background:color-mix(in srgb,var(--moon) 20%,transparent);display:grid;gap:10px}
.facts{display:grid;gap:2px}.fact{display:flex;align-items:center;gap:12px;width:100%;min-height:44px;text-align:left}.fact svg{width:22px;height:22px;flex:none;color:var(--mut)}.fact span{flex:1;min-width:0}.fact b{font-weight:600;font-variant-numeric:tabular-nums;text-align:right}.fact.on svg,.fact.on b{color:color-mix(in srgb,#ff9800 85%,var(--ink))}
.ops{display:grid;gap:8px;border-top:1px solid var(--line);padding-top:6px;margin-bottom:-6px}.note{color:var(--mut);font-size:13px;margin:0}
.sum{display:flex;align-items:center;gap:12px;width:100%;min-height:44px;text-align:left}.sum b{flex:1;font-weight:600}.sum svg{width:22px;height:22px;flex:none;color:var(--mut)}[aria-expanded=true]>.chev{transform:rotate(180deg)}
.chart{position:relative;padding-right:44px}.chart svg{display:block;width:100%;height:84px;overflow:visible}.chart rect{fill:color-mix(in srgb,#2196f3 70%,var(--card))}.chart .bad{fill:#ff9800}.chart .none{fill:var(--mut);opacity:.35}.chart line{stroke:var(--mut);stroke-dasharray:3 3;vector-effect:non-scaling-stroke}
.chart i{position:absolute;right:0;font-style:normal;font-size:12px;color:var(--mut);transform:translateY(-50%);font-variant-numeric:tabular-nums}.axis{display:flex;justify-content:space-between;padding-right:44px;font-size:12px;color:var(--mut)}
.incs{list-style:none;margin:0;padding:0}.incs li{display:flex;align-items:center;gap:12px;min-height:44px}.incs div{flex:1;min-width:0}.incs p{margin:0;font-size:13px;color:var(--mut)}.incs b{font-weight:600;font-variant-numeric:tabular-nums}
.set{display:grid;gap:8px}.set+.set{border-top:1px solid var(--line);padding-top:14px}.set h3{margin:0;font-size:15px;font-weight:600}
.set>label:not(.tog){display:grid;gap:4px;font-size:13px;color:var(--mut);min-width:0}
.field{-webkit-appearance:none;appearance:none;width:100%;min-width:0;min-height:48px;padding:8px 36px 8px 12px;border:0;border-radius:12px;color:var(--ink);font:inherit;font-size:16px;text-overflow:ellipsis;background:var(--soft) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23888' stroke-width='2' stroke-linecap='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E") no-repeat right 10px center/20px}.field option{background:var(--card);color:var(--ink)}
.step{display:flex;align-items:center;gap:4px;min-height:48px}.step span{flex:1}.step button{width:44px;height:44px;border-radius:12px;background:var(--soft);font-size:22px;line-height:1}.step output{min-width:72px;text-align:center;font-weight:600;font-variant-numeric:tabular-nums}
.tog{display:flex;align-items:center;gap:12px;min-height:44px;cursor:pointer}.tog span{flex:1;min-width:0;overflow-wrap:anywhere}.tog small{display:block;font-size:12px;color:var(--mut)}
.tog input{-webkit-appearance:none;appearance:none;flex:none;position:relative;width:48px;height:28px;margin:0;border-radius:14px;background:color-mix(in srgb,var(--ink) 22%,transparent);cursor:pointer;transition:background .2s}.tog input::after{content:"";position:absolute;top:3px;left:3px;width:22px;height:22px;border-radius:50%;background:#fff;box-shadow:0 1px 3px #0006;transition:transform .2s}.tog input:checked{background:#2196f3}.tog input:checked::after{transform:translateX(20px)}
@keyframes wave{0%{transform:scale(.7);stroke-opacity:.7}100%{transform:scale(1.5);stroke-opacity:0}}
.alerte .halo{stroke:#ff4b3e;stroke-width:3;transform-origin:73px 32px;animation:wave 2.4s ease-out infinite}.alerte .far{animation-delay:-1.2s}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
`;

class FrigoCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._html = {};
    this._wait = {}; // réglages envoyés, pas encore confirmés par Home Assistant
    this._timers = {};
  }

  static getStubConfig() { return {}; }

  static getConfigForm() {
    return {
      schema: [
        { name: "appliance", selector: { select: { mode: "dropdown", options: [{ value: "both", label: "Les deux" }, { value: "frigo", label: "Frigo" }, { value: "congelateur", label: "Congélateur" }] } } },
        { name: "compact", selector: { boolean: {} } },
      ],
      computeLabel: (s) => (s.name === "compact" ? "Version compacte (bannière seule)" : "Appareil affiché"),
    };
  }

  setConfig(config) {
    if (config.appliance && config.appliance !== "both" && !NAMES[config.appliance]) throw new Error("appliance : frigo, congelateur ou both");
    this._config = config; this._html = {};
    if (this._hass) this._render();
  }

  getCardSize() { return this._config?.compact ? 2 : 6; }
  getGridOptions() { return { columns: 12, min_columns: 6 }; }

  connectedCallback() {
    this._tick = setInterval(() => this._render(), 30000);
    if (this._bound) return;
    this._bound = true;
    const root = this.shadowRoot;
    root.addEventListener("click", (e) => this._click(e));
    root.addEventListener("change", (e) => {
      const { key, phone } = e.target.dataset;
      this._hold = false;
      if (phone) {
        const chosen = this._common("notify");
        this._set("", "notify", e.target.checked ? [...chosen, phone] : chosen.filter((p) => p !== phone));
      } else if (key) {
        const [unit, name] = key.split(":");
        this._set(unit, name, e.target.type === "checkbox" ? e.target.checked : "number" in e.target.dataset ? Number(e.target.value) : e.target.value);
      }
    });
    // Une liste déroulante se fermerait si la carte se redessinait.
    root.addEventListener("focusin", (e) => { if (e.target.tagName === "SELECT") this._hold = true; });
    root.addEventListener("focusout", (e) => { if (e.target.tagName === "SELECT") { this._hold = false; setTimeout(() => this._render(), 300); } });
  }

  disconnectedCallback() { clearInterval(this._tick); this._hold = false; }

  set hass(hass) {
    const before = this._state;
    this._hass = hass;
    const known = hass.states["sensor.frigo_congelateur_etat"];
    this._state = known?.attributes.integration === DOMAIN ? known
      : Object.values(hass.states).find((s) => s.entity_id.startsWith("sensor.") && s.attributes.integration === DOMAIN);
    if (before !== this._state || !this._html.head) this._render();
  }

  _toast(message) { this.dispatchEvent(new CustomEvent("hass-notification", { bubbles: true, composed: true, detail: { message } })); }

  async _call(service, data = {}) {
    try {
      await this._hass.callService(DOMAIN, service, data, undefined, false); // l'erreur est affichée ici
      return true;
    } catch (err) {
      this._toast((err?.message || "Action refusée").replace(/^Validation error: /, ""));
      return false;
    }
  }

  // Affiche le choix tout de suite ; plusieurs appuis rapprochés partent en un seul envoi.
  _set(unit, name, value, delay = 0) {
    const key = `${unit}:${name}`;
    this._wait[key] = value;
    this._render();
    clearTimeout(this._timers[key]);
    this._timers[key] = setTimeout(async () => {
      const done = await this._call("configure", { ...(unit ? { appliance: unit } : {}), [name]: value });
      setTimeout(() => {
        if (this._wait[key] !== value) return;
        delete this._wait[key];
        this._html.body = null;
        this._render();
      }, done ? 1000 : 0);
    }, delay);
  }

  _common(name) { return this._wait[`:${name}`] ?? this._state.attributes.settings[name]; }
  _own(u, name) { return this._wait[`${u.key}:${name}`] ?? u.settings[name]; }

  async _click(e) {
    const b = e.target.closest("[data-do]");
    if (!b) return;
    const { do: act, arg } = b.dataset;
    if (act === "tab") this._tab = arg === "reglages" && this._tab === arg ? null : arg;
    else if (act === "all") this._all = !this._all;
    else if (act === "info") return this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: arg } }));
    else if (act === "seen") { if (await this._call("acknowledge", { appliance: arg })) this._toast("Rappels arrêtés"); }
    else if (act === "test") { if (await this._call("test")) this._toast("Notification d'essai envoyée"); }
    else if (act === "step") {
      const [unit, name] = arg.split(":");
      const u = this._state.attributes.appliances.find((x) => x.key === unit);
      return this._set(unit, name, Math.min(30, Math.max(-40, this._own(u, name) + Number(b.dataset.by))), 700);
    }
    this._render();
  }

  _put(id, html) {
    if (this._html[id] === html) return;
    this._html[id] = html;
    this.shadowRoot.getElementById(id).innerHTML = html;
  }

  _render() {
    if (!this._config || !this._hass || this._hold) return;
    const root = this.shadowRoot;
    if (!root.getElementById("body")) {
      root.innerHTML = `<style>${CSS}</style><ha-card><div class="hero"><div class="head" id="head" role="status"></div><svg viewBox="0 0 120 64" aria-hidden="true" id="scene"></svg></div><div class="bar"></div><div id="tabs"></div><div id="body"></div></ha-card>`;
      this._html = {};
    }
    const st = this._state;
    const body = (html) => { root.getElementById("body").className = html ? "body" : ""; this._put("body", html); };
    if (!st?.attributes.appliances) {
      this._put("scene", ""); this._put("tabs", "");
      this._put("head", '<div class="big">Frigo et congélateur</div>');
      return body(`<p class="note">${st ? "L'intégration démarre…" : "Ajoute d'abord l'intégration « Frigo et congélateur » dans Paramètres → Appareils et services."}</p>`);
    }
    const only = NAMES[this._config.appliance] ? this._config.appliance : null;
    const all = st.attributes.appliances.filter((u) => !only || u.key === only);
    const used = all.filter((u) => u.settings.temperature);
    const setup = this._tab === "reglages";
    // Tant qu'aucun onglet n'est touché, l'appareil en alerte passe devant.
    const shown = used.find((u) => u.key === this._unit(used)) ?? all[0];
    const stage = shown.settings.temperature ? shown.stage : "muet";
    root.querySelector("ha-card").style.setProperty("--tint", TINTS[stage]);
    this._put("scene", scene(shown, stage));
    this._put("head", this._head(shown, stage));
    if (this._config.compact) { this._put("tabs", ""); return body(this._alert(shown)); }
    const tab = (u) => `<button role="tab" class="${u.stage === "alerte" ? "hot" : ""}" data-do="tab" data-arg="${u.key}" aria-selected="${!setup && u === shown}">${NAMES[u.key]}${used.length > 1 && u.value !== null ? `<em>${num(u.value)}°</em>` : ""}</button>`;
    this._put("tabs", `<div class="tabs" role="tablist">${used.map(tab).join("")}<button role="tab" class="gear" data-do="tab" data-arg="reglages" aria-label="Réglages" aria-selected="${setup}">${GEAR}</button></div>`);
    if (setup) return body(this._settings(all));
    if (!used.length) return body('<p class="note">Choisis un capteur de température derrière la roue crantée.</p>');
    body(this._alert(shown) + this._facts(shown) + this._month(shown));
  }

  _unit(used) {
    if (NAMES[this._tab]) this._last = this._tab;
    return this._last ?? (used.find((u) => u.stage === "alerte") ?? used.find((u) => u.stage !== "normal") ?? used[0])?.key;
  }

  _head(u, stage) {
    const text = (title, sub) => `<div class="big">${title}</div><div class="sub">${sub}</div>`;
    const name = NAMES[u.key];
    if (!u.settings.temperature) return text(name, "Aucun capteur choisi");
    if (u.value === null) return text(name, "Le capteur ne répond pas");
    const limit = (side) => (side === "haut" ? `au-dessus de ${deg(u.settings.high)}` : `en dessous de ${deg(u.settings.low)}`);
    const why = {
      alerte: () => (u.alert.back ? `${name}, revient à la normale` : `${name}, trop ${u.alert.side === "haut" ? "chaud" : "froid"} depuis ${since(u.alert.at)}`),
      muet: () => `${name}, mesure ancienne : capteur muet`,
      surveillance: () => `${name}, ${limit(u.pending.side)} depuis ${since(u.pending.at)}`,
      porte: () => `${name}, porte ouverte depuis ${since(u.door.at)}`,
      normal: () => `${name}, tout va bien`,
    }[stage];
    return text(deg(u.value), why());
  }

  _alert(u) {
    if (u.alert && !u.alert.seen && this._common("notify").length && this._common("repeat")) return `<button class="ghost" data-do="seen" data-arg="${u.key}">J'ai vu, arrêter les rappels</button>`;
    return "";
  }

  _facts(u) {
    const today = u.days.at(-1);
    const s = u.settings;
    const row = (icon, label, value, entity, on) => `<button class="fact${on ? " on" : ""}" data-do="info" data-arg="${esc(entity)}">${icon}<span>${label}</span><b>${value}</b></button>`;
    const range = today.max === undefined ? "Pas de mesure" : today.min === today.max ? deg(today.max) : `${num(today.min)} à ${deg(today.max)}`;
    const opens = today.opens ? `${today.opens} ouverture${today.opens > 1 ? "s" : ""}` : "Pas ouverte";
    return `<div class="facts">${row(RANGE, "Aujourd'hui", range, s.temperature)}${s.door ? row(DOOR, "Porte", u.door ? `Ouverte depuis ${since(u.door.at)}` : opens, s.door, !!u.door) : ""}${s.power && u.power !== null ? row(PLUG, "Consommation", `${num(u.power, 0)} W`, s.power) : ""}</div>`;
  }

  _month(u) {
    const n = u.incidents.length + (u.alert ? 1 : 0);
    const title = n ? `${n} alerte${n > 1 ? "s" : ""} en 30 jours` : "Aucune alerte en 30 jours";
    const opens = u.days.reduce((t, d) => t + (d.opens ?? 0), 0);
    const known = u.days.filter((d) => d.max !== undefined);
    let more = "";
    if (this._all && known.length) {
      const all = [...(u.alert ? [u.alert] : []), ...u.incidents];
      const items = all.slice(0, 5).map((i) => `<li><div>${day(i.at)}, ${clock(i.at)}<p>${i.end ? `Pendant ${lasting(new Date(i.end) - new Date(i.at))}` : "En cours"}</p></div><b>${deg(i.peak)}</b></li>`).join("");
      const total = all.reduce((t, i) => t + (new Date(i.end ?? Date.now()) - new Date(i.at)), 0);
      const notes = [n > 5 ? "Les 5 dernières sont affichées" : "", n > 1 ? `Durée totale : ${lasting(total)}` : "", opens ? `Porte : ${opens} ouverture${opens > 1 ? "s" : ""} en 30 jours` : ""].filter(Boolean);
      more = `${this._chart(u, known)}${items ? `<ul class="incs">${items}</ul>` : ""}${notes.length ? `<p class="note">${notes.join(". ")}.</p>` : ""}`;
    }
    return `<div class="ops"><button class="sum" data-do="all" aria-expanded="${!!this._all}">${CHART}<b>${title}</b>${CHEVRON}</button>${more}</div>`;
  }

  // Une barre par jour, de la température la plus basse à la plus haute.
  _chart(u, known) {
    const { high, low } = u.settings;
    const limits = [high, ...(low === null ? [] : [low])];
    const top = Math.max(high, ...known.map((d) => d.max));
    const bottom = Math.min(...limits, ...known.map((d) => d.min));
    const pad = (top - bottom || 1) * 0.06;
    const y = (v) => 84 * (top + pad - v) / (top - bottom + 2 * pad);
    const bad = badDays(u);
    const bars = u.days.map((d, i) => {
      if (d.max === undefined) return `<rect class="none" x="${i * 10 + 4}" y="81" width="2" height="2"/>`;
      const h = Math.max(3, y(d.min) - y(d.max));
      return `<rect class="${bad.has(d.date) ? "bad" : ""}" x="${i * 10 + 2}" y="${y(d.max).toFixed(1)}" width="6" height="${h.toFixed(1)}" rx="2"/>`;
    }).join("");
    return `<div><div class="chart" role="img" aria-label="Températures des 30 derniers jours, de ${deg(Math.min(...known.map((d) => d.min)))} à ${deg(Math.max(...known.map((d) => d.max)))}"><svg viewBox="0 0 300 84" preserveAspectRatio="none">${limits.map((v) => `<line x1="0" x2="300" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"/>`).join("")}${bars}</svg>${limits.map((v) => `<i style="top:${y(v).toFixed(1)}px">${deg(v)}</i>`).join("")}</div><div class="axis"><span>Il y a 30 jours</span><span>Aujourd'hui</span></div></div>`;
  }

  /* ---------- réglages ---------- */
  _options(domain, classes, unit, chosen) {
    const { states } = this._hass;
    const name = (s) => s.attributes.friendly_name || s.entity_id;
    const list = Object.values(states).filter((s) => s.entity_id.startsWith(`${domain}.`) && s.attributes.integration !== DOMAIN
      && (classes.includes(s.attributes.device_class) || (unit && s.attributes.unit_of_measurement === unit)));
    const first = (s) => (WORDS.test(`${s.entity_id} ${name(s)}`) ? 0 : 1);
    list.sort((a, b) => first(a) - first(b) || name(a).localeCompare(name(b), "fr"));
    if (chosen && !list.some((s) => s.entity_id === chosen)) list.unshift(states[chosen] ?? { entity_id: chosen, attributes: {} });
    return [["", "Aucun"], ...list.map((s) => [s.entity_id, name(s)])];
  }

  _settings(all) {
    const select = (key, label, value, options, number) => `<label>${label}<select class="field" data-key="${key}"${number ? " data-number" : ""}>${options.map(([v, l]) => `<option value="${esc(v)}"${v === value ? " selected" : ""}>${esc(l)}</option>`).join("")}</select></label>`;
    const minutes = (values, value, none) => [...new Set([...values, value])].sort((a, b) => a - b).map((v) => [v, v ? `${v} min` : none]);
    const toggle = (data, on, label, sub = "") => `<label class="tog"><span>${label}${sub ? `<small>${sub}</small>` : ""}</span><input type="checkbox" role="switch" ${data}${on ? " checked" : ""}></label>`;
    const units = all.map((u) => {
      const step = (name, label) => `<div class="step"><span>${label}</span><button data-do="step" data-arg="${u.key}:${name}" data-by="-0.5" aria-label="Baisser, ${label}">−</button><output>${deg(this._own(u, name))}</output><button data-do="step" data-arg="${u.key}:${name}" data-by="0.5" aria-label="Monter, ${label}">+</button></div>`;
      const pick = (name, label, domain, classes, unit) => select(`${u.key}:${name}`, label, this._own(u, name), this._options(domain, classes, unit, this._own(u, name)));
      return `<div class="set"><h3>${NAMES[u.key]}</h3>${pick("temperature", "Capteur de température", "sensor", ["temperature"], "°C")}
        ${this._own(u, "temperature") ? `${step("high", "Trop chaud au-dessus de")}${u.settings.low === null ? "" : step("low", "Trop froid en dessous de")}
        ${select(`${u.key}:delay`, "Prévenir après", this._own(u, "delay"), minutes([5, 10, 15, 20, 30, 45, 60], this._own(u, "delay")), true)}
        ${pick("door", "Capteur de porte (facultatif)", "binary_sensor", ["door", "opening", "window", "garage_door"])}
        ${this._own(u, "door") ? select(`${u.key}:door_delay`, "Prévenir si la porte reste ouverte", this._own(u, "door_delay"), minutes([0, 1, 2, 3, 5, 10], this._own(u, "door_delay"), "Jamais"), true) : ""}
        ${pick("power", "Prise connectée (facultatif)", "sensor", ["power"], "W")}` : ""}</div>`;
    }).join("");
    const chosen = this._common("notify");
    const phones = [...new Set([...Object.keys(this._hass.services?.notify ?? {}).filter((s) => s.startsWith("mobile_app_")).map((s) => `notify.${s}`), ...chosen])].sort();
    const label = (p) => { const s = p.replace(/^notify\.(mobile_app_)?/, "").replaceAll("_", " "); return s.replace(/^iphone/i, "iPhone").replace(/^ipad/i, "iPad").replace(/ (\p{L})/gu, (m) => m.toUpperCase()).replace(/^\p{Ll}(?!P(?:hone|ad))/u, (m) => m.toUpperCase()); };
    return `${units}<div class="set"><h3>Notifications</h3>${phones.map((p) => toggle(`data-phone="${esc(p)}"`, chosen.includes(p), esc(label(p)))).join("") || '<p class="note">Aucun téléphone avec l\'application Home Assistant.</p>'}
      ${select(":repeat", "Rappel tant que ça dure", this._common("repeat"), minutes([0, 10, 15, 30, 60, 120], this._common("repeat"), "Aucun"), true)}
      ${toggle('data-key=":critical"', this._common("critical"), "Alerte critique", "Sonne fort, même en silencieux")}
      ${toggle('data-key=":back"', this._common("back"), "Retour à la normale")}
      ${toggle('data-key=":silent"', this._common("silent"), "Capteur muet", "Pile vide ou connexion perdue")}
      ${chosen.length ? '<button class="ghost" data-do="test">Envoyer un essai</button>' : ""}</div>`;
  }
}

if (!customElements.get("frigo-card")) {
  customElements.define("frigo-card", FrigoCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: "frigo-card", name: "Frigo et congélateur", description: "Température, porte, alertes et 30 derniers jours", preview: true });
  console.info(`frigo-card ${VERSION}`);
}
