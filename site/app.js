"use strict";

// data.js собирает ballon/build.py, pool.js держит всех полевых игроков для выбора пары.
// kane и mbappe здесь названия двух сторон: первый и второй выбранный игрок.
const POOL = window.POOL;
// две страницы из одной разметки: обычное сравнение и разбор спора о «Золотом мяче»
const BALL = document.body.dataset.page === "ball";
for (const node of document.querySelectorAll(`[data-only="${BALL ? "compare" : "ball"}"]`)) node.remove();
const byName = (name) => POOL.players.find((other) => other.name === name).id;
const BALL_IDS = window.DATA.players.filter((p) => p.subject).map((p) => byName(p.name));
const DEFAULT_IDS = BALL ? BALL_IDS : window.DEFAULT_PAIR.map(byName);
const PAIR = (() => {
  if (BALL) return BALL_IDS;
  const ids = window.CHOSEN;
  return ids[0] !== ids[1] ? ids : DEFAULT_IDS;
})();
const D = BALL ? window.DATA : window.buildPair(window.DATA, POOL, PAIR, window.CHUNKS, { trophies: false });
const player = (name) => POOL.players.find((other) => other.name === name);
const KEYS = ["kane", "mbappe"];

// название проекта на обоих языках пишется латиницей
const NAME = "Sofist";

const saved = (key) => {
  try { return localStorage.getItem(key); } catch (e) { return null; }
};
const remember = (key, value) => {
  try { localStorage.setItem(key, value); return true; } catch (e) { return false; }
};
const asked = new URLSearchParams(window.location.search).get("lang");
const LANG = ["ru", "en"].includes(asked) ? asked
  : saved("lang") || (/^(ru|uk|be|kk)/i.test(navigator.language) ? "ru" : "en");
const LOCALE = LANG === "ru" ? "ru-RU" : "en-GB";

// строка на двух языках прямо на месте; имена и подписи из data.js переводит en.js
const L = (ru, en) => (LANG === "ru" ? ru : en);
const tr = (text) => (LANG === "ru" ? text : window.EN.data[text] ?? text);

const short = (player) => tr(player.short);
// страны в данных записаны по-английски
const COUNTRIES = {
  "Algeria": "Алжир", "Argentina": "Аргентина", "Australia": "Австралия",
  "Austria": "Австрия", "Belgium": "Бельгия", "Bosnia and Herzegovina": "Босния и Герцеговина",
  "Brazil": "Бразилия", "Canada": "Канада", "Colombia": "Колумбия",
  "Croatia": "Хорватия", "Czechia": "Чехия", "DR Congo": "ДР Конго",
  "Ecuador": "Эквадор", "Egypt": "Египет", "England": "Англия",
  "France": "Франция", "Germany": "Германия", "Ghana": "Гана",
  "Haiti": "Гаити", "Ivory Coast": "Кот-д’Ивуар", "Japan": "Япония",
  "Jordan": "Иордания", "Mexico": "Мексика", "Morocco": "Марокко",
  "Netherlands": "Нидерланды", "New Zealand": "Новая Зеландия", "Norway": "Норвегия",
  "Panama": "Панама", "Paraguay": "Парагвай", "Portugal": "Португалия",
  "Saudi Arabia": "Саудовская Аравия", "Scotland": "Шотландия", "Senegal": "Сенегал",
  "South Africa": "ЮАР", "South Korea": "Южная Корея", "Spain": "Испания",
  "Sweden": "Швеция", "Switzerland": "Швейцария", "Tunisia": "Тунис",
  "Turkiye": "Турция", "USA": "США", "Uruguay": "Уругвай",
  "Uzbekistan": "Узбекистан",
};
const countryName = (name) => (LANG === "ru" ? COUNTRIES[name] ?? name : tr(name));
const subjects = D.players.filter((p) => p.subject);
const byKey = { kane: subjects[0], mbappe: subjects[1] };
// у тех, для кого нет короткого имени, берётся фамилия; однофамильцев называем полностью
const PARTICLES = /^(van|von|de|da|di|del|der|den|dos|du|le|la|el|al)$/i;
const lastName = (name) => {
  const parts = name.split(" ");
  let from = parts.length - 1;
  while (from > 1 && PARTICLES.test(parts[from - 1])) from -= 1;
  return parts.slice(from).join(" ");
};
const capital = (text) => text[0].toUpperCase() + text.slice(1);
const surname = (p) => (p.short === p.name ? capital(lastName(p.name)) : tr(p.short));
const SHORT = Object.fromEntries(KEYS.map((key, i) => {
  const own = surname(byKey[key]);
  return [key, own === surname(byKey[KEYS[1 - i]]) ? byKey[key].name : own];
}));
const keyOf = (name) => KEYS.find((key) => byKey[key].short === name) || "";
const profile = (key) => D.profiles[byKey[key].name];
const blockTitle = Object.fromEntries(D.blocks.map((b) => [b.code, tr(b.title)]));
const blockHint = Object.fromEntries(D.blocks.map((b) => [b.code, tr(b.hint)]));
const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const EASE = "cubic-bezier(.22, 1, .36, 1)";

// в предпросмотре страница открыта в рамке: адрес там не меняется, переходы и загрузки закрыты
const FRAMED = window.self !== window.top;
const CODES = D.blocks.map((b) => b.code);
const WEIGHT_SUM = Object.values(D.weights).reduce((a, b) => a + b, 0);
const SLIDER_MAX = 50;
const onSliders = (w) => window.WEIGHTS.fit(w, WEIGHT_SUM, SLIDER_MAX);
// веса из ссылки; если пара из ссылки не нашлась, они ни к чему
let oldLink = false; // ссылка из версии, где был блок «Реализация»
const ASKED_WEIGHTS = (() => {
  let text = new URLSearchParams(window.location.search).get("w");
  if (FRAMED) try { text = sessionStorage.getItem("w") || text; } catch (e) { /* память закрыта */ }
  const found = window.LOST ? null : window.WEIGHTS.decode(text, CODES);
  oldLink = Boolean(found) && window.WEIGHTS.dropped(text, CODES);
  return found && onSliders(found);
})();
let weights = ASKED_WEIGHTS || { ...D.weights };
const POSITION = {
  CF: L("центрфорвард", "centre-forward"), W: L("вингер", "winger"), M: L("полузащитник", "midfielder"),
  FB: L("крайний защитник", "full-back"), CB: L("центральный защитник", "centre-back"),
};

const $ = (id) => document.getElementById(id);
const num = (x, digits = 1) =>
  x.toLocaleString(LOCALE, { minimumFractionDigits: digits, maximumFractionDigits: digits });
const whole = (x) => num(x, x % 1 ? 1 : 0);
const percent = (x) => `${num(100 * x, 0)}${L(" %", "%")}`;
const date = (iso) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString(LOCALE, { day: "numeric", month: "long", year: "numeric" });
const clamp = (x, low, high) => Math.min(high, Math.max(low, x));
const season = (code) => code.replace("-", "/");

// русские формы: очко, очка, очков
function plural(n, one, few, many) {
  if (!Number.isInteger(n)) return few;
  const tens = n % 100;
  const units = n % 10;
  if (tens >= 11 && tens <= 14) return many;
  if (units === 1) return one;
  return units >= 2 && units <= 4 ? few : many;
}
const scoreWord = (n) => L(plural(n, "очко", "очка", "очков"), n === 1 ? "point" : "points");

// text ставится через textContent, чтобы имена из данных не превращались в разметку
function el(tag, props = {}, parent) {
  const node = document.createElement(tag);
  const { text, tip, style, ...rest } = props;
  Object.assign(node, rest);
  if (text !== undefined) node.textContent = text;
  for (const [name, value] of Object.entries(style || {})) node.style.setProperty(name, value);
  if (tip) addTip(node, tip);
  if (parent) parent.append(node);
  return node;
}

function svg(tag, attrs = {}, parent) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  const { text, ...rest } = attrs;
  for (const [name, value] of Object.entries(rest)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  if (parent) parent.append(node);
  return node;
}

function addTip(node, text) {
  const tip = $("tip");
  const move = (event) => {
    // открытое окно лежит поверх страницы, подсказка должна быть внутри него
    const host = node.closest("dialog") || document.body;
    if (tip.parentNode !== host) host.append(tip);
    const value = typeof text === "function" ? text(event) : text;
    tip.hidden = !value;
    if (!value) return;
    tip.textContent = value;
    const x = Math.min(event.clientX + 12, window.innerWidth - tip.offsetWidth - 8);
    tip.style.left = `${Math.max(8, x)}px`;
    tip.style.top = `${Math.max(8, event.clientY - tip.offsetHeight - 12)}px`;
  };
  node.addEventListener("pointermove", move);
  node.addEventListener("pointerdown", move);
  node.addEventListener("pointerleave", () => { tip.hidden = true; });
}
window.addEventListener("scroll", () => { $("tip").hidden = true; }, { passive: true, capture: true });

// --- движение --------------------------------------------------------------

// графики растут, когда до них долистали; без анимаций они сразу в готовом виде
const revealer = !still && "IntersectionObserver" in window
  ? new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.remove("pre");
      revealer.unobserve(entry.target);
    }
  }, { threshold: 0.15 })
  : null;

function reveal(node) {
  if (!revealer) return;
  node.classList.add("pre");
  revealer.observe(node);
}

const counters = new WeakMap();

// число досчитывает до нового значения, а не перескакивает
function count(node, target, duration = 700) {
  const state = counters.get(node) || { value: 0, frame: 0 };
  counters.set(node, state);
  cancelAnimationFrame(state.frame);
  if (still) {
    state.value = target;
    node.textContent = num(target);
    return;
  }
  const from = state.value;
  const start = performance.now();
  const step = (now) => {
    const t = clamp((now - start) / duration, 0, 1);
    state.value = from + (target - from) * (1 - (1 - t) ** 3);
    node.textContent = num(state.value);
    if (t < 1) state.frame = requestAnimationFrame(step);
  };
  node.textContent = num(from);
  state.frame = requestAnimationFrame(step);
}

// --- веса ------------------------------------------------------------------

function share(w) {
  const sum = Object.values(w).reduce((a, b) => a + b, 0) || 1;
  return Object.fromEntries(Object.entries(w).map(([key, value]) => [key, (100 * value) / sum]));
}

function points(player, w = D.weights) {
  const s = share(w);
  return Object.fromEntries(D.blocks.map((b) => [b.code, (player.blocks[b.code] * s[b.code]) / 100]));
}

const total = (player, w = D.weights) => Object.values(points(player, w)).reduce((a, b) => a + b, 0);

function major(stats, team, fairplay) {
  const statsSum = D.statBlocks.reduce((sum, code) => sum + D.weights[code], 0);
  const result = BALL ? { Team: team, FairPlay: fairplay } : { FairPlay: fairplay };
  for (const code of D.statBlocks) result[code] = (stats * D.weights[code]) / statsSum;
  return result;
}

const PRESETS = [
  [L("Как в модели", "Model weights"), { ...D.weights }],
  [L("Только статистика", "Stats only"), major(100, 0, 0)],
  ...(BALL ? [
    [L("Без трофеев", "No trophies"), major(80, 0, 20)],
    [L("Критерии поровну", "Equal criteria"), major(100 / 3, 100 / 3, 100 / 3)],
  ] : []),
];

const sameWeights = (a, b) => {
  const x = share(a);
  const y = share(b);
  return D.blocks.every((block) => Math.abs(x[block.code] - y[block.code]) < 0.05);
};

// три части итога: статистика, трофеи, фейр-плей
const group = (code) => ({ Team: "team", FairPlay: "fair" })[code] || "stats";

const modelGap = total(byKey.kane) - total(byKey.mbappe);

// --- первый экран ----------------------------------------------------------

const FILE_PAGE = "https://commons.wikimedia.org/wiki/File:";
const LICENSE = `https://creativecommons.org/licenses/by-sa/4.0/deed.${LANG}`;
const PHOTOS = {
  "Harry Kane": {
    src: "img/kane.jpg", name: L("Гарри Кейн", "Harry Kane"),
    alt: L("Гарри Кейн в белой форме сборной Англии", "Harry Kane in England's white shirt"),
    caption: L("Кейн в матче с Ганой, ЧМ-2026", "Kane against Ghana, 2026 World Cup"),
    page: `${FILE_PAGE}Harry_Kane_England_v_Ghana_23_June_2026-219_(cropped).jpg`,
  },
  "Kylian Mbappé": {
    src: "img/mbappe.jpg", name: L("Килиан Мбаппе", "Kylian Mbappé"),
    alt: L("Килиан Мбаппе в синей форме сборной Франции", "Kylian Mbappé in France's blue shirt"),
    caption: L("Мбаппе в матче с Сенегалом, ЧМ-2026", "Mbappé against Senegal, 2026 World Cup"),
    page: `${FILE_PAGE}Kylian_Mbappe_France_v_Senegal_16_June_2026-391_(cropped).jpg`,
  },
};

function age(born) {
  const today = new Date();
  const birth = new Date(`${born}T00:00:00`);
  const passed = today >= new Date(today.getFullYear(), birth.getMonth(), birth.getDate());
  return today.getFullYear() - birth.getFullYear() - (passed ? 0 : 1);
}

const years = (n) => `${n} ${L(plural(n, "год", "года", "лет"), "years")}`;

function facts(list, rows) {
  for (const [term, value] of rows) {
    const row = el("div", {}, list);
    el("dt", { text: term }, row);
    el("dd", { text: value }, row);
  }
}

const initials = (name) => {
  // у тёзки после имени в скобках клуб, в инициалы он не идёт
  const parts = name.replace(/ \(.*\)$/, "").split(" ");
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
};

// свои снимки у двоих из разбора, остальным берётся фото статьи с Викисклада
function photoOf(card) {
  if (PHOTOS[card.name]) return PHOTOS[card.name];
  const own = player(card.name).photo;
  return own && { src: own.thumb, alt: card.name, ...own };
}

function monogram(name) {
  return el("div", { className: "monogram", text: initials(name), ariaHidden: "true" });
}

function credit(card, photo) {
  const line = el("p", {}, $("credits"));
  const own = PHOTOS[card.name];
  line.append(own ? `${photo.caption}. ${L("Фото", "Photo")}: ` : `${card.name}. ${L("Фото", "Photo")}: `);
  el("a", { href: photo.page, text: own ? "Bryan Berlin" : photo.author }, line);
  line.append(", ");
  const license = own ? "CC BY-SA 4.0" : photo.license;
  const url = own ? LICENSE : photo.license_url;
  if (url) el("a", { href: url, text: license }, line);
  else line.append(license);
  if (own) line.append(L(", кадр обрезан.", ", cropped."));
}

// игрок сейчас пропускает матчи: причина, если она известна, и с какого дня
function absenceNote(own, body) {
  const gone = window.Form.absence(own.form);
  if (!gone) return;
  const reason = window.Form.reasonNow(own);
  const matches = L(`${gone.count} ${plural(gone.count, "матч", "матча", "матчей")} подряд`, `${gone.count} matches in a row`);
  const since = gone.last ? L(`, последний раз играл ${date(gone.last)}`, `, last played on ${date(gone.last)}`) : "";
  const note = el("p", { className: "absence" }, body);
  if (!reason) {
    note.textContent = `${L("Не в заявке", "Not in the squad for")} ${matches}${since}`;
    return;
  }
  const kind = reason.kind === "ban" ? L("Дисквалификация", "Suspended") : L("Травма", "Injured");
  el("strong", { text: `${kind}: ${L(reason.reason, reason.reason_en)}` }, note);
  const back = !reason.until ? "" : reason.until > D.meta.end
    ? L(" До конца сезона, скорее всего, не сыграет.", " Unlikely to play again this season.")
    : L(` Вернётся примерно ${date(reason.until)}.`, ` Expected back around ${date(reason.until)}.`);
  note.append(` ${L("Пропустил", "Missed")} ${matches}${since}.${back} `.replace(/\.\./g, "."));
  el("a", { href: reason.source, target: "_blank", rel: "noopener", text: L("Источник", "Source") }, note);
}

function renderPlayers() {
  KEYS.forEach((key, side) => {
    const own = byKey[key];
    const info = profile(key);
    const photo = photoOf(own);
    const card = el("article", { className: `player ${key}` }, $("players"));
    if (photo) {
      const img = el("img", { src: photo.src, alt: photo.alt, width: 500, height: 500 }, card);
      // снимок не загрузился: вместо сломанной картинки инициалы
      img.addEventListener("error", () => img.replaceWith(monogram(own.name)));
      credit(own, photo);
    } else {
      card.append(monogram(own.name));
    }
    const body = el("div", { className: "player-body" }, card);
    el("h2", { text: PHOTOS[own.name] ? PHOTOS[own.name].name : own.name }, body);
    const number = (n) => (n ? `, ${L("№", "no.")} ${n}` : "");
    facts(el("dl", {}, body), [
      [L("Клуб", "Club"), `${tr(info.club)}${number(info.club_number)}`],
      info.country && [L("Сборная", "Country"), `${countryName(info.country)}${number(info.national_number)}`],
      info.position ? [L("Позиция", "Position"), tr(info.position)]
        : [L("Позиция", "Position"), POSITION[player(own.name).position]],
      info.born && [L("Возраст", "Age"), years(age(info.born))],
      !info.source && [L("Сезон", "Season"), L(
        `${own.totals.matches} ${plural(own.totals.matches, "матч", "матча", "матчей")}, ${num(own.totals.minutes, 0)} минут`,
        `${own.totals.matches} matches, ${num(own.totals.minutes, 0)} minutes`)],
    ].filter(Boolean));
    if (!BALL && D.meta.live) absenceNote(window.CHUNKS[own.id], body);
    if (!BALL) {
      const change = el("button", { type: "button", className: "change", text: L("Выбрать другого", "Choose another") }, body);
      change.addEventListener("click", () => openPicker(side));
    }
    const score = el("p", { className: "score" }, card);
    el("strong", { id: `score-${key}`, text: num(total(own)) }, score);
    el("span", { text: L("из 100", "out of 100") }, score);
  });
  // лицензии Creative Commons просят отмечать изменения, а рамка карточки режет кадр
  if ($("credits").childElementCount) {
    el("p", { text: L("На странице кадры подрезаны под размер карточки.", "Photos are cropped to fit the cards.") }, $("credits"));
  }
}

// --- выбор игроков ---------------------------------------------------------

// страница открывается заново с новой парой, так ссылкой на сравнение можно поделиться
function goTo(ids) {
  if (window.self !== window.top) {
    try {
      sessionStorage.setItem("pair", JSON.stringify(ids));
      sessionStorage.removeItem("w");
    } catch (e) { /* память закрыта */ }
    window.location.reload();
    return;
  }
  const url = new URL(window.location.href);
  url.hash = "";
  url.searchParams.delete("w"); // веса подбирались для прежней пары
  if (ids.join() === DEFAULT_IDS.join()) {
    url.searchParams.delete("a");
    url.searchParams.delete("b");
  } else {
    url.searchParams.set("a", ids[0]);
    url.searchParams.set("b", ids[1]);
  }
  window.location.assign(url);
}

const SHOWN = 40;
const fold = (text) => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
let pickSide = 0;

function listPlayers() {
  const query = fold($("pick-search").value.trim());
  const russian = Object.fromEntries(window.DATA.players.map((p) => [p.name, fold(p.short)]));
  const found = POOL.players.filter((p) =>
    fold(`${p.name} ${p.team} ${p.country || ""} ${countryName(p.country || "")} ${russian[p.name] || ""}`).includes(query));
  // сначала точное имя, потом слово в имени, потом всё остальное: «rodri» - это прежде всего Родри
  if (query) {
    const rank = (p) => {
      const name = fold(p.name);
      if (name === query || russian[p.name] === query) return 0;
      return name.split(" ").includes(query) ? 1 : 2;
    };
    found.sort((a, b) => rank(a) - rank(b));
  }
  const list = $("pick-list");
  list.textContent = "";
  for (const player of found.slice(0, SHOWN)) {
    const taken = player.id === PAIR[1 - pickSide];
    const button = el("button", { type: "button", disabled: taken, ariaPressed: String(player.id === PAIR[pickSide]) },
      el("li", {}, list));
    el("strong", { text: player.name }, button);
    el("span", { text: taken ? L("уже выбран", "already chosen") : `${POSITION[player.position]}, ${player.team}` }, button);
    button.addEventListener("click", () => {
      const ids = [...PAIR];
      ids[pickSide] = player.id;
      goTo(ids);
    });
  }
  $("pick-note").textContent = !found.length
    ? L("Никого не нашлось. Имена и клубы записаны латиницей.", "No one found.")
    : found.length > SHOWN
      ? L(`Показаны первые ${SHOWN} из ${found.length}. Начните набирать имя или клуб.`,
        `Showing ${SHOWN} of ${found.length}. Type a name or a club.`)
      : "";
}

function openPicker(side) {
  pickSide = side;
  $("pick-title").textContent = L(`Кем заменить: ${SHORT[KEYS[side]]}`, `Replace ${SHORT[KEYS[side]]}`);
  $("pick-search").value = "";
  listPlayers();
  $("picker").showModal();
  $("pick-search").focus();
}

// в предпросмотре страница открыта в рамке, где переходы по файлам не работают
function setupPageLinks() {
  if (window.self === window.top) return;
  for (const link of document.querySelectorAll("[data-go]")) {
    link.addEventListener("click", (event) => {
      event.preventDefault();
      try {
        sessionStorage.setItem("page", link.dataset.go);
        sessionStorage.removeItem("w");
      } catch (e) { return; }
      window.location.reload();
    });
  }
}

function setupPicker() {
  if (BALL) return;
  const dialog = $("picker");
  $("pick-search").addEventListener("input", listPlayers);
  $("pick-search").placeholder = L("Имя, клуб или сборная", "Name, club or country");
  $("pick-close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
}

// шкала отрыва: влево перевес Кейна, вправо Мбаппе, как в разборе по блокам
function renderHeadline() {
  $("defence-note").hidden = !(D.positions || []).some((position) => position === "CB" || position === "FB");
  const leader = winnerOf(modelGap);
  $("headline").textContent = L(
    `${SHORT[leader]} выше на ${num(Math.abs(modelGap))} балла из 100`,
    `The model puts ${SHORT[leader]} ${num(Math.abs(modelGap))} points ahead out of 100`,
  );
  const { low, high } = D.noise.gap;
  const SPAN = Math.ceil(Math.max(Math.abs(low), Math.abs(high), Math.abs(modelGap)) / 5) * 5;
  const at = (gap) => 50 - (50 * clamp(gap, -SPAN, SPAN)) / SPAN;
  const box = $("scale");
  const bar = el("span", {
    className: `fill ${leader}`,
    style: { left: `${Math.min(at(modelGap), 50)}%`, width: `${Math.abs(at(modelGap) - 50)}%` },
  }, box);
  el("span", { className: "whisker", style: { left: `${at(high)}%`, width: `${at(low) - at(high)}%` } }, box);
  for (let tick = -SPAN; tick <= SPAN; tick += 5) {
    el("span", { className: `tick ${tick === 0 ? "zero" : ""}`, text: String(Math.abs(tick)), style: { left: `${at(tick)}%` } }, box);
  }
  reveal(box);
  return bar;
}

// --- кто в чём сильнее -----------------------------------------------------

const AXIS = {
  Result: L("Голы и передачи", "Goals, assists"), Creation: L("Создание", "Creation"),
  Volume: L("Удары", "Shots"),
  Defence: L("Оборона", "Defence"), Possession: L("Владение", "Possession"), Team: L("Трофеи", "Trophies"), FairPlay: L("Фейр-плей", "Fair play"),
};

// для фразы «впереди в ...»
const IN_BLOCK = {
  Result: L("голах и передачах", "goals and assists"), Creation: L("создании моментов", "chance creation"),
  Volume: L("объёме ударов", "shot volume"),
  Defence: L("обороне", "defence"), Possession: L("владении мячом", "possession"), Team: L("трофеях", "trophies"), FairPlay: L("фейр-плее", "fair play"),
};

function renderRadar() {
  const R = 112;
  const at = (i, value) => {
    const angle = (i / D.blocks.length) * 2 * Math.PI - Math.PI / 2;
    return [Math.cos(angle) * value, Math.sin(angle) * value];
  };
  const ring = (values) => values.map((v, i) => at(i, v).map((c) => c.toFixed(1)).join(",")).join(" ");
  const box = svg("svg", {
    viewBox: "-215 -158 430 306", class: "radar", role: "img",
    "aria-label": D.blocks.map((b) => `${blockTitle[b.code]}: ${SHORT.kane} ${num(byKey.kane.blocks[b.code], 0)}, `
      + `${SHORT.mbappe} ${num(byKey.mbappe.blocks[b.code], 0)}`).join("; "),
  }, $("radar"));
  for (const level of [1, 0.75, 0.5, 0.25]) {
    svg("polygon", { class: "ring", points: ring(D.blocks.map(() => R * level)) }, box);
  }
  D.blocks.forEach((block, i) => {
    const [x, y] = at(i, R);
    svg("line", { class: "spoke", x1: 0, y1: 0, x2: x, y2: y }, box);
  });
  for (const key of KEYS) {
    const shape = svg("g", { class: `shape ${key}` }, box);
    const values = D.blocks.map((b) => (R * byKey[key].blocks[b.code]) / 100);
    svg("polygon", { points: ring(values) }, shape);
    D.blocks.forEach((block, i) => {
      const [x, y] = at(i, values[i]);
      const dot = svg("circle", { cx: x, cy: y, r: 4.5 }, shape);
      addTip(dot, `${SHORT[key]}, ${blockTitle[block.code].toLowerCase()}: ${num(byKey[key].blocks[block.code], 0)} ${L("из 100", "out of 100")}`);
    });
  }
  D.blocks.forEach((block, i) => {
    const [x, y] = at(i, R + 16);
    const anchor = x > 20 ? "start" : x < -20 ? "end" : "middle";
    const top = y < -R * 0.8 ? -18 : y > R * 0.5 ? 8 : -4;
    const label = svg("g", { class: "axis" }, box);
    svg("text", { x, y: y + top, "text-anchor": anchor, text: AXIS[block.code] }, label);
    const values = svg("text", { x, y: y + top + 17, "text-anchor": anchor, class: "values" }, label);
    svg("tspan", { class: "kane", text: num(byKey.kane.blocks[block.code], 0) }, values);
    svg("tspan", { class: "mbappe", dx: 9, text: num(byKey.mbappe.blocks[block.code], 0) }, values);
    addTip(label, `${blockTitle[block.code]}: ${blockHint[block.code]}`);
  });
  reveal($("radar"));
}

function renderDots() {
  const box = $("dots");
  D.blocks.forEach((block, i) => {
    const row = el("div", { className: "dot-row" }, box);
    const title = el("div", {}, row);
    el("strong", { text: blockTitle[block.code] }, title);
    el("small", { text: blockHint[block.code] }, title);
    const track = el("div", { className: "track" }, row);
    const [a, b] = KEYS.map((key) => byKey[key].blocks[block.code]);
    const delay = `${i * 90}ms`;
    el("span", {
      className: "link",
      style: { "--from": `${Math.min(a, b)}%`, "--len": `${Math.abs(a - b)}%`, "--delay": delay },
    }, track);
    const label = (key) => `${SHORT[key]}: ${num(byKey[key].blocks[block.code], 0)} ${L("из 100", "out of 100")}`;
    // равные на вид значения рисуем одной точкой пополам, иначе одна закроет другую
    const dots = Math.round(a) === Math.round(b)
      ? [["both", (a + b) / 2, KEYS.map(label).join(", ")]]
      : KEYS.map((key) => [key, byKey[key].blocks[block.code], label(key)]);
    for (const [name, at, tip] of dots) {
      el("span", { className: `dot ${name}`, style: { "--at": `${at}%`, "--delay": delay }, tip }, track);
    }
    const pair = el("div", { className: "pair" }, row);
    el("span", { className: "kane", text: num(a, 0) }, pair);
    el("span", { className: "mbappe", text: num(b, 0) }, pair);
  });
  reveal(box);
}

function setupViews() {
  for (const button of $("view").children) {
    button.addEventListener("click", () => {
      for (const other of $("view").children) other.setAttribute("aria-pressed", String(other === button));
      $("radar").hidden = button.dataset.view !== "radar";
      $("dots").hidden = button.dataset.view !== "dots";
    });
  }
}

// --- трофеи ----------------------------------------------------------------

// контурные рисунки наград, поле 48 на 48
const ICONS = {
  league_title: "M24 4a20 20 0 1 1 0 40 20 20 0 0 1 0-40zM24 12a12 12 0 1 1 0 24 12 12 0 0 1 0-24zM24 20a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM24 6.5v3M24 38.5v3M6.5 24h3M38.5 24h3M11.6 11.6l2.2 2.2M34.2 34.2l2.2 2.2M11.6 36.4l2.2-2.2M34.2 13.8l2.2-2.2",
  domestic_cup: "M13 5h22v5H13zM15 10c0 11 3 18 9 18s9-7 9-18M15 18h18M21 27l-1 7h8l-1-7M16 34h16v4H16zM12 38h24v5H12z",
  golden_shoe: "M7 16h12l4 8 14 5c3 1 4 3 4 6H7zM7 35v3h34v-3M14 16v5h7M11 38v5h26v-5",
  league_top_scorer: "M24 5a11 11 0 1 1 0 22 11 11 0 0 1 0-22zM24 11l5 3.6-1.9 5.9h-6.2L19 14.6zM24 5v6M34.5 12.6 29 14.6M30.6 25l-3.5-4.5M17.4 25l3.5-4.5M13.5 12.6l5.5 2M20 27l-3 10h14l-3-10M13 37h22v6H13z",
  tournament_golden_boot: "M18 4h9l1 13 9 5c3 2 3 4 2 7H18zM21 29v4M27 29v4M33 29v4M22 33h12l2 6H20zM15 39h26v5H15z",
  super_cup: "M24 3a8 8 0 1 1 0 16 8 8 0 0 1 0-16zM19 17c11 7-6 15 2 24M29 17c-11 7 6 15-2 24M16 41h16v4H16z",
};
const ICON_ORDER = Object.keys(ICONS);

function trophy(kind, parent) {
  const icon = svg("svg", { viewBox: "0 0 48 48", class: "trophy", "aria-hidden": "true" }, parent);
  svg("path", { d: ICONS[kind] || ICONS.domestic_cup }, icon);
}

// строка таблицы: вид награды; два приза бомбардиру турнира это две строки
function honourRows() {
  const rows = new Map();
  for (const key of KEYS) {
    for (const honour of byKey[key].honours) {
      const id = honour.kind === "tournament_golden_boot" ? `${honour.kind} ${honour.competition}` : honour.kind;
      if (!rows.has(id)) rows.set(id, { kind: honour.kind, title: honour.title, counted: honour.counted });
      rows.get(id)[key] = honour;
    }
  }
  const order = (row) => (row.counted ? 0 : 100) + (ICON_ORDER.indexOf(row.kind) + 1 || 50);
  return [...rows.values()].sort((a, b) => order(a) - order(b));
}

function renderHonours() {
  const table = $("honours");
  const head = el("tr", {}, el("thead", {}, table));
  el("th", { scope: "col", text: L("Награда", "Award"), colSpan: 2 }, head);
  for (const key of KEYS) el("th", { scope: "col", text: SHORT[key], className: key }, head);
  const body = el("tbody", {}, table);
  for (const row of honourRows()) {
    const line = el("tr", { className: row.counted ? "" : "skip" }, body);
    trophy(row.kind, el("td", { className: "art" }, line));
    el("th", { scope: "row", text: tr(row.title) }, line);
    for (const key of KEYS) {
      const honour = row[key];
      const cell = el("td", { className: honour ? `${key} won` : "none" }, line);
      if (!honour) {
        el("span", { className: "sr", text: L("нет", "none") }, cell);
        continue;
      }
      el("strong", { text: honour.counted ? `+${honour.points}` : `(+${honour.points})` }, cell);
      el("a", { href: honour.source, text: tr(honour.competition) }, cell);
    }
  }
  const sums = KEYS.map((key) => byKey[key].honours.filter((h) => h.counted).reduce((acc, h) => acc + h.points, 0));
  const foot = el("tr", {}, el("tfoot", {}, table));
  el("th", { scope: "row", text: L("Всего очков", "Total points"), colSpan: 2 }, foot);
  KEYS.forEach((key, i) => el("td", { className: key, text: String(sums[i]) }, foot));
  const [a, b] = sums;
  $("trophies-claim").textContent = a === b ? L(`По трофеям и призам поровну: ${a} ${scoreWord(a)}`,
    `Level on trophies and prizes, ${a} points each`) : L(
    `По трофеям и призам впереди ${SHORT[a >= b ? "kane" : "mbappe"]}: ${Math.max(a, b)} ${scoreWord(Math.max(a, b))} против ${Math.min(a, b)}`,
    `${SHORT[a >= b ? "kane" : "mbappe"]} leads on trophies and prizes, ${Math.max(a, b)} points to ${Math.min(a, b)}`,
  );
}

// --- вывод модели ----------------------------------------------------------

const scenarioBy = Object.fromEntries(D.scenarios.map((s) => [s.code, s]));
const winnerOf = (gap) => (gap >= 0 ? "kane" : "mbappe");

// расходящиеся полосы: влево в пользу Кейна, вправо в пользу Мбаппе
function gapRows(box, rows, max) {
  rows.forEach(([title, gap, kind, tip], i) => {
    const key = winnerOf(gap);
    if (kind === "group") {
      el("h4", { className: "group", text: title }, box);
      return;
    }
    const row = el("div", { className: `gap-row ${kind || ""}`, tip }, box);
    el("span", { text: title }, row);
    const track = el("span", { className: "bar-track", ariaHidden: "true" }, row);
    el("span", { className: key, style: { width: `${(50 * Math.abs(gap)) / max}%`, "--delay": `${i * 30}ms` } }, track);
    el("output", { className: Math.abs(gap) < 0.05 ? "" : key, value: num(Math.abs(gap)) }, row);
    el("span", { className: "sr", text: L(`перевес: ${SHORT[key]}`, `in favour of ${SHORT[key]}`) }, row);
  });
}

function gapHead(box) {
  const head = el("div", { className: "gap-row head" }, box);
  el("span", {}, head);
  const sides = el("span", { className: "gap-sides" }, head);
  for (const key of KEYS) el("span", { className: key, text: L(`перевес: ${SHORT[key]}`, `favours ${SHORT[key]}`) }, sides);
}

function renderGaps() {
  const own = points(byKey.kane);
  const other = points(byKey.mbappe);
  const rows = D.blocks.map((b) => [blockTitle[b.code], own[b.code] - other[b.code]])
    .sort((a, b) => b[1] - a[1]);
  const kane = rows[0];
  const mbappe = rows[rows.length - 1];
  $("gaps-claim").textContent = [
    kane[1] > 0 && L(`${SHORT.kane} больше всего набирает в блоке «${kane[0]}»`, `${SHORT.kane} gains most from "${kane[0]}"`),
    mbappe[1] < 0 && L(`${SHORT.mbappe} в блоке «${mbappe[0]}»`, `${SHORT.mbappe} from "${mbappe[0]}"`),
  ].filter(Boolean).join(", ");
  rows.push([L("Итого", "Total"), modelGap, "total"]);
  const box = $("gaps");
  gapHead(box);
  gapRows(box, rows, Math.max(...rows.map((r) => Math.abs(r[1]))));
  reveal(box);
}

// сто квадратиков: доля каждого игрока видна без чтения процентов
function squares(box, amount, mbappe) {
  box.setAttribute("role", "img");
  box.setAttribute("aria-label", L(
    `${SHORT.kane}: ${amount - mbappe} из ${amount}, ${SHORT.mbappe}: ${mbappe}`,
    `${SHORT.kane} ${amount - mbappe} of ${amount}, ${SHORT.mbappe} ${mbappe}`,
  ));
  for (let i = 0; i < amount; i += 1) {
    el("span", { className: i < amount - mbappe ? "kane" : "mbappe", style: { "--delay": `${i * 4}ms` } }, box);
  }
  reveal(box);
}

function weightStrip(box, w) {
  const s = share(w);
  const strip = el("div", { className: "mix" }, box);
  for (const block of D.blocks) {
    el("span", { className: `m-${block.code}`, style: { width: `${s[block.code]}%` }, tip: `${blockTitle[block.code]}: ${num(s[block.code], 0)}` }, strip);
  }
}

const quoted = (codes) => codes.map((code) => L(`«${blockTitle[code]}»`, `“${blockTitle[code]}”`)).join(L(" и ", " and "));

// сколько веса переложить, чтобы победитель сменился
function movedAmount() {
  const exact = D.flip.reduce((sum, move) => sum + move.amount, 0);
  const amount = Math.round(exact);
  if (!amount) return L("меньше одного пункта", "less than one point");
  return L(`${amount} ${plural(amount, "пункт", "пункта", "пунктов")}`, `${amount} ${amount === 1 ? "point" : "points"}`);
}

function movedText() {
  const from = quoted(D.flip.map((move) => move.from));
  const to = quoted([D.flip[0].to]);
  return L(`${movedAmount()} веса из ${D.flip.length > 1 ? "блоков" : "блока"} ${from} в блок ${to}`,
    `${movedAmount()} of weight from ${from} to ${to}`);
}

function renderFacts() {
  const box = $("facts");
  const card = (title) => {
    const node = el("article", { className: "chart fact" }, box);
    el("h3", { text: title }, node);
    return node;
  };

  const stats = scenarioBy.stats;
  const first = card(BALL ? L("Без трофеев и фейр-плея впереди " + SHORT[winnerOf(stats.gap)],
    `On stats alone ${SHORT[winnerOf(stats.gap)]} is ahead`)
    : L("Без учёта дисциплины впереди " + SHORT[winnerOf(stats.gap)],
      `Ignoring discipline, ${SHORT[winnerOf(stats.gap)]} is ahead`));
  el("p", { className: "unit", text: L("Баллы только по игровой статистике.", "Scores from playing statistics only.") }, first);
  for (const key of [...KEYS].sort((a, b) => stats[b] - stats[a])) {
    const row = el("div", { className: "versus" }, first);
    el("span", { text: SHORT[key] }, row);
    const meter = el("div", { className: "meter" }, row);
    el("span", { className: key, style: { width: `${stats[key]}%` } }, meter);
    el("output", { value: num(stats[key]) }, row);
  }
  reveal(first);

  const wins = Math.round(D.space.second_wins * 100);
  const second = card(L(`Наугад выбранные веса: ${SHORT.mbappe} впереди в ${wins} случаях из 100`,
    `Random weights put ${SHORT.mbappe} ahead ${wins} times in 100`));
  el("p", { className: "unit", text: L("Один квадрат это один из ста наборов весов.", "One square is one of 100 weight sets.") }, second);
  squares(el("div", { className: "squares" }, second), 100, wins);
  const ordered = Math.round(D.space.second_wins_ordered * 100);
  if (BALL) el("p", { className: "source", text: L(
    `Если статистика весит не меньше трофеев, а трофеи не меньше фейр-плея: ${ordered} из 100.`,
    `With stats weighted at least as much as trophies, and trophies at least as much as fair play: ${ordered} in 100.`,
  ) }, second);

  const flip = D.flip || [];
  if (!flip.length) return;
  const trailer = SHORT[modelGap >= 0 ? "mbappe" : "kane"];
  const third = card(L(`${trailer} выходит вперёд, если переложить ${movedAmount()} веса`,
    `Moving ${movedAmount()} of weight puts ${trailer} ahead`));
  const from = flip.map((move) => `«${blockTitle[move.from]}»`).join(L(" и ", " and "));
  el("p", { className: "unit", text: L(`${flip.length > 1 ? "Из блоков" : "Из блока"} ${from} в «${blockTitle[flip[0].to]}».`,
    `From ${from} to «${blockTitle[flip[0].to]}».`) }, third);
  const moved = { ...D.weights };
  for (const move of flip) {
    moved[move.from] -= move.amount;
    moved[move.to] += move.amount;
  }
  el("p", { className: "source", text: L("Веса сейчас", "Weights now") }, third);
  weightStrip(third, D.weights);
  el("p", { className: "source", text: L(`Веса, с которых впереди ${trailer}`, `Weights that put ${trailer} ahead`) }, third);
  weightStrip(third, moved);
  if (!TURN) return;
  const apply = el("button", { type: "button", className: "more", text: L("Выставить такие веса", "Set these weights") }, third);
  apply.addEventListener("click", showTurn);
}

const SCENARIO_GROUPS = [
  ["data", L("Другие данные", "Different data")],
  ["rules", L("Другие правила", "Different rules")],
  ["weights", L("Другие веса", "Different weights")],
];

function renderScenarios() {
  const others = D.scenarios.filter((s) => s.code !== "base");
  const leader = winnerOf(modelGap);
  const kept = others.filter((s) => winnerOf(s.gap) === leader).length;
  $("scenario-claim").textContent = L(
    `${SHORT[leader]} остаётся первым в ${kept} из ${others.length} вариантов расчёта`,
    `${SHORT[leader]} stays first in ${kept} of ${others.length} alternative calculations`,
  );
  const rows = [];
  for (const [code, title] of SCENARIO_GROUPS) {
    rows.push([title, 0, "group"]);
    for (const s of others.filter((other) => other.group === code)) {
      rows.push([tr(s.scenario), s.gap, "", `${SHORT.kane} ${num(s.kane)}, ${SHORT.mbappe} ${num(s.mbappe)}`]);
    }
  }
  const box = $("scenarios");
  gapHead(box);
  gapRows(box, rows, Math.max(...others.map((s) => Math.abs(s.gap))));
  reveal(box);
}

function renderGrid() {
  const grid = D.gridStats;
  const leader = winnerOf(modelGap);
  const kept = grid.filter((g) => winnerOf(g.gap) === leader).length;
  $("grid-claim").textContent = L(
    `При разном делении веса статистики ${SHORT[leader]} впереди в ${kept} из ${grid.length} вариантов`,
    `However the stats weight is split, ${SHORT[leader]} leads in ${kept} of ${grid.length} variants`,
  );
  squares($("grid-squares"), grid.length, grid.filter((g) => g.gap < 0).length);

  const rows = [...new Set(grid.map((g) => g.result_w))].sort((a, b) => a - b);
  const cols = [...new Set(grid.map((g) => g.creation_w))].sort((a, b) => a - b);
  const max = Math.max(...grid.map((g) => Math.abs(g.gap)));
  const box = $("heat");
  box.style.gridTemplateColumns = `repeat(${cols.length + 1}, 1fr)`;
  el("div", { className: "head", text: "" }, box);
  cols.forEach((c) => el("div", { className: "head", text: whole(c) }, box));
  rows.forEach((r) => {
    el("div", { className: "head", text: whole(r) }, box);
    cols.forEach((c) => {
      const cell = grid.find((g) => g.result_w === r && g.creation_w === c);
      if (!cell) { el("div", {}, box); return; }
      const key = winnerOf(cell.gap);
      const strength = Math.round(20 + (70 * Math.abs(cell.gap)) / max);
      const isBase = Math.abs(r - D.weights.Result) <= 1.25 && Math.abs(c - D.weights.Creation) <= 1.25;
      el("div", {
        className: `cell ${isBase ? "base" : ""}`,
        text: num(Math.abs(cell.gap), 0),
        style: { background: `color-mix(in srgb, var(--${key}) ${Math.round(strength * 0.55)}%, var(--bg))` },
        tip: L(`Голы и передачи ${whole(r)}, создание ${whole(c)}, оборона ${whole(cell.defence_w)}: ${SHORT[key]} впереди на ${num(Math.abs(cell.gap))}`,
          `Goals and assists ${whole(r)}, creation ${whole(c)}, defence ${whole(cell.defence_w)}: ${SHORT[key]} ahead by ${num(Math.abs(cell.gap))}`),
      }, box);
    });
  });
}

// --- случайность -----------------------------------------------------------

function renderLuck() {
  const wins = Math.round(D.noise.second_wins * 100);
  $("luck-claim").textContent = L(`${SHORT.mbappe} выше в ${wins} из 100 пересобранных сезонов`,
    `${SHORT.mbappe} would win ${wins} ${wins === 1 ? "season" : "seasons"} in 100`);
  squares($("luck-squares"), 100, wins);
  for (const [key, amount] of [["kane", 100 - wins], ["mbappe", wins]]) {
    el("span", { className: `key ${key}`, text: `${SHORT[key]}: ${amount}` }, $("luck-ends"));
  }
  const { edges, counts } = D.noise.histogram;
  const max = Math.max(...counts);
  // перевес Кейна слева, как подписано под осью
  for (let i = counts.length - 1; i >= 0; i -= 1) {
    const low = edges[i];
    const high = edges[i + 1];
    const col = el("div", {
      className: "col",
      tip: L(
        `Отрыв от ${num(Math.min(Math.abs(low), Math.abs(high)), 0)} до ${num(Math.max(Math.abs(low), Math.abs(high)), 0)} `
          + `(${SHORT[low >= 0 ? "kane" : "mbappe"]}): ${percent(counts[i] / D.noise.samples)} сезонов`,
        `${SHORT[low >= 0 ? "kane" : "mbappe"]} ahead by ${num(Math.min(Math.abs(low), Math.abs(high)), 0)} to `
          + `${num(Math.max(Math.abs(low), Math.abs(high)), 0)}: ${percent(counts[i] / D.noise.samples)} of seasons`,
      ),
    }, $("hist"));
    el("div", {
      className: `bar ${low >= 0 ? "kane" : "mbappe"}`,
      style: { height: `${(100 * counts[i]) / max}%`, "--delay": `${(counts.length - 1 - i) * 45}ms` },
    }, col);
    if (high % 4 === 0) el("span", { className: "tick", text: num(Math.abs(high), 0) }, col);
  }
  reveal($("hist"));
}

// --- свои веса -------------------------------------------------------------

// ближайшие к модели веса, при которых победитель меняется
const BLOCK_GAPS = Object.fromEntries(CODES.map((code) => [code, byKey.kane.blocks[code] - byKey.mbappe.blocks[code]]));
const TRAILER = modelGap >= 0 ? "mbappe" : "kane";
const TURN = window.WEIGHTS.turn(BLOCK_GAPS, D.weights, D.flip);

// из карточки «переложить N пунктов»: сначала веса модели, потом на глазах сдвиг
function showTurn() {
  weights = { ...D.weights };
  syncSliders();
  update();
  let moved = false;
  const move = () => {
    if (moved) return;
    moved = true;
    weights = onSliders(TURN);
    slideSliders();
    update();
  };
  window.addEventListener("scrollend", move, { once: true });
  setTimeout(move, still ? 0 : 1500); // scrollend есть не во всех браузерах
  $("slider-help").scrollIntoView({ behavior: still ? "instant" : "smooth" });
}

function labNote() {
  if (!TURN) {
    return window.WEIGHTS.best(BLOCK_GAPS, TRAILER === "kane" ? 1 : -1) ? ""
      : L(`${SHORT[TRAILER]} ни в одном блоке заметно не сильнее, поэтому победитель не меняется ни при каких весах.`,
        `${SHORT[TRAILER]} is not clearly stronger in any block, so no weights change the winner.`);
  }
  if (sameWeights(weights, TURN)) {
    return L(`${SHORT[TRAILER]} выходит вперёд, если переложить ${movedText()}. Это самые близкие к модели веса с другим победителем.`,
      `${SHORT[TRAILER]} moves ahead if you shift ${movedText()}. These are the closest weights to the model with a different winner.`);
  }
  return ASKED_WEIGHTS && sameWeights(weights, ASKED_WEIGHTS) && !sameWeights(weights, D.weights)
    ? oldLink ? L("Веса взяты из старой ссылки. Реализацию модель больше не считает, её вес перешёл к голам и передачам.",
      "These weights came with an older link. The model no longer scores finishing, so its weight went to goals and assists.")
    : L("Веса взяты из ссылки. Вернуться к модели можно кнопкой «Как в модели».",
      "These weights came with the link. Press “Model weights” to go back to the model.") : "";
}

// адрес всегда описывает то, что на экране; Safari не любит частую смену, поэтому с задержкой
let addressTimer = 0;

function rememberWeights() {
  clearTimeout(addressTimer);
  addressTimer = setTimeout(() => {
    const text = sameWeights(weights, D.weights) ? "" : window.WEIGHTS.encode(weights);
    if (FRAMED) {
      try { sessionStorage.setItem("w", text); } catch (e) { /* память закрыта */ }
      return;
    }
    const url = new URL(window.location.href);
    if (text === (url.searchParams.get("w") || "")) return;
    if (text) url.searchParams.set("w", text);
    else url.searchParams.delete("w");
    window.history.replaceState(window.history.state, "", url);
  }, 300);
}

function buildControls() {
  for (const [title, preset] of PRESETS) {
    const button = el("button", { type: "button", text: title }, $("presets"));
    button.addEventListener("click", () => { weights = { ...preset }; slideSliders(); update(); });
  }
  const turn = el("button", { type: "button", disabled: !TURN, text: L("Где меняется победитель", "Where the winner changes") }, $("presets"));
  turn.addEventListener("click", () => { weights = onSliders(TURN); slideSliders(); update(); });
  for (const block of D.blocks) {
    el("span", { id: `mix-${block.code}`, className: `m-${block.code}` }, $("mix"));
    // цвет ползунка - кому выгоден блок
    const gap = BLOCK_GAPS[block.code];
    const side = Math.abs(gap) < 0.05 ? "" : winnerOf(gap);
    const both = KEYS.map((key) => byKey[key].blocks[block.code]).sort((a, b) => b - a);
    const close = num(both[0], 0) === num(both[1], 0); // иначе вышло бы «73 против 73»
    const [high, low] = both.map((value) => num(value, close ? 1 : 0));
    const box = el("div", { className: `slider m-${block.code} ${group(block.code)} ${side}` }, $("sliders"));
    const name = el("div", { className: "slider-name" }, box);
    el("label", { htmlFor: `w-${block.code}`, text: blockTitle[block.code] }, name);
    el("small", { id: `h-${block.code}`, text: blockHint[block.code] }, name);
    // шкала до 50, чтобы различия было видно; сто процентов выходят, когда остальные на нуле
    const scale = el("div", { className: "slider-scale", style: { "--model": D.weights[block.code] / SLIDER_MAX } }, box);
    el("span", { className: "slider-shift" }, scale);
    el("span", { className: "slider-model" }, scale);
    const input = el("input", { type: "range", id: `w-${block.code}`, min: 0, max: SLIDER_MAX, step: "any" }, scale);
    input.setAttribute("aria-describedby", `h-${block.code}`);
    const result = el("div", { className: "slider-result" }, box);
    el("span", { id: `o-${block.code}`, className: "slider-share" }, result);
    el("small", { className: "slider-gain", text: side ? `${SHORT[side]} ${high} ${L("против", "to")} ${low}` : L("поровну", "level") }, result);
    // взялись за ползунок, пока они едут: все сразу встают на новые места
    for (const type of ["pointerdown", "keydown"]) input.addEventListener(type, syncSliders);
    input.addEventListener("input", () => {
      // остальные остаются как были, без округления
      weights = { ...weights, [block.code]: Number(input.value) };
      if (Object.values(weights).every((v) => v === 0)) {
        weights[block.code] = 1;
        input.value = 1;
      }
      update();
    });
  }
  syncSliders();
}

function setSlider(input, value) {
  input.value = value;
  paintSlider(input);
}

// пунктир на шкале тянется от веса модели до ползунка
function paintSlider(input) {
  const at = input.value / input.max;
  input.style.setProperty("--fill", `${100 * at}%`);
  input.parentNode.style.setProperty("--at", at);
}

let slide = 0;

function syncSliders() {
  cancelAnimationFrame(slide);
  for (const block of D.blocks) {
    setSlider($(`w-${block.code}`), weights[block.code]);
  }
}

// выбранный набор: ползунки доезжают до новых мест, а не перескакивают
function slideSliders() {
  if (still) {
    syncSliders();
    return;
  }
  cancelAnimationFrame(slide);
  const moves = D.blocks.map((block) => {
    const input = $(`w-${block.code}`);
    return [input, Number(input.value), weights[block.code]];
  });
  const start = performance.now();
  const step = (now) => {
    const t = clamp((now - start) / 700, 0, 1);
    if (t === 1) {
      syncSliders();
      return;
    }
    for (const [input, from, to] of moves) setSlider(input, from + (to - from) * (1 - (1 - t) ** 3));
    slide = requestAnimationFrame(step);
  };
  slide = requestAnimationFrame(step);
}

function update() {
  const s = share(weights);
  const parts = { stats: 0, team: 0, fair: 0 };
  for (const block of D.blocks) {
    const own = percent(s[block.code] / 100);
    parts[group(block.code)] += s[block.code];
    $(`o-${block.code}`).textContent = own;
    const input = $(`w-${block.code}`);
    paintSlider(input);
    input.setAttribute("aria-valuetext", own);
    $(`mix-${block.code}`).style.width = `${s[block.code]}%`;
  }
  for (const [name, value] of Object.entries(parts)) {
    if (!BALL && name === "team") continue;
    $(`mix-o-${name}`).textContent = percent(value / 100);
  }
  const sets = [...PRESETS.map(([, preset]) => preset), TURN];
  [...$("presets").children].forEach((button, i) =>
    button.setAttribute("aria-pressed", String(Boolean(sets[i]) && sameWeights(weights, sets[i]))));
  $("lab-note").textContent = labNote();
  rememberWeights();
  const totals = KEYS.map((key) => total(byKey[key], weights));
  KEYS.forEach((key, i) => count($(`live-${key}`), totals[i]));
  const sum = totals[0] + totals[1] || 1;
  $("live").style.setProperty("--split", `${(100 * totals[0]) / sum}%`);
  $("live").dataset.leader = winnerOf(totals[0] - totals[1]);
  if (BALL) renderNominees();
}

// веса с ползунков в пересчёте на позицию игрока: в базовом наборе получаются веса его позиции
function weightsFor(card, w) {
  if (card.subject) return w;
  const own = POOL.weights[card.position];
  return Object.fromEntries(Object.entries(w).map(([code, value]) => [code, (value * own[code]) / D.weights[code]]));
}

const nomineeRows = new Map();

function buildNominees() {
  for (const player of D.players) {
    const row = el("div", { className: "nominee" });
    const name = el("div", {}, row);
    el("strong", { text: short(player) }, name);
    el("small", { text: player.votePlace
      ? L(`в голосовании ${player.votePlace}-й`, `${ordinal(player.votePlace)} in the vote`)
      : L("вне десятки", "outside the top ten") }, name);
    const meter = el("div", { className: "meter" }, row);
    const bar = el("span", { className: keyOf(player.short) }, meter);
    const output = el("output", {}, row);
    nomineeRows.set(player, { row, bar, output });
  }
  reveal($("nominees"));
}

// при смене весов строки переезжают на новые места, видно, кто кого обошёл
function renderNominees() {
  const box = $("nominees");
  const placed = box.childElementCount > 0;
  const before = new Map([...nomineeRows].map(([p, item]) => [p, item.row.getBoundingClientRect().top]));
  const ranked = D.players.map((p) => ({ player: p, value: total(p, weightsFor(p, weights)) }))
    .sort((a, b) => b.value - a.value);
  $("nominees-claim").textContent = L(`С этими весами первый ${short(ranked[0].player)}`,
    `With these weights ${short(ranked[0].player)} comes first`);
  ranked.forEach(({ player, value }, i) => {
    const { row, bar, output } = nomineeRows.get(player);
    bar.style.width = `${value}%`;
    if (!placed) bar.style.setProperty("--delay", `${i * 60}ms`);
    count(output, value);
    box.append(row);
  });
  if (!placed || still) return;
  for (const [player, { row }] of nomineeRows) {
    const shift = before.get(player) - row.getBoundingClientRect().top;
    if (shift) row.animate([{ transform: `translateY(${shift}px)` }, { transform: "none" }], { duration: 600, easing: EASE });
  }
}

// --- прошлые голосования ---------------------------------------------------

const past = D.backtest.summary.filter((row) => row.variant === "");
const ordinal = (n) => `${n}${["th", "st", "nd", "rd"][n % 10 < 4 && Math.floor(n / 10) !== 1 ? n % 10 : 0]}`;

function rankingTotals(seasons = past) {
  const result = {};
  for (const row of seasons) {
    const item = (result[row.ranking] ||= { title: row.title, correct: 0, pairs: 0, hits: 0, seasons: 0 });
    item.correct += row.correct;
    item.pairs += row.pairs;
    item.hits += row.winner_hit ? 1 : 0;
    item.seasons += 1;
  }
  return result;
}

const SEASONS = [...new Set(past.map((row) => row.season))].sort().reverse();

function seasonData(code) {
  const rows = D.backtest.players.filter((p) => p.variant === "" && p.season === code);
  const vote = [...rows].sort((a, b) => a.vote_place - b.vote_place);
  const model = [...rows].sort((a, b) => b.model - a.model);
  const winner = D.winners[code];
  return { code, vote, model, winner, best: vote[0], pick: model[0], hit: vote[0].short === model[0].short };
}

function renderSeason(code) {
  const { vote, model, winner, best, pick, hit } = seasonData(code);
  const box = $("season-view");
  box.textContent = "";
  const caption = el("figcaption", {}, box);
  el("strong", { text: hit
    ? L(`${season(code)}: модель угадала лидера`, `${season(code)}: the model picked the leader`)
    : L(`${season(code)}: модель ошиблась с лидером`, `${season(code)}: the model picked the wrong leader`) }, caption);
  const forward = best.vote_place === 1;
  el("span", { text: forward
    ? L(`Мяч получил ${tr(winner)}. Модель поставила первым: ${short(pick)}.`,
      `${tr(winner)} won the Ballon d'Or. The model ranked ${short(pick)} first.`)
    : L(`Мяч получил ${tr(winner)}, но его матчей в данных нет. Из остальных выше всех был ${short(best)}, модель поставила первым: ${short(pick)}.`,
      `${tr(winner)} won the Ballon d'Or but has no matches in the data. ${short(best)} was the best-placed of the rest; the model ranked ${short(pick)} first.`) }, caption);

  const slope = el("div", { className: "slope", style: { "--rows": vote.length } }, box);
  el("h4", { text: L("Голосование", "The vote") }, slope);
  el("span", { ariaHidden: "true" }, slope);
  el("h4", { text: L("Модель, баллы", "Model, score") }, slope);
  const left = el("ol", {}, slope);
  const lines = svg("svg", { viewBox: `0 0 100 ${vote.length * 100}`, preserveAspectRatio: "none", "aria-hidden": "true" }, slope);
  const right = el("ol", {}, slope);
  const tone = (p) => keyOf(p.short) || (p.short === best.short ? "lead" : "");
  for (const p of vote) {
    const item = el("li", { className: tone(p) }, left);
    el("span", { className: "place", text: L(`${p.vote_place}-й`, ordinal(p.vote_place)) }, item);
    el("span", { text: short(p) }, item);
  }
  for (const p of model) {
    const item = el("li", { className: tone(p) }, right);
    el("span", { text: short(p) }, item);
    el("span", { className: "place", text: num(p.model) }, item);
  }
  vote.forEach((p, i) => {
    const j = model.indexOf(p);
    svg("path", {
      class: tone(p),
      d: `M0 ${i * 100 + 50} L20 ${i * 100 + 50} L80 ${j * 100 + 50} L100 ${j * 100 + 50}`,
    }, lines);
  });

  const summary = Object.fromEntries(past.filter((row) => row.season === code).map((row) => [row.ranking, row]));
  const numbers = el("dl", { className: "season-numbers" }, box);
  facts(numbers, ["model", "stats", "honours", "goals_assists"].map((key) => [
    tr(summary[key].title), L(`${whole(summary[key].correct)} из ${summary[key].pairs} пар`,
      `${whole(summary[key].correct)} of ${summary[key].pairs} pairs`),
  ]));
  if (!still) box.animate([{ opacity: 0.3 }, { opacity: 1 }], { duration: 250, easing: EASE });
}

function renderPast() {
  for (const code of SEASONS) {
    const { winner, pick, hit } = seasonData(code);
    const button = el("button", { type: "button", ariaPressed: String(code === SEASONS[0]) }, $("seasons"));
    el("strong", { text: season(code) }, button);
    el("span", { text: `${L("Мяч", "Winner")}: ${tr(winner)}` }, button);
    el("span", { text: `${L("Модель", "Model")}: ${short(pick)}` }, button);
    el("em", { className: hit ? "hit" : "miss", text: hit ? L("угадала", "right") : L("мимо", "wrong") }, button);
    button.addEventListener("click", () => {
      for (const other of $("seasons").children) other.setAttribute("aria-pressed", String(other === button));
      renderSeason(code);
    });
  }
  renderSeason(SEASONS[0]);

  const rankings = Object.entries(rankingTotals()).sort((a, b) => b[1].correct - a[1].correct);
  const best = rankingTotals().model;
  $("rankings-claim").textContent = L(`Модель ставит пары номинантов в верном порядке в ${percent(best.correct / best.pairs)} случаев`,
    `The model orders pairs of nominees correctly ${percent(best.correct / best.pairs)} of the time`);
  rankings.forEach(([key, item], i) => {
    const row = el("div", { className: "ranking" }, $("rankings"));
    const name = el("div", {}, row);
    el("strong", { text: tr(item.title) }, name);
    el("small", { text: L(`лидера угадал в ${item.hits} из ${item.seasons} сезонов`, `leader right in ${item.hits} of ${item.seasons} seasons`) }, name);
    const meter = el("div", { className: "meter", tip: L(`${whole(item.correct)} пар из ${item.pairs}`, `${whole(item.correct)} of ${item.pairs} pairs`) }, row);
    el("span", {
      className: key === "model" ? "strong" : "",
      style: { width: `${(100 * item.correct) / item.pairs}%`, "--delay": `${i * 120}ms` },
    }, meter);
    el("output", { value: percent(item.correct / item.pairs) }, row);
  });
  reveal($("rankings"));
}

// --- как считается ---------------------------------------------------------

function renderFormula() {
  for (const key of KEYS) {
    const player = byKey[key];
    const actions = player.totals.goals - player.totals.pen_goals + player.totals.assists;
    const row = el("p", { className: key }, $("formula"));
    el("strong", { text: SHORT[key] }, row);
    for (const [value, label] of [
      [num(actions, 0), L("голы без пенальти и передачи", "non-penalty goals and assists")],
      ["÷", ""],
      [num(player.totals.minutes, 0), L("минут", "minutes")],
      ["× 90 =", ""],
      [num(player.rates.npga_p90, 2), L("за матч", "per match")],
    ]) {
      const part = el("span", { className: label ? "term" : "op" }, row);
      el("b", { text: value }, part);
      if (label) el("small", { text: label }, part);
    }
  }
}

// все игроки позиции точками: видно, где на их фоне стоит игрок. Позиции разные - у каждого своя картинка
function renderSwarm() {
  const mixed = Boolean(D.positions) && D.positions[0] !== D.positions[1];
  const positions = D.positions || ["CF", "CF"];
  const pools = positions.map((position) => POOL.shown[position]);
  // шкала общая, чтобы две картинки можно было сравнивать на глаз
  const max = Math.max(...pools.flat(), ...KEYS.map((key) => byKey[key].rates.npga_p90)) * 1.04;
  // называем группу прямо: «позиция Винисиуса» читателю ничего не говорит
  const crowd = {
    CF: L("центрфорвардов", "centre-forwards"), W: L("вингеров", "wingers"), M: L("полузащитников", "midfielders"),
    FB: L("крайних защитников", "full-backs"), CB: L("центральных защитников", "centre-backs"),
  };
  const all = {
    CF: L("все центрфорварды", "all centre-forwards"), W: L("все вингеры", "all wingers"),
    M: L("все полузащитники", "all midfielders"), FB: L("все крайние защитники", "all full-backs"),
    CB: L("все центральные защитники", "all centre-backs"),
  };
  const minutes = num(D.meta.poolMinutes, 0);
  const start = L(
    "Сам по себе показатель ни о чём не говорит, поэтому модель смотрит, скольких футболист обошёл среди таких же, как он. У центральных защитников отборы и подборы весят в обороне вдвое меньше остального. Групп пять: центрфорварды, вингеры, полузащитники, крайние и центральные защитники. Полузащитников модель ещё делит на опорных, центральных и атакующих, а на картинке они вместе.",
    "A number means little on its own, so the model looks at how many players of his own kind a footballer beats. For centre-backs, tackles and recoveries count half as much as the rest of defence. There are five groups: centre-forwards, wingers, midfielders, full-backs and centre-backs. Midfielders are further split into defensive, central and attacking; the picture shows them together.");
  const group = mixed
    ? L(`Эти двое из разных групп, поэтому картинок две. На каждой игроки пяти сильнейших лиг, сыгравшие в чемпионате хотя бы ${minutes} минут.`,
      `These two are in different groups, so there are two pictures. Each shows players of the top five leagues with at least ${minutes} league minutes.`)
    : L(`На картинке ${all[positions[0]]} пяти сильнейших лиг, сыгравшие в чемпионате хотя бы ${minutes} минут.`,
      `The picture shows ${all[positions[0]]} of the top five leagues with at least ${minutes} league minutes.`);
  const axis = L("Точка означает одного игрока, по горизонтали голы и передачи на матч. Наведите на точку или нажмите на неё, чтобы увидеть, кто это.",
    "Each dot is one player, goals and assists per match run left to right. Point at a dot or tap it to see who it is.");
  $("swarm-text").textContent = `${start} ${group} ${axis}`;
  if (!mixed) {
    swarm(positions[0], KEYS, max);
    return;
  }
  KEYS.forEach((key, i) => {
    el("h4", { text: L(`${SHORT[key]} среди ${crowd[positions[i]]}`, `${SHORT[key]} among ${crowd[positions[i]]}`) }, $("swarm"));
    swarm(positions[i], [key], max);
  });
}

function swarm(position, keys, max) {
  // настоящие цифры в том же порядке, что и имена; POOL.pool здесь не годится: там значения с поправками
  const everyone = POOL.shown[position];
  const chosen = keys.map((key) => ({ name: byKey[key].name, value: byKey[key].rates.npga_p90 }));
  // свою точку выбранный игрок в общей куче не занимает: он уже нарисован большой
  const own = new Set(chosen.map((c) => POOL.poolNames[position]
    .findIndex((name, i) => name === c.name && Math.abs(everyone[i] - c.value) < 0.001)));
  const values = everyone.filter((_, i) => !own.has(i));
  const names = POOL.poolNames[position].filter((_, i) => !own.has(i));
  const x = (v) => 12 + (v / max) * 576;
  const stacks = new Map();
  const dots = values.map((v) => {
    const bin = Math.round(x(v) / 7);
    const level = stacks.get(bin) || 0;
    stacks.set(bin, level + 1);
    return [bin * 7, level];
  });
  // столбец не выше ROWS точек (у защитников без голов их больше сотни): остальные названы
  // числом под графиком, иначе имена уезжают далеко вверх от точек
  const ROWS = 16;
  const tallest = Math.min(ROWS, Math.max(...stacks.values()));
  const hidden = [...stacks.values()].reduce((sum, count) => sum + Math.max(0, count - ROWS), 0);
  const height = tallest * 7 + 30 * keys.length + (hidden ? 12 : 0);
  const box = svg("svg", {
    viewBox: `0 0 600 ${height + 30}`, role: "img",
    "aria-label": L(`Голы и передачи на матч у ${everyone.length} игроков. `, `Goals and assists per match for ${everyone.length} players. `)
      + keys.map((key) => `${SHORT[key]}: ${num(byKey[key].rates.npga_p90, 2)}`).join(", "),
  }, $("swarm"));
  for (const [cx, level] of dots) if (level < ROWS) svg("circle", { cx, cy: height - 4 - level * 7, r: 3 }, box);
  const mark = svg("circle", { class: "mark", r: 5, visibility: "hidden" }, box);
  svg("line", { x1: 0, x2: 600, y1: height + 2, y2: height + 2 }, box);
  for (let tick = 0; tick <= max; tick += 0.25) {
    svg("text", { x: x(tick), y: height + 24, "text-anchor": "middle", text: num(tick, 2) }, box);
  }
  keys.forEach((key, i) => {
    const value = byKey[key].rates.npga_p90;
    const top = 26 + i * 30;
    // у левого края подпись не помещается слева от черты
    const left = x(value) < 140;
    svg("line", { class: key, x1: x(value), x2: x(value), y1: top + 4, y2: height - 4 }, box);
    svg("circle", { class: key, cx: x(value), cy: height - 4, r: 6 }, box);
    svg("text", {
      class: key, x: x(value) + (left ? 6 : -6), y: top + 4, "text-anchor": left ? "start" : "end",
      text: `${SHORT[key]} ${num(value, 2)}`,
    }, box);
  });

  // точки мелкие, поэтому берётся ближайшая к указателю, а не только та, в которую попали
  addTip(box, (event) => {
    const at = new DOMPoint(event.clientX, event.clientY).matrixTransform(box.getScreenCTM().inverse());
    const big = chosen.find((c) => Math.hypot(at.x - x(c.value), at.y - (height - 4)) < 8);
    if (big) {
      mark.setAttribute("visibility", "hidden");
      return `${big.name}: ${num(big.value, 2)}`;
    }
    let best = -1;
    let near = 12;
    dots.forEach(([cx, level], i) => {
      if (level >= ROWS) return;
      const distance = Math.hypot(at.x - cx, at.y - (height - 4 - level * 7));
      if (distance < near) [best, near] = [i, distance];
    });
    mark.setAttribute("visibility", best < 0 ? "hidden" : "visible");
    if (best < 0) return null;
    mark.setAttribute("cx", dots[best][0]);
    mark.setAttribute("cy", height - 4 - dots[best][1] * 7);
    return `${names[best]}: ${num(values[best], 2)}`;
  });
  box.addEventListener("pointerleave", () => mark.setAttribute("visibility", "hidden"));
  if (hidden) {
    el("p", { className: "swarm-more", text: L(
      `Самые высокие столбцы обрезаны: в них не показано ещё ${hidden} ${plural(hidden, "игрок", "игрока", "игроков")}.`,
      `Not everyone fits: ${hidden} dots are left out of the tallest columns.`) }, $("swarm"));
  }
}

function renderSteps() {
  for (const block of D.blocks) {
    const row = el("div", { className: `m-${block.code}` }, $("block-list"));
    el("dt", { text: blockTitle[block.code] }, row);
    el("dd", { text: blockHint[block.code] }, row);
  }
  weightStrip($("weights-strip"), D.weights);
  const list = el("ul", { className: "key-list" }, $("weights-strip"));
  const s = share(D.weights);
  for (const block of D.blocks) {
    const item = el("li", { className: `m-${block.code}` }, list);
    el("strong", { text: num(s[block.code], 0) }, item);
    el("span", { text: blockTitle[block.code] }, item);
  }

  const own = points(byKey.kane);
  const box = $("sum");
  for (const block of D.blocks) {
    const row = el("p", {}, box);
    el("span", { text: blockTitle[block.code] }, row);
    el("span", { className: "math", text: `${num(byKey.kane.blocks[block.code], 0)} × ${num(s[block.code], 0)}${L(" %", "%")}` }, row);
    el("b", { text: num(own[block.code]) }, row);
  }
  const row = el("p", { className: "result-row" }, box);
  el("span", { text: L(`Итог: ${SHORT.kane}`, `${SHORT.kane}'s total`) }, row);
  el("span", { className: "math" }, row);
  el("b", { text: num(total(byKey.kane)) }, row);
}

// --- первоисточники --------------------------------------------------------

const BODY = [[L("правой", "right foot"), 0], [L("левой", "left foot"), 1], [L("головой", "head"), 2]];

function renderProfiles() {
  for (const key of KEYS) {
    const info = profile(key);
    const card = el("article", { className: `profile ${key}` }, $("profiles"));
    el("h3", { text: SHORT[key] }, card);
    const caps = +info.caps;
    const goals = +info.national_goals;
    const number = (n) => (n ? `, ${L("№", "no.")} ${n}` : "");
    facts(el("dl", {}, card), [
      info.born && [L("Дата рождения", "Born"), `${date(info.born)} (${years(age(info.born))})`],
      info.birth_place && [L("Где родился", "Birthplace"), tr(info.birth_place)],
      info.height_cm && [L("Рост", "Height"), `${info.height_cm} ${L("см", "cm")}`],
      info.foot && [L("Рабочая нога", "Stronger foot"), tr(info.foot)],
      info.position && [L("Позиция", "Position"), tr(info.position)],
      [L("Клуб", "Club"), `${tr(info.club)}${number(info.club_number)}`],
      info.contract_until && [L("Контракт до", "Contract until"), date(info.contract_until)],
      info.country && [L("Сборная", "Country"), `${countryName(info.country)}${number(info.national_number)}`],
      info.caps && [L(`За сборную на ${date(info.caps_date)}`, `Caps as of ${date(info.caps_date)}`),
        L(`${caps} ${plural(caps, "матч", "матча", "матчей")}, ${goals} ${plural(goals, "гол", "гола", "голов")}`,
          `${caps} matches, ${goals} goals`)],
    ].filter(Boolean));
    const shots = D.shots[byKey[key].name];
    el("h4", { text: L("Чем бил в этом сезоне", "Shots this season by body part") }, card);
    for (const [title, code] of BODY) {
      const amount = shots.filter((s) => s[5] === code).length;
      const row = el("div", { className: "versus" }, card);
      el("span", { text: title }, row);
      const meter = el("div", { className: "meter" }, row);
      el("span", { className: key, style: { width: `${(100 * amount) / (shots.length || 1)}%` } }, meter);
      el("output", { value: String(amount) }, row);
    }
    if (!info.source) continue;
    const links = el("p", { className: "links" }, card);
    el("a", { href: info.transfermarkt, text: L("Стоимость и трансферы на Transfermarkt", "Value and transfers on Transfermarkt") }, links);
    el("a", { href: info.source, text: L("Источник профиля: Википедия", "Profile source: Wikipedia") }, links);
  }
}

// [название, откуда взять, знаков после запятой, что лучше: 1 больше, -1 меньше, 0 не сравниваем, пояснение]
const NUMBERS = [
  [null, [
    [L("Матчи", "Matches"), (p) => p.totals.matches, 0, 0],
    [L("Минуты", "Minutes"), (p) => p.totals.minutes, 0, 0],
  ]],
  // соседние в паре карточки держат поровну строк, чтобы в них не было пустот
  ["Result", [
    [L("Голы", "Goals"), (p) => p.totals.goals, 0, 1,
      () => L("из них с пенальти: ", "of which penalties: ") + KEYS.map((key) => `${SHORT[key]} ${byKey[key].totals.pen_goals}`).join(", ")],
    [L("Голевые передачи", "Assists"), (p) => p.totals.assists, 0, 1, L("передачи, после которых забили", "passes that led to a goal")],
    [L("Голы и передачи на 90 минут", "Goals and assists per 90"), (p) => p.rates.npga_p90, 2, 1, L("без пенальти, в пересчёте на полный матч", "non-penalty, per full match")],
  ]],
  ["Finishing", [
    ["npxG", (p) => p.totals.npxg, 1, 1, L("сколько голов без пенальти обычно забивают из таких моментов", "non-penalty goals usually scored from such chances")],
    [L("Голы сверх npxG", "Goals above npxG"), (p) => p.rates.overperformance, 1, 1, L("насколько забил больше, чем обещали моменты", "how many more than the chances suggested")],
    [L("Конверсия, %", "Conversion, %"), (p) => p.rates.conversion, 1, 1, L("какая доля ударов без пенальти стала голами", "share of non-penalty shots scored")],
  ]],
  ["Creation", [
    ["xA", (p) => p.totals.xa, 1, 1, L("сколько голов обычно приносят такие передачи", "goals usually produced by these passes")],
    [L("Ключевые передачи на 90 минут", "Key passes per 90"), (p) => p.rates.chances_p90, 2, 1, L("передачи, после которых партнёр бил", "passes followed by a teammate's shot")],
  ]],
  ["Volume", [
    [L("Удары", "Shots"), (p) => p.totals.shots - p.totals.pens_taken, 0, 1, L("за сезон, без пенальти", "season total, no penalties")],
    [L("Удары на 90 минут", "Shots per 90"), (p) => p.rates.shots_p90, 2, 1, L("в пересчёте на полный матч", "per full match")],
  ]],
  ["Defence", [
    [L("Отборы и перехваты на 90 минут", "Tackles and interceptions per 90"), (p) => p.rates.tackles_int_p90, 2, 1, L("отнял мяч или перехватил передачу", "won the ball or cut out a pass")],
    [L("Подборы на 90 минут", "Recoveries per 90"), (p) => p.rates.recoveries_p90, 2, 1, L("сколько раз подобрал ничейный мяч", "loose balls picked up")],
    [L("Блоки и выносы на 90 минут", "Blocks and clearances per 90"), (p) => p.rates.block_clear_p90, 2, 1, L("закрыл удар или выбил мяч", "blocked a shot or cleared the ball")],
  ]],
  ["Possession", [
    [L("Продвижения на 90 минут", "Progressions per 90"), (p) => p.rates.progression_p90, 2, 1, L("пасы и проходы с мячом заметно вперёд", "passes and carries well forward")],
    [L("Точные пасы на 90 минут", "Completed passes per 90"), (p) => p.rates.passes_p90, 1, 1, L("в пересчёте на полный матч", "per full match")],
    [L("Сохранение мяча, %", "Ball retention, %"), (p) => 100 * p.rates.retention, 1, 1, L("доля действий без потери", "share of actions without losing the ball")],
    [L("Удачные обводки на 90 минут", "Successful dribbles per 90"), (p) => p.rates.dribbles_p90, 2, 1, L("обыграл соперника с мячом", "beat an opponent on the ball")],
    [L("Фолы на нём на 90 минут", "Fouls won per 90"), (p) => p.rates.fouled_p90, 2, 1, L("сколько раз против него нарушили правила", "times opponents fouled the player")],
  ]],
  ["FairPlay", [
    [L("Фолы", "Fouls"), (p) => p.totals.fouls, 0, -1, L("чем меньше, тем лучше", "fewer is better")],
    [L("Жёлтые карточки", "Yellow cards"), (p) => p.totals.yellow, 0, -1, L("чем меньше, тем лучше", "fewer is better")],
  ]],
];

// сравнение, как в телетрансляции: две полоски от середины навстречу игрокам
function renderNumbers() {
  for (const [code, rows] of NUMBERS) {
    const card = el("div", { className: `duel ${code && code !== "FairPlay" ? "" : "duel-time"}` }, $("numbers"));
    el("h3", { text: code ? blockTitle[code] ?? L("Реализация, в баллы не входит", "Finishing, not scored") : L("Игровое время", "Playing time") }, card);
    const list = el("ul", {}, card);
    rows.forEach(([title, get, digits, better, hint], i) => {
      const values = KEYS.map((key) => get(byKey[key]));
      const top = Math.max(...values, 0) || 1;
      const row = el("li", {}, list);
      el("strong", { text: title }, row);
      if (hint) el("small", { text: typeof hint === "function" ? hint() : hint }, row);
      KEYS.forEach((key, side) => {
        const lead = better === 0 || (values[side] - values[1 - side]) * better >= 0;
        const half = el("span", { className: `duel-side ${key}${lead ? " lead" : ""}` }, row);
        const value = el("span", { className: "duel-value" }, half);
        el("span", { className: "sr", text: `${SHORT[key]}: ` }, value);
        value.append(num(values[side], digits));
        const track = el("span", { className: "duel-track", ariaHidden: "true" }, half);
        el("span", {
          style: { "--len": `${(100 * Math.max(values[side], 0)) / top}%`, "--delay": `${i * 70}ms` },
        }, track);
      });
    });
    reveal(card);
  }
}

// поле целиком, атака слева направо; клетки из источника: 16 вдоль и 12 поперёк,
// поперёк отсчёт идёт от правой бровки атакующего, поэтому на экране он снизу вверх
function renderHeatmaps() {
  for (const key of KEYS) {
    const map = D.heatmaps[byKey[key].name];
    const figure = el("figure", { className: key }, $("heatmaps"));
    const caption = el("figcaption", { text: SHORT[key] }, figure);
    el("small", { text: L(`Карта есть для ${map.matches} ${plural(map.matches, "матча", "матчей", "матчей")} из ${map.of}`,
      `Map available for ${map.matches} of ${map.of} matches`) }, caption);
    const field = svg("svg", { viewBox: "-1 -1 107 70", role: "img", "aria-label": `${L("Где касался мяча", "Touch map")}: ${SHORT[key]}` }, figure);
    const max = Math.max(...map.cells.map((c) => c[2]));
    const w = 105 / 16;
    const h = 68 / 12;
    for (const [cx, cy, actions] of map.cells) {
      const cell = svg("rect", {
        class: "touch", x: cx * w, y: (11 - cy) * h, width: w - 0.25, height: h - 0.25,
        "fill-opacity": (0.08 + 0.92 * (actions / max) ** 0.8).toFixed(2),
      }, field);
      addTip(cell, L(`${actions} ${plural(actions, "действие", "действия", "действий")} за сезон`, `${actions} actions this season`));
    }
    const line = (tag, attrs) => svg(tag, { class: "pitch-line", ...attrs }, field);
    line("rect", { x: 0, y: 0, width: 105, height: 68 });
    line("line", { x1: 52.5, y1: 0, x2: 52.5, y2: 68 });
    line("circle", { cx: 52.5, cy: 34, r: 9.15 });
    for (const [x, deep] of [[0, 1], [105, -1]]) {
      line("rect", { x: deep > 0 ? x : x - 16.5, y: 13.84, width: 16.5, height: 40.32 });
      line("rect", { x: deep > 0 ? x : x - 5.5, y: 24.84, width: 5.5, height: 18.32 });
    }
    reveal(figure);
  }
}

function renderPitches() {
  // 45 метров перед воротами соперника, ворота сверху
  for (const key of KEYS) {
    const shots = D.shots[byKey[key].name];
    const goals = shots.filter((s) => s[3]).length;
    const xg = shots.reduce((sum, s) => sum + s[2], 0);
    const figure = el("figure", { className: key }, $("pitches"));
    const caption = el("figcaption", { text: SHORT[key] }, figure);
    el("small", { text: L(`Ударов ${shots.length}, голов ${goals}, xG ${num(xg)}`, `${shots.length} shots, ${goals} goals, ${num(xg)} xG`) }, caption);
    const field = svg("svg", { viewBox: "-1 -3 70 50", role: "img", "aria-label": `${L("Карта ударов", "Shot map")}: ${SHORT[key]}` }, figure);
    const line = (tag, attrs) => svg(tag, { class: "pitch-line", ...attrs }, field);
    line("path", { d: "M0 46 V0 H68 V46" });
    line("rect", { x: 30.34, y: -2, width: 7.32, height: 2 });
    line("rect", { x: 13.84, y: 0, width: 40.32, height: 16.5 });
    line("rect", { x: 24.84, y: 0, width: 18.32, height: 5.5 });
    line("path", { d: "M26.69 16.5 A9.15 9.15 0 0 0 41.31 16.5" });
    // голы рисуются поверх промахов и появляются после них
    [...shots].sort((a, b) => a[3] - b[3]).forEach(([x, y, chance, goal, penalty], i) => {
      const dot = svg("circle", {
        class: `shot ${goal ? "goal" : "miss"} ${key}`,
        cx: 68 - y,
        cy: Math.min(105 - x, 45),
        r: 0.55 + 1.6 * Math.sqrt(chance),
      }, field);
      dot.style.setProperty("--delay", `${i * 6}ms`);
      addTip(dot, `${goal ? L("Гол", "Goal") : L("Без гола", "No goal")}${penalty ? L(", пенальти", ", penalty") : ""}, xG ${num(chance, 2)}`);
    });
    reveal(figure);
  }
  for (const [title, goalsOnly] of [[L("Все удары", "All shots"), false], [L("Только голы", "Goals only"), true]]) {
    const button = el("button", { type: "button", text: title, ariaPressed: String(!goalsOnly) }, $("shot-filter"));
    button.addEventListener("click", () => {
      $("pitches").classList.toggle("goals-only", goalsOnly);
      for (const other of $("shot-filter").children) other.setAttribute("aria-pressed", String(other === button));
    });
  }
}

function showTab(name) {
  for (const button of $("tabs").children) button.setAttribute("aria-pressed", String(button.dataset.tab === name));
  for (const panel of document.querySelectorAll("[data-panel]")) panel.hidden = panel.dataset.panel !== name;
  $("sources").querySelector(".sheet-body").scrollTop = 0;
}

function setupSources() {
  const dialog = $("sources");
  for (const opener of document.querySelectorAll("[data-open]")) {
    opener.addEventListener("click", () => {
      showTab(opener.dataset.open);
      dialog.showModal();
    });
  }
  for (const button of $("tabs").children) button.addEventListener("click", () => showTab(button.dataset.tab));
  $("close").addEventListener("click", () => dialog.close());
  // щелчок мимо окна закрывает его
  dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
  dialog.addEventListener("close", () => { $("tip").hidden = true; });
}

// --- общее -----------------------------------------------------------------

// подсветка переключателя едет к нажатой кнопке; если веса свои, гаснет
function slidingMark(box) {
  const move = () => {
    const active = box.querySelector('[aria-pressed="true"]');
    box.classList.toggle("marked", Boolean(active));
    if (!active) return;
    for (const [name, value] of [["x", active.offsetLeft], ["y", active.offsetTop], ["w", active.offsetWidth], ["h", active.offsetHeight]]) {
      box.style.setProperty(`--${name}`, `${value}px`);
    }
  };
  new MutationObserver(move).observe(box, { subtree: true, attributeFilter: ["aria-pressed"] });
  new ResizeObserver(move).observe(box);
  move();
}

// details сам раскрывается рывком, поэтому высоту ведём вручную
function smoothDetails(details) {
  const summary = details.querySelector("summary");
  let motion = null;
  let opening = details.open;
  summary.addEventListener("click", (event) => {
    if (still) return;
    event.preventDefault();
    const from = details.getBoundingClientRect().height;
    opening = !(motion ? opening : details.open);
    if (motion) motion.cancel();
    details.style.overflow = "hidden";
    const { marginTop, marginBottom } = getComputedStyle(summary);
    const closed = summary.offsetHeight + parseFloat(marginTop) + parseFloat(marginBottom);
    details.open = true;
    const full = details.getBoundingClientRect().height;
    details.classList.toggle("closing", !opening);
    motion = details.animate({ height: [`${from}px`, `${opening ? full : closed}px`] }, { duration: 450, easing: EASE, fill: "forwards" });
    motion.onfinish = () => {
      details.open = opening;
      details.classList.remove("closing");
      details.style.overflow = "";
      motion.cancel(); // держал конечную высоту, пока не снят open
      motion = null;
    };
  });
}

// в шапке подсвечен раздел, который сейчас на экране
function setupSpy() {
  if (!("IntersectionObserver" in window)) return;
  const links = new Map([...$("nav").children].filter((a) => a.hash).map((a) => [a.hash.slice(1), a]));
  const spy = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      const link = links.get(entry.target.id);
      if (!entry.isIntersecting) {
        link.removeAttribute("aria-current");
        continue;
      }
      link.setAttribute("aria-current", "true");
      // на узком экране меню листается само, чтобы текущий пункт был виден
      $("nav").scrollTo({ left: link.offsetLeft - 16, behavior: still ? "auto" : "smooth" });
    }
  }, { rootMargin: "-45% 0px -54% 0px" });
  for (const id of links.keys()) spy.observe($(id));
}

function fillText() {
  const kane = byKey.kane;
  const mbappe = byKey.mbappe;
  const all = rankingTotals();
  const earlier = rankingTotals(past.filter((row) => row.season !== SEASONS[0]));
  const { low, high } = D.noise.gap;
  const side = (gap) => `${num(Math.abs(gap))} (${SHORT[winnerOf(gap)]})`;
  const values = {
    choices: POOL.players.length,
    pool: D.meta.pool,
    poolMinutes: num(D.meta.poolMinutes, 0),
    matches: num(D.meta.matches, 0),
    firstDate: date(D.meta.firstDate),
    lastDate: date(D.meta.lastDate),
    noiseSamples: num(D.noise.samples, 0),
    noiseRange: L(`${side(low)} и ${side(high)}`, `${side(low)} and ${side(high)}`),
    pairs: all.model.pairs,
    season: D.meta.season,
    statsPast: percent(earlier.stats.correct / earlier.stats.pairs),
    fair: D.fairplay === undefined ? "" : num(D.fairplay, 0),
  };
  for (const node of document.querySelectorAll("[data-fill]")) node.textContent = values[node.dataset.fill];

  const leader = winnerOf(modelGap);
  const other = leader === "kane" ? "mbappe" : "kane";
  const stats = scenarioBy.stats;
  const onStats = winnerOf(stats.gap);
  const score = `${num(stats[onStats])} ${L("против", "to")} ${num(stats[onStats === "kane" ? "mbappe" : "kane"])}`;
  const why = !BALL ? "" : onStats === leader
    ? L(`По одной статистике, без трофеев и фейр-плея, впереди тоже ${SHORT[leader]}: ${score}.`,
      `On statistics alone, without trophies and fair play, ${SHORT[leader]} is also ahead, ${score}.`)
    : L(`А по одной статистике впереди был бы ${SHORT[other]}: ${score}. Итог меняют трофеи.`,
      `On statistics alone ${SHORT[other]} would be ahead, ${score}. Trophies turn it round.`);
  renderVerdict(leader, why);

  if (BALL) {
    const [kaneVotes, mbappeVotes] = [byKey.kane.votePoints, byKey.mbappe.votePoints];
    $("votes").textContent = L(
      `${num(kaneVotes, 0)} ${scoreWord(kaneVotes)} против ${num(mbappeVotes, 0)} у Мбаппе`,
      `${num(kaneVotes, 0)} points to Mbappé's ${num(mbappeVotes, 0)}`);
  }
  for (const node of document.querySelectorAll("[data-name]")) node.textContent = SHORT[node.dataset.name];
  // что сильнее у каждого, для заголовка над многоугольниками
  const strong = (key, other) => {
    const names = D.blocks.filter((b) => byKey[key].blocks[b.code] - byKey[other].blocks[b.code] >= 5)
      .map((b) => IN_BLOCK[b.code]);
    return names.length > 1 ? `${names.slice(0, -1).join(", ")}${L(" и ", " and ")}${names[names.length - 1]}` : names[0];
  };
  const ahead = KEYS.map((key, i) => {
    const where = strong(key, KEYS[1 - i]);
    return where && `${SHORT[key]} ${L("впереди в", "leads on")} ${where}`;
  }).filter(Boolean);
  $("stats-claim").textContent = ahead.join(L(", ", "; ")) || L("По блокам игроки почти равны", "The two are close in every block");
}

// вывод модели крупно, цветом победителя: его не должно быть можно пролистать
function renderVerdict(leader, why) {
  const box = $("claim");
  box.textContent = "";
  const level = Math.abs(modelGap) < 0.05;
  box.className = `verdict ${level ? "level" : leader}`;
  const top = el("div", { className: "verdict-top" }, box);
  const head = el("div", { className: "verdict-head" }, top);
  el("p", { className: "verdict-kicker", text: level ? L("Модель никого не выбирает", "The model picks neither")
    : Math.abs(modelGap) < 2 ? L("Модель выбирает, но едва", "The model picks, only just")
      : L("Модель выбирает", "The model picks") }, head);
  const name = level ? L("Поровну", "Level") : SHORT[leader];
  const line = el("p", { className: "verdict-name", text: name }, head);
  // кегль подбирается по самому длинному слову, чтобы имя не разрывалось посередине
  line.style.setProperty("--letters", Math.max(...name.split(/[ -]/).map((word) => word.length)));
  if (!level) {
    const gap = el("p", { className: "verdict-gap" }, head);
    el("strong", { text: `+${num(Math.abs(modelGap))}` }, gap);
    el("span", { text: L("балла из 100", "points out of 100") }, gap);
  }
  // фото победителя, при равенстве обоих; подпись об авторе уже есть у карточки игрока.
  // Снимка нет или он не загрузился - инициалы, как в карточке
  const frame = el("div", { className: "verdict-photos" }, top);
  for (const key of level ? KEYS : [leader]) {
    const card = byKey[key];
    const photo = photoOf(card);
    if (!photo) {
      frame.append(monogram(card.name));
      continue;
    }
    const img = el("img", { src: photo.src, alt: photo.alt, width: 400, height: 500 }, frame);
    img.addEventListener("error", () => img.replaceWith(monogram(card.name)));
  }
  const scores = el("p", { className: "verdict-scores" }, box);
  for (const key of level ? KEYS : [leader, KEYS.find((other) => other !== leader)]) {
    const side = el("span", { text: SHORT[key] }, scores);
    el("b", { text: num(total(byKey[key])) }, side);
  }
  if (why) el("p", { className: "verdict-why", text: why }, box);
  reveal(box);
}

// статичный текст написан по-русски прямо в index.html, английский лежит в en.js
// переключатель сезонов и честная оговорка, что идущий сезон неполный
function renderSeasons() {
  if (BALL || !window.DATA.live) return;
  const box = $("season-switch");
  box.hidden = false;
  for (const season of [window.DATA.live, window.DATA.meta.season]) {
    const title = season === window.DATA.live ? `${season} · ${L("текущий сезон", "current season")}` : season;
    const button = el("button", { type: "button", text: title }, box);
    button.setAttribute("aria-pressed", String(season === D.meta.season));
    button.addEventListener("click", () => {
      if (window.self !== window.top) {
        try { sessionStorage.setItem("season", season); } catch (e) { /* память закрыта */ }
        window.location.reload();
        return;
      }
      const url = new URL(window.location.href);
      url.searchParams.set("season", season);
      window.location.assign(url);
    });
  }
  if (!D.meta.live) return;
  const note = $("season-note");
  note.hidden = false;
  note.textContent = L(
    `Сезон ещё идёт: матчи по ${date(D.meta.lastDate)}, без кубков стран (их матчей в источнике нет), сравнение с игроками, у которых в чемпионате от ${num(D.meta.poolMinutes, 0)} минут. Баллы будут заметно меняться, трофеев пока нет.`,
    `The season is still on: matches up to ${date(D.meta.lastDate)}, domestic cups not included (the source has no such matches), compared with players who have ${num(D.meta.poolMinutes, 0)}+ league minutes. Scores will move a lot, and there are no trophies yet.`,
  );
  $("trophies").hidden = true;
  document.querySelector('#nav a[href="#trophies"]').hidden = true;
}

function translatePage() {
  document.documentElement.lang = LANG;
  document.title = BALL ? `${NAME} · ${L("Кейн или Мбаппе", "Kane or Mbappé")}`
    : `${NAME} · ${L("открытая модель сравнения футболистов", "an open model for comparing footballers")}`;
  if (LANG === "ru") return;
  for (const node of document.querySelectorAll("[data-i18n]")) node.innerHTML = window.EN.page[node.dataset.i18n];
  for (const node of document.querySelectorAll("[data-i18n-label]")) node.setAttribute("aria-label", window.EN.page[node.dataset.i18nLabel]);
}

function setupTools() {
  const lang = $("lang");
  const other = L("en", "ru");
  lang.textContent = other.toUpperCase();
  lang.lang = other;
  lang.setAttribute("aria-label", L("Switch to English", "Переключить на русский"));
  lang.addEventListener("click", () => {
    const url = new URL(window.location.href);
    if (remember("lang", other)) url.searchParams.delete("lang");
    else url.searchParams.set("lang", other);
    if (url.href === window.location.href) window.location.reload();
    else window.location.replace(url.href);
  });

  const theme = $("theme");
  const dark = () => document.documentElement.dataset.theme === "dark";
  const label = () => {
    theme.title = dark() ? L("Включить светлую тему", "Switch to light theme") : L("Включить тёмную тему", "Switch to dark theme");
    theme.setAttribute("aria-label", theme.title);
  };
  theme.addEventListener("click", () => {
    const next = dark() ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    remember("theme", next);
    label();
  });
  label();
}

// --- поделиться ------------------------------------------------------------

const SITE_URL = "https://7t33nth.github.io/Sofist/";

// в ссылке всё названо явно: пара по умолчанию и текущий сезон со временем сменятся
function shareUrl(w) {
  const page = FRAMED ? SITE_URL + (BALL ? "kane-mbappe.html" : "") : window.location.origin + window.location.pathname;
  const url = new URL(page);
  if (!BALL) {
    url.searchParams.set("a", PAIR[0]);
    url.searchParams.set("b", PAIR[1]);
    url.searchParams.set("season", D.meta.season);
  }
  if (!sameWeights(w, D.weights)) {
    url.searchParams.set("w", window.WEIGHTS.encode(w));
    url.hash = "lab"; // сверху страницы счёт модели, а прислали свой
  }
  return url.href;
}

function shareCard(w) {
  const s = share(w);
  const totals = KEYS.map((key) => total(byKey[key], w));
  // разница тех чисел, что видны на картинке
  const gap = (Math.round(10 * totals[0]) - Math.round(10 * totals[1])) / 10;
  const own = !sameWeights(w, D.weights);
  const score = (key) => `${SHORT[key]} ${num(total(byKey[key]))}`;
  return {
    season: D.meta.live
      ? L(`Сезон ${D.meta.season}, матчи по ${date(D.meta.lastDate)}`, `${D.meta.season} season, matches up to ${date(D.meta.lastDate)}`)
      : L(`Сезон ${D.meta.season}`, `${D.meta.season} season`),
    sides: KEYS.map((key, i) => ({
      name: SHORT[key],
      about: `${tr(profile(key).club)}, ${POSITION[player(byKey[key].name).position]}`,
      value: totals[i], score: num(totals[i]),
    })),
    outOf: L("из 100", "out of 100"),
    verdict: Math.abs(gap) < 0.05 ? L("Поровну", "Level")
      : L(`${SHORT[winnerOf(gap)]} впереди на ${num(Math.abs(gap))} балла`, `${SHORT[winnerOf(gap)]} leads by ${num(Math.abs(gap))} points`),
    mode: own ? L(`Свои веса. С весами модели: ${score("kane")}, ${score("mbappe")}`, `Own weights. With model weights: ${score("kane")}, ${score("mbappe")}`)
      : L("С весами модели", "With model weights"),
    rows: D.blocks.map((b) => {
      const values = KEYS.map((key) => byKey[key].blocks[b.code]);
      return {
        title: blockTitle[b.code], off: s[b.code] < 0.05, values, labels: values.map((v) => num(v, 0)),
        weight: L(`вес ${percent(s[b.code] / 100)}`, `weight ${percent(s[b.code] / 100)}`),
      };
    }),
    address: (FRAMED ? SITE_URL : window.location.origin + window.location.pathname)
      .replace(/^https?:\/\//, "").replace(/(index|kane-mbappe)\.html$/, "").replace(/\/$/, ""),
  };
}

let shareImage = null;

async function openShare(w) {
  const own = !sameWeights(w, D.weights);
  const copy = $("share-copy");
  $("share-url").value = shareUrl(w);
  copy.textContent = L("Скопировать ссылку", "Copy link");
  $("share-note").textContent = [
    own ? L("Откроется эта же пара с вашими весами.", "Opens the same pair with your weights.")
      : L("Откроется эта же пара с весами модели.", "Opens the same pair with the model weights."),
    D.meta.live && L("Сезон идёт, поэтому баллы по ссылке будут обновляться, а на картинке останутся сегодняшними.",
      "The season is still on, so scores behind the link will update while the image keeps today’s."),
  ].filter(Boolean).join(" ");
  const image = $("share-image");
  const card = shareCard(w);
  image.alt = `${card.sides.map((side) => `${side.name} ${side.score}`).join(", ")}. ${card.verdict}`;
  image.style.visibility = "hidden";
  $("share-send").hidden = true;
  $("share").showModal();
  const canvas = await window.drawCard(card);
  const blob = await new Promise((resolve) => { canvas.toBlob(resolve, "image/png"); });
  if (image.src) URL.revokeObjectURL(image.src);
  const name = `sofist-${KEYS.map((key) => fold(lastName(byKey[key].name)).replace(/[^a-z]+/g, "-")).join("-")}.png`;
  image.src = URL.createObjectURL(blob);
  image.style.visibility = "";
  $("share-save").href = image.src;
  $("share-save").download = name;
  shareImage = new File([blob], name, { type: "image/png" });
  $("share-send").hidden = FRAMED || !(navigator.canShare && navigator.canShare({ files: [shareImage] }));
}

function setupShare() {
  const dialog = $("share");
  const input = $("share-url");
  $("share-model").addEventListener("click", () => openShare(D.weights));
  $("share-own").addEventListener("click", () => openShare(weights));
  $("share-close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
  input.addEventListener("focus", () => input.select());
  $("share-copy").addEventListener("click", async () => {
    let done = true;
    try {
      await navigator.clipboard.writeText(input.value);
    } catch (e) {
      input.select(); // буфер закрыт: старый способ, а если и он не сработал, ссылка уже выделена
      done = document.execCommand("copy");
    }
    $("share-copy").textContent = done ? L("Скопировано", "Copied") : L("Скопируйте вручную", "Copy it by hand");
  });
  $("share-send").addEventListener("click", () => {
    navigator.share({ files: [shareImage], text: $("share-image").alt, url: input.value }).catch(() => { /* передумали */ });
  });
}

translatePage();
setupTools();
setupPageLinks();
setupPicker();
fillText();
renderPlayers();
renderHeadline();
renderRadar();
renderDots();
setupViews();
renderSeasons();
if (!D.meta.live) renderHonours(); // в идущем сезоне трофеев ещё нет
renderGaps();
renderFacts();
renderScenarios();
renderGrid();
renderLuck();
buildControls();
setupShare();
if (BALL) buildNominees();
update();
if (!BALL) $("lost-note").hidden = !window.LOST;
if (BALL) renderPast();
renderFormula();
if (!BALL) window.renderForm();
renderSwarm();
renderSteps();
renderProfiles();
renderNumbers();
renderHeatmaps();
renderPitches();
setupSources();
setupSpy();
document.querySelectorAll(".presets").forEach(slidingMark);
document.querySelectorAll("details").forEach(smoothDetails);
// пока страница рисовалась, раздел уехал вниз, поэтому к весам из ссылки прокручиваем ещё раз
if (ASKED_WEIGHTS && window.location.hash === "#lab") $("lab").scrollIntoView({ behavior: "instant" });
