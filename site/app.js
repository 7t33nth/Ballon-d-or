"use strict";

// Всё, что показывает страница, берётся из data.js, его собирает ballon/build.py.
const D = window.DATA;
const KEYS = ["kane", "mbappe"];
const SHORT = { kane: "Кейн", mbappe: "Мбаппе" };
const subjects = D.players.filter((p) => p.subject);
const byKey = { kane: subjects[0], mbappe: subjects[1] };
const blockTitle = Object.fromEntries(D.blocks.map((b) => [b.code, b.title]));

let weights = { ...D.weights };

const $ = (id) => document.getElementById(id);
const num = (x, digits = 1) =>
  x.toLocaleString("ru-RU", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const percent = (x) => `${num(100 * x, 0)} %`;
const date = (iso) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("ru-RU", { day: "numeric", month: "long", year: "numeric" });

// text ставится через textContent, чтобы имена из данных не превращались в разметку
function el(tag, props = {}, parent) {
  const node = document.createElement(tag);
  const { text, tip, style, ...rest } = props;
  Object.assign(node, rest);
  if (text !== undefined) node.textContent = text;
  if (style) Object.assign(node.style, style);
  if (tip) addTip(node, tip);
  if (parent) parent.append(node);
  return node;
}

function svg(tag, attrs = {}, parent) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
  if (parent) parent.append(node);
  return node;
}

function addTip(node, text) {
  const tip = $("tip");
  const move = (event) => {
    tip.textContent = typeof text === "function" ? text() : text;
    tip.hidden = false;
    const x = Math.min(event.clientX + 12, window.innerWidth - tip.offsetWidth - 8);
    tip.style.left = `${Math.max(8, x)}px`;
    tip.style.top = `${Math.max(8, event.clientY - tip.offsetHeight - 12)}px`;
  };
  node.addEventListener("pointermove", move);
  node.addEventListener("pointerdown", move);
  node.addEventListener("pointerleave", () => { tip.hidden = true; });
}
window.addEventListener("scroll", () => { $("tip").hidden = true; }, { passive: true });

function share(w) {
  const sum = Object.values(w).reduce((a, b) => a + b, 0) || 1;
  return Object.fromEntries(Object.entries(w).map(([key, value]) => [key, (100 * value) / sum]));
}

function points(player, w = weights) {
  const s = share(w);
  return Object.fromEntries(D.blocks.map((b) => [b.code, (player.blocks[b.code] * s[b.code]) / 100]));
}

const total = (player, w = weights) => Object.values(points(player, w)).reduce((a, b) => a + b, 0);

// --- веса и всё, что от них зависит ---------------------------------------

function major(stats, team, fairplay) {
  const statsSum = D.statBlocks.reduce((sum, code) => sum + D.weights[code], 0);
  const result = { Team: team, FairPlay: fairplay };
  for (const code of D.statBlocks) result[code] = (stats * D.weights[code]) / statsSum;
  return result;
}

const PRESETS = [
  ["Как в модели", { ...D.weights }],
  ["Только статистика", major(100, 0, 0)],
  ["Без трофеев", major(70, 0, 30)],
  ["Критерии поровну", major(100 / 3, 100 / 3, 100 / 3)],
];

const sameWeights = (a, b) => {
  const x = share(a);
  const y = share(b);
  return D.blocks.every((block) => Math.abs(x[block.code] - y[block.code]) < 0.05);
};

function buildControls() {
  for (const [title, preset] of PRESETS) {
    const button = el("button", { type: "button", text: title }, $("presets"));
    button.addEventListener("click", () => { weights = { ...preset }; syncSliders(); update(); });
  }
  for (const block of D.blocks) {
    const box = el("div", { className: "slider" }, $("sliders"));
    const label = el("label", { htmlFor: `w-${block.code}` }, box);
    el("span", { text: block.title }, label);
    el("output", { id: `o-${block.code}` }, label);
    const input = el("input", { type: "range", id: `w-${block.code}`, min: 0, max: 100, step: 1 }, box);
    input.addEventListener("input", () => {
      // двигая один ползунок, человек видит остальные на прежних местах
      weights = Object.fromEntries(D.blocks.map((b) => [b.code, Number($(`w-${b.code}`).value)]));
      if (Object.values(weights).every((v) => v === 0)) {
        weights[block.code] = 1;
        input.value = 1;
      }
      update();
    });
    el("small", { text: block.hint }, box);
  }
  syncSliders();
}

function syncSliders() {
  for (const block of D.blocks) $(`w-${block.code}`).value = Math.round(weights[block.code]);
}

function update() {
  const s = share(weights);
  for (const block of D.blocks) $(`o-${block.code}`).value = percent(s[block.code] / 100);
  [...$("presets").children].forEach((button, i) =>
    button.setAttribute("aria-pressed", String(sameWeights(weights, PRESETS[i][1]))));
  renderScore();
  renderNominees();
}

function renderScore() {
  const totals = {};
  for (const key of KEYS) {
    const own = points(byKey[key]);
    totals[key] = total(byKey[key]);
    $(`score-${key}`).textContent = num(totals[key]);
    const stack = $(`stack-${key}`);
    stack.replaceChildren();
    for (const block of D.blocks) {
      if (own[block.code] < 0.05) continue;
      el("span", {
        style: { width: `${own[block.code]}%` },
        tip: `${block.title}: ${num(own[block.code])} из ${num(share(weights)[block.code])}`,
      }, stack);
    }
  }

  const gap = totals.kane - totals.mbappe;
  const leader = gap >= 0 ? "kane" : "mbappe";
  $("verdict").textContent = Math.abs(gap) < 0.05
    ? "Поровну."
    : `${SHORT[leader]} впереди на ${num(Math.abs(gap))} балла из 100.`;

  // шкала растёт вместе с разрывом; Кейн слева, Мбаппе справа
  const span = Math.max(20, Math.ceil(Math.abs(gap) / 10) * 10);
  const at = (value) => 50 - (50 * value) / span;
  const mark = $("beam-mark");
  mark.style.left = `${at(gap)}%`;
  mark.style.background = `var(--${leader})`;

  const noise = $("beam-noise");
  noise.hidden = !sameWeights(weights, D.weights);
  $("beam-note").hidden = noise.hidden;
  noise.style.left = `${at(D.noise.gap.high)}%`;
  noise.style.width = `${at(D.noise.gap.low) - at(D.noise.gap.high)}%`;
}

function renderNominees() {
  const box = $("nominees");
  box.replaceChildren();
  const ranked = D.players
    .map((p) => ({ player: p, value: total(p) }))
    .sort((a, b) => b.value - a.value);
  for (const { player, value } of ranked) {
    const row = el("div", { className: "nominee" }, box);
    const name = el("div", {}, row);
    el("strong", { text: player.short }, name);
    el("small", { text: player.votePlace ? `в голосовании ${player.votePlace}-й` : "вне десятки" }, name);
    const meter = el("div", { className: "meter" }, row);
    const key = KEYS.find((k) => byKey[k] === player) || "";
    el("span", { className: key, style: { width: `${value}%` } }, meter);
    el("output", { value: num(value) }, row);
  }
}

// --- то, что от ползунков не зависит --------------------------------------

function renderDots() {
  const box = $("dots");
  for (const block of D.blocks) {
    const row = el("div", { className: "dot-row" }, box);
    const title = el("div", {}, row);
    el("strong", { text: block.title }, title);
    el("small", { text: block.hint }, title);
    const track = el("div", { className: "track" }, row);
    const [a, b] = KEYS.map((key) => byKey[key].blocks[block.code]);
    el("span", { className: "link", style: { left: `${Math.min(a, b)}%`, width: `${Math.abs(a - b)}%` } }, track);
    // почти равные значения разводим по высоте, иначе одна точка закроет другую
    const shift = Math.abs(a - b) < 2.5 ? { kane: "-6px", mbappe: "6px" } : {};
    KEYS.forEach((key) => el("span", {
      className: `dot ${key}`,
      style: { left: `${byKey[key].blocks[block.code]}%`, marginTop: shift[key] || "0" },
      tip: `${SHORT[key]}: ${num(byKey[key].blocks[block.code], 0)} из 100`,
    }, track));
    const pair = el("div", { className: "pair" }, row);
    el("span", { className: "kane", text: num(a, 0) }, pair);
    el("span", { className: "mbappe", text: num(b, 0) }, pair);
  }
}

function table(node, head, rows) {
  const headRow = el("tr", {}, el("thead", {}, node));
  head.forEach((text) => el("th", { text, scope: "col" }, headRow));
  const body = el("tbody", {}, node);
  for (const [first, ...rest] of rows) {
    const tr = el("tr", {}, body);
    el("th", { text: first, scope: "row" }, tr);
    rest.forEach((text) => el("td", { text }, tr));
  }
}

function renderNumbers() {
  const t = (key) => byKey[key].totals;
  const r = (key) => byKey[key].rates;
  const whole = (column) => KEYS.map((key) => num(t(key)[column], 0));
  const per = (column, digits = 2) => KEYS.map((key) => num(r(key)[column], digits));
  table($("numbers"), ["", "Кейн", "Мбаппе"], [
    ["Матчи", ...whole("matches")],
    ["Минуты", ...whole("minutes")],
    ["Голы", ...whole("goals")],
    ["из них с пенальти", ...whole("pen_goals")],
    ["Голевые передачи", ...whole("assists")],
    ["npxG", ...KEYS.map((key) => num(t(key).npxg))],
    ["xA", ...KEYS.map((key) => num(t(key).xa))],
    ["Голы и передачи без пенальти на 90", ...per("npga_p90")],
    ["Ключевые передачи на 90", ...per("chances_p90")],
    ["Удары без пенальти на 90", ...per("shots_p90")],
    ["Конверсия без пенальти, %", ...per("conversion", 1)],
    ["Отборы и перехваты на 90", ...per("tackles_int_p90")],
    ["Фолы", ...whole("fouls")],
    ["Жёлтые карточки", ...whole("yellow")],
  ]);
}

function renderHonours() {
  for (const key of KEYS) {
    const box = el("div", {}, $("honours"));
    el("h4", { text: SHORT[key] }, box);
    const list = el("ul", {}, box);
    for (const honour of byKey[key].honours) {
      const item = el("li", { className: honour.counted ? "" : "skip" }, list);
      const what = el("span", {}, item);
      el("a", { href: honour.source, text: honour.title }, what);
      el("small", { text: honour.counted ? honour.competition : `${honour.competition}, только в сценарии` }, what);
      el("strong", { text: honour.counted ? `+${honour.points}` : `(+${honour.points})` }, item);
    }
  }
}

function renderScenarios() {
  const max = Math.max(...D.scenarios.map((s) => Math.abs(s.gap)));
  for (const scenario of D.scenarios) {
    const row = el("div", { className: `scenario ${scenario.code === "base" ? "base" : ""}` }, $("scenarios"));
    el("span", { text: scenario.scenario }, row);
    const track = el("div", {
      className: "bar-track",
      tip: `Кейн ${num(scenario.kane)}, Мбаппе ${num(scenario.mbappe)}`,
    }, row);
    el("span", {
      className: scenario.gap >= 0 ? "kane" : "mbappe",
      style: { width: `${(50 * Math.abs(scenario.gap)) / max}%` },
    }, track);
    el("output", { value: num(Math.abs(scenario.gap)) }, row);
  }
}

function renderHeat() {
  const grid = D.gridStats;
  const rows = [...new Set(grid.map((g) => g.result_w))].sort((a, b) => a - b);
  const cols = [...new Set(grid.map((g) => g.creation_w))].sort((a, b) => a - b);
  const max = Math.max(...grid.map((g) => Math.abs(g.gap)));
  const box = $("heat");
  box.style.gridTemplateColumns = `repeat(${cols.length + 1}, 1fr)`;
  el("div", { className: "head", text: "" }, box);
  cols.forEach((c) => el("div", { className: "head", text: num(c, c % 1 ? 1 : 0) }, box));
  for (const r of rows) {
    el("div", { className: "head", text: num(r, r % 1 ? 1 : 0) }, box);
    for (const c of cols) {
      const cell = grid.find((g) => g.result_w === r && g.creation_w === c);
      if (!cell) { el("div", {}, box); continue; }
      const key = cell.gap >= 0 ? "kane" : "mbappe";
      const strength = Math.round((65 * Math.abs(cell.gap)) / max);
      const isBase = Math.abs(r - D.weights.Result) <= 1.25 && Math.abs(c - D.weights.Creation) <= 1.25;
      el("div", {
        className: `cell ${isBase ? "base" : ""}`,
        text: num(Math.abs(cell.gap), 0),
        style: { background: `color-mix(in srgb, var(--${key}) ${strength}%, var(--neutral))` },
        tip: `Голы и передачи ${num(r, 1)}, создание ${num(c, 1)}, оборона ${num(cell.defence_w, 1)}: `
          + `${SHORT[key]} впереди на ${num(Math.abs(cell.gap))}`,
      }, box);
    }
  }
}

function renderHistogram() {
  const { edges, counts } = D.noise.histogram;
  const max = Math.max(...counts);
  // слева выигрыш Кейна, как на весах
  for (let i = counts.length - 1; i >= 0; i -= 1) {
    const low = edges[i];
    const high = edges[i + 1];
    const col = el("div", {
      className: "col",
      tip: `Перевес от ${num(low, 0)} до ${num(high, 0)}: ${percent(counts[i] / D.noise.samples)} прогонов`,
    }, $("hist"));
    el("div", { className: `bar ${low >= 0 ? "kane" : "mbappe"}`, style: { height: `${(100 * counts[i]) / max}%` } }, col);
    if (high % 4 === 0) el("span", { className: "tick", text: num(Math.abs(high), 0) }, col);
  }
}

const past = D.backtest.summary.filter((row) => row.variant === "");

function rankingTotals() {
  const result = {};
  for (const row of past) {
    const item = (result[row.ranking] ||= { title: row.title, correct: 0, pairs: 0, hits: 0, seasons: 0 });
    item.correct += row.correct;
    item.pairs += row.pairs;
    item.hits += row.winner_hit ? 1 : 0;
    item.seasons += 1;
  }
  return result;
}

function renderBacktest() {
  const rankings = Object.entries(rankingTotals()).sort((a, b) => b[1].correct - a[1].correct);
  for (const [key, item] of rankings) {
    const row = el("div", { className: "ranking" }, $("rankings"));
    el("strong", { text: item.title }, row);
    const meter = el("div", {
      className: "meter",
      tip: `${num(item.correct, item.correct % 1 ? 1 : 0)} пар из ${item.pairs}, `
        + `победитель угадан в ${item.hits} сезонах из ${item.seasons}`,
    }, row);
    el("span", { className: key === "model" ? "strong" : "", style: { width: `${(100 * item.correct) / item.pairs}%` } }, meter);
    el("output", { value: percent(item.correct / item.pairs) }, row);
  }
  const rows = D.backtest.players
    .filter((p) => p.variant === "")
    .sort((a, b) => b.season.localeCompare(a.season) || a.vote_place - b.vote_place)
    .map((p) => [`${p.season.replace("-", "/")}, ${p.short}`, `${p.vote_place}`, num(p.model), num(p.stats), num(p.honours, 0)]);
  table($("past"), ["Сезон и игрок", "Место в голосовании", "Модель", "Статистика", "Трофеи"], rows);
}

function renderPitches() {
  // 45 метров перед воротами соперника, ворота сверху
  for (const key of KEYS) {
    const shots = D.shots[byKey[key].name];
    const goals = shots.filter((s) => s[3]).length;
    const xg = shots.reduce((sum, s) => sum + s[2], 0);
    const figure = el("figure", {}, $("pitches"));
    const caption = el("figcaption", { text: SHORT[key] }, figure);
    el("small", { text: `Ударов ${shots.length}, голов ${goals}, xG ${num(xg)}` }, caption);
    const field = svg("svg", { viewBox: "-1 -3 70 50", role: "img", "aria-label": `Карта ударов: ${SHORT[key]}` }, figure);
    const line = (tag, attrs) => svg(tag, { class: "pitch-line", ...attrs }, field);
    line("path", { d: "M0 46 V0 H68 V46" });
    line("rect", { x: 30.34, y: -2, width: 7.32, height: 2 });
    line("rect", { x: 13.84, y: 0, width: 40.32, height: 16.5 });
    line("rect", { x: 24.84, y: 0, width: 18.32, height: 5.5 });
    line("path", { d: "M26.69 16.5 A9.15 9.15 0 0 0 41.31 16.5" });
    for (const [x, y, chance, goal, penalty] of [...shots].sort((a, b) => a[3] - b[3])) {
      const dot = svg("circle", {
        class: `shot ${goal ? "goal" : "miss"} ${key}`,
        cx: 68 - y,
        cy: Math.min(105 - x, 45),
        r: 0.55 + 1.6 * Math.sqrt(chance),
      }, field);
      addTip(dot, `${goal ? "Гол" : "Без гола"}${penalty ? ", пенальти" : ""}, xG ${num(chance, 2)}`);
    }
  }
}

function renderMethod() {
  const metric = (code) => D.blocks.find((b) => b.code === code).hint;
  table($("method-blocks"), ["Блок и что в нём", "Вес"],
    D.blocks.map((b) => [`${b.title}: ${metric(b.code)}`, `${D.weights[b.code]}`]));
}

function fillText() {
  const kane = byKey.kane;
  const mbappe = byKey.mbappe;
  const scenario = Object.fromEntries(D.scenarios.map((s) => [s.code, s]));
  const flip = D.flip || [];
  const amount = flip.reduce((sum, move) => sum + move.amount, 0);
  const pairs = rankingTotals().model.pairs;
  const values = {
    votes: `${num(kane.votePoints, 0)} против ${num(mbappe.votePoints, 0)}`,
    pool: D.meta.pool,
    poolMinutes: num(D.meta.poolMinutes, 0),
    matches: num(D.meta.matches, 0),
    firstDate: date(D.meta.firstDate),
    lastDate: date(D.meta.lastDate),
    statsKane: num(scenario.stats.kane),
    statsMbappe: num(scenario.stats.mbappe),
    flipAmount: num(amount, 0),
    flipFrom: flip.map((move) => `«${blockTitle[move.from]}»`).join(" и "),
    flipTo: flip.length ? `«${blockTitle[flip[0].to]}»` : "",
    space: percent(D.space.second_wins),
    spaceOrdered: percent(D.space.second_wins_ordered),
    noiseSamples: num(D.noise.samples, 0),
    noiseSecond: percent(D.noise.second_wins),
    noiseRange: D.noise.gap.low < 0
      ? `${num(-D.noise.gap.low)} в пользу Мбаппе и ${num(D.noise.gap.high)} в пользу Кейна`
      : `${num(D.noise.gap.low)} и ${num(D.noise.gap.high)} в пользу Кейна`,
    pairs,
  };
  for (const node of document.querySelectorAll("[data-fill]")) node.textContent = values[node.dataset.fill];
}

fillText();
buildControls();
update();
renderDots();
renderNumbers();
renderHonours();
renderScenarios();
renderHeat();
renderHistogram();
renderBacktest();
renderPitches();
renderMethod();
