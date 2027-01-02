"use strict";

// График формы и прогноз на остаток чемпионата. Расчёт отделён от рисования:
// tests/test_form.py проверяет его на прошлом сезоне.
(function (root) {
  // по скольким матчам считается балл формы (ballon.analysis.FORM_MATCHES)
  const WINDOW = 10;
  const BREAK = 3;         // столько пропусков подряд рвут линию
  const MIN_MINUTES = 450; // меньше сыграно в чемпионате - прогноза нет
  // Границы «8 из 10» подобраны на сезоне 2025/26. Вниз шире: лидеры чаще сбавляют и
  // пропускают матчи, чем прибавляют.
  const SPREAD = 1.2;
  const SHORTFALL = 0.25;
  const BENCH = -1;
  const ABSENT = -2;

  const match = ([date, competition, rival, minutes, goals, chances, score, total]) =>
    ({ date, competition, rival, minutes, goals, chances, score, total, played: minutes > 0 });
  // прогноз балла сезона: он остаётся нынешним, а граница подобрана так, чтобы на 2025/26
  // в неё попадали около восьми игроков из десяти
  const SCORE_SPREAD = 50;
  const SCORE_LIMIT = 18;
  const SCORE_MATCHES = 5;   // меньше сыграно - прогноза нет
  // голы и передачи прогнозируются только тем, от кого их ждут
  const SCORERS = ["CF", "W", "AM"];

  // балл формы после каждого матча; отрезки между долгими пропусками
  function trend(rows) {
    const parts = [[]];
    let missed = 0;
    let played = 0;
    for (const game of rows.map(match)) {
      if (!game.played) {
        missed += game.minutes === ABSENT ? 1 : 0;
        continue;
      }
      if (missed >= BREAK && parts[parts.length - 1].length) parts.push([]);
      missed = 0;
      played += 1;
      // early - балл пока собран меньше чем из десяти матчей
      if (game.score !== null && game.score !== undefined) parts[parts.length - 1].push({ ...game, value: game.score, early: played < WINDOW });
    }
    return parts.filter((part) => part.length);
  }

  // сколько последних матчей клуба подряд игрока нет в заявке; одиночный пропуск ничего не значит
  function absence(rows) {
    const games = rows.map(match);
    let count = 0;
    while (count < games.length && games[games.length - 1 - count].minutes === ABSENT) count += 1;
    if (count < 2) return null;
    const last = games.filter((g) => g.played).pop();
    return { count, last: last ? last.date : null };
  }

  // причина нынешнего пропуска, если она записана; старые записи к новому пропуску не подходят
  const reasonNow = (own) => {
    const gone = absence(own.form);
    return gone && own.reasons.find((r) => r.last_played === gone.last);
  };

  // Темп берётся по моментам, а не по голам: он точнее предсказывает остаток сезона.
  // Матчи без заявки в темп не входят, иначе прошлая травма занижала бы прогноз.
  // away - какую часть оставшегося времени игрок ещё пропустит, если срок возвращения известен.
  function project(rows, rounds, away = 0) {
    const league = rows.map(match).filter((g) => g.competition in rounds);
    if (!league.length) return null;
    const competition = league[league.length - 1].competition;
    const games = league.filter((g) => g.competition === competition);
    const minutes = games.reduce((sum, g) => sum + Math.max(g.minutes, 0), 0);
    const left = Math.max(0, rounds[competition] - games.length);
    const done = league.reduce((sum, g) => sum + g.goals, 0);
    if (minutes < MIN_MINUTES || !left) return { done, left, more: null };
    const listed = games.filter((g) => g.minutes !== ABSENT).length;
    const more = (games.reduce((sum, g) => sum + g.chances, 0) / listed) * left * (1 - away);
    if (!more) return { done, left, more, low: 0, high: 0 }; // до конца сезона не сыграет
    const spread = SPREAD * Math.sqrt(more + 0.5);
    return { done, left, more, low: Math.max(0, more - spread - SHORTFALL * more), high: more + spread };
  }

  // part - доля сезона, которая уже прошла; out - до конца сезона игрок не сыграет
  function outlook(rows, part, out = false) {
    const games = rows.map(match).filter((g) => g.total !== null && g.total !== undefined);
    if (games.length < SCORE_MATCHES) return null;
    const score = games[games.length - 1].total;
    const width = out ? 0 : Math.min(SCORE_LIMIT, SCORE_SPREAD * Math.sqrt(Math.max(0, 1 - part) / games.length));
    return { score, low: Math.max(0, score - width), high: Math.min(100, score + width), games };
  }

  root.Form = { outlook, trend, SCORERS, WINDOW, absence, reasonNow, project, match, BENCH, ABSENT };
  if (typeof module !== "undefined") {
    module.exports = root.Form;
    return;
  }

  root.renderForm = function () {
    const narrow = window.matchMedia("(max-width: 40rem)").matches;
    const W = narrow ? 360 : 900;
    const LEFT = 34;
    const RIGHT = narrow ? 12 : 16;
    const PLOT = narrow ? 210 : 260;
    const rows = Object.fromEntries(KEYS.map((key) => [key, window.CHUNKS[byKey[key].id].form]));
    const day = (iso) => Date.parse(`${iso}T00:00:00Z`) / 864e5;
    const dates = KEYS.flatMap((key) => rows[key].map((row) => row[0])).sort();
    const first = day(dates[0]) - 3;
    const shortDate = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString(LOCALE, { day: "numeric", month: "short" });

    // каркас графика: сетка, месяцы; zone - место справа от дат под прогноз на конец сезона
    function frame(box, { max, step, until, extra = 0, label, digits, zone = 0 }) {
      const x = (d) => LEFT + ((d - first) / (until - first)) * (W - LEFT - RIGHT - zone);
      const y = (v) => 10 + (1 - v / max) * (PLOT - 10);
      const chart = svg("svg", { viewBox: `0 0 ${W} ${PLOT + 26 + extra}`, role: "img", "aria-label": label }, box);
      for (let v = 0; v <= max + 1e-9; v += step) {
        svg("line", { class: v ? "grid" : "base", x1: LEFT, x2: W - RIGHT, y1: y(v), y2: y(v) }, chart);
        svg("text", { x: LEFT - 7, y: y(v) + 4, "text-anchor": "end", text: num(v, digits) }, chart);
      }
      const month = new Date(first * 864e5);
      month.setUTCDate(1);
      let odd = 0;
      for (;;) {
        month.setUTCMonth(month.getUTCMonth() + 1);
        const at = month.getTime() / 864e5;
        if (at > until - 6) break;
        odd += 1;
        if (narrow && odd % 2 === 0) continue;
        svg("text", { x: x(at), y: PLOT + 20, text: month.toLocaleDateString(LOCALE, { month: "short", timeZone: "UTC" }) }, chart);
      }
      return { chart, x, y };
    }
    const path = (points) => points.map(([px, py], i) => `${i ? "L" : "M"}${px.toFixed(1)} ${py.toFixed(1)}`).join("");

    // подсказка по ближайшей дате: что было у каждого из двоих
    function hover({ chart, x }, points, describe, strip = [], zone = null) {
      const line = svg("line", { class: "cross", y1: 10, y2: PLOT, visibility: "hidden" }, chart);
      const marks = Object.fromEntries(KEYS.map((key) => [key, svg("circle", { class: key, r: 4.5, visibility: "hidden" }, chart)]));
      const hide = () => [line, ...Object.values(marks)].forEach((node) => node.setAttribute("visibility", "hidden"));
      addTip(chart, (event) => {
        const { x: at, y: height } = new DOMPoint(event.clientX, event.clientY).matrixTransform(chart.getScreenCTM().inverse());
        if (strip.length && height > PLOT + 34) { // под графиком: один конкретный матч
          hide();
          const rest = strip.filter((m) => height > m.top - 20 && height <= m.top + 30);
          const one = rest.length && rest.reduce((best, m) => (Math.abs(m.x - at) < Math.abs(best.x - at) ? m : best));
          return one && Math.abs(one.x - at) < 14 ? one.text : null;
        }
        if (zone && at > zone.from && height <= PLOT + 34) { // прогноз на конец сезона
          hide();
          return zone.text;
        }
        const all = KEYS.flatMap((key) => points[key]);
        if (!all.length || at < LEFT - 8) { hide(); return null; }
        const near = all.reduce((best, p) => (Math.abs(p.x - at) < Math.abs(best.x - at) ? p : best));
        if (Math.abs(near.x - at) > 40) { hide(); return null; }
        line.setAttribute("x1", near.x);
        line.setAttribute("x2", near.x);
        line.setAttribute("visibility", "visible");
        return KEYS.map((key) => {
          // у второго игрока берётся его последний матч к этому дню
          const own = points[key].filter((p) => p.x <= near.x + 0.01).pop();
          marks[key].setAttribute("visibility", own ? "visible" : "hidden");
          if (!own) return null;
          marks[key].setAttribute("cx", own.x);
          marks[key].setAttribute("cy", own.y);
          return `${SHORT[key]}: ${describe(own)}`;
        }).filter(Boolean).join("\n");
      });
      chart.addEventListener("pointerleave", hide);
    }

    // матчи клуба под графиком: столбик на матч, высота - минуты; пропуски отмечены значками
    function drawMatches({ chart, x }, key, top, strip) {
      const HEIGHT = 22;
      const games = rows[key].map(match);
      const at = games.map((g) => x(day(g.date)));
      const gap = Math.min(...at.slice(1).map((v, i) => v - at[i]).filter((v) => v > 0), 12);
      const wide = Math.max(2, Math.min(8, gap * 0.7));
      const arm = Math.max(2, Math.min(4, gap * 0.4));
      const floor = top + HEIGHT;
      const count = { played: 0, bench: 0, absent: 0, hurt: 0 };
      let last = null;
      svg("line", { class: "grid", x1: LEFT, x2: W - RIGHT, y1: floor, y2: floor }, chart);
      games.forEach((game, i) => {
        if (game.played) last = game.date;
        const hurt = window.CHUNKS[byKey[key].id].reasons.some((r) => r.kind === "injury" && r.last_played === last);
        const state = game.played ? "played" : game.minutes === BENCH ? "bench" : hurt ? "hurt" : "absent";
        count[state] += 1;
        const mid = floor - 6;
        if (state === "played") {
          const tall = Math.max(3, (Math.min(game.minutes, 90) / 90) * HEIGHT);
          svg("rect", { class: `${key} played`, x: at[i] - wide / 2, y: floor - tall, width: wide, height: tall }, chart);
        } else if (state === "bench") {
          svg("circle", { class: `${key} bench`, cx: at[i], cy: mid, r: arm }, chart);
        } else {
          svg("path", { class: state, d: state === "hurt"
            ? `M${at[i] - arm} ${mid}h${2 * arm}M${at[i]} ${mid - arm}v${2 * arm}`
            : `M${at[i] - arm} ${mid - arm}l${2 * arm} ${2 * arm}m0 ${-2 * arm}l${-2 * arm} ${2 * arm}` }, chart);
        }
        const what = {
          played: L(`${game.minutes} мин${did(game)}`, `${game.minutes} min${did(game)}`),
          bench: L("весь матч в запасе", "unused substitute"),
          absent: L("не в заявке", "not in the squad"),
          hurt: L("пропустил из-за травмы", "missed through injury"),
        }[state];
        strip.push({ x: at[i], top, text: `${SHORT[key]}\n${shortDate(game.date)}, ${tr(game.rival)}: ${what}` });
      });
      if (count.hurt) $("form-hurt").hidden = false;
      const label = svg("text", { x: LEFT, y: top - 7 }, chart);
      svg("tspan", { class: "who", text: SHORT[key] }, label);
      svg("tspan", { text: [
        L(`: играл в ${count.played} из ${games.length}`, `: played ${count.played} of ${games.length}`),
        count.bench && L(`запас ${count.bench}`, `bench ${count.bench}`),
        count.absent && L(`не в заявке ${count.absent}`, `not in squad ${count.absent}`),
        count.hurt && L(`травма ${count.hurt}`, `injured ${count.hurt}`),
      ].filter(Boolean).join(", ") }, label);
    }

    const roles = KEYS.map((key) => player(byKey[key].name).role);
    // в подсказке голы и передачи называются, только когда они были
    const did = (g) => (g.goals ? L(`, голы и передачи ${g.goals}`, `, goals and assists ${g.goals}`) : "");

    function drawForm() {
      const parts = Object.fromEntries(KEYS.map((key) => [key, trend(rows[key])]));
      const now = Object.fromEntries(KEYS.map((key) => [key, (parts[key].flat().pop() || {}).value]));
      const known = KEYS.every((key) => now[key] !== undefined);
      const [a, b] = KEYS.map((key) => now[key]);
      const better = a >= b ? 0 : 1;
      const full = KEYS.every((key) => parts[key].flat().some((p) => !p.early));
      const over = full ? L("По последним десяти матчам", "Over the last ten matches")
        : L("По сыгранным матчам", "Over the matches played so far");
      const claim = !known
        ? L("Кто-то из двоих ещё не играл, сравнивать форму не с чем", "One of the two has not played yet, there is no form to compare")
        : num(a) === num(b)
          ? L(`${over} оба идут вровень`, `${over} they are level`)
          : L(`${over} в своей роли ярче ${SHORT[KEYS[better]]}: ${num([a, b][better])} против ${num([a, b][1 - better])}`,
            `${over}, ${SHORT[KEYS[better]]} stands out more in his role, ${num([a, b][better])} to ${num([a, b][1 - better])}`);
      const ahead = outlooks();
      $("form-claim").textContent = ahead && ahead.verdict ? `${claim}. ${ahead.verdict}` : claim;
      $("form-outlook").hidden = !ahead;
      if (ahead) $("form-outlook").textContent = ahead.text;

      const end = day(dates[dates.length - 1]) + 4;
      const zone = ahead && ahead.ready.length ? (narrow ? 76 : 128) : 0;
      const area = frame($("form-chart"), {
        max: 100, step: 20, until: end, extra: 124, digits: 0, zone,
        label: KEYS.map((key) => `${SHORT[key]}: ${now[key] === undefined ? "–" : num(now[key])}`).join(", "),
      });
      if (zone) drawZone(area, ahead, zone);
      const points = {};
      const strip = [];
      svg("text", { class: "who", x: LEFT, y: PLOT + 44, text: narrow
        ? L("Матчи клуба: чем выше, тем больше минут", "Club matches: taller means more minutes")
        : L("Матчи клуба: по столбику на матч, чем выше, тем больше минут на поле", "Club matches: one bar per match, taller means more minutes played") }, area.chart);
      KEYS.forEach((key, side) => {
        points[key] = parts[key].flat().map((p) => ({ ...p, x: area.x(day(p.date)), y: area.y(p.value) }));
        for (const part of parts[key]) {
          // пунктир, пока матчей меньше десяти; сплошная линия начинается с последней пунктирной точки
          const first = part.findIndex((p) => !p.early);
          const solid = first < 0 ? part.length : first;
          for (const [points, dash] of [[part.slice(0, solid + 1), true], [part.slice(solid), false]]) {
            if (points.length < 2 || (dash && !solid)) continue;
            const line = svg("path", { class: `line ${key}`, d: path(points.map((p) => [area.x(day(p.date)), area.y(p.value)])) }, area.chart);
            if (dash) line.style.strokeDasharray = "2 5";
          }
          // отрезок из одного матча линией не виден
          if (part.length === 1) svg("circle", { class: key, r: 3, cx: area.x(day(part[0].date)), cy: area.y(part[0].value) }, area.chart);
        }
        drawMatches(area, key, PLOT + 72 + side * 50, strip);
      });
      hover(area, points, (p) => L(
        `балл ${num(p.value)}\n${shortDate(p.date)}, ${tr(p.rival)}: ${p.minutes} мин${did(p)}`,
        `score ${num(p.value)}\n${shortDate(p.date)}, ${tr(p.rival)}: ${p.minutes} min${did(p)}`), strip,
        zone ? { from: W - RIGHT - zone, text: ahead.tip } : null);

      const guard = KEYS.some((key) => ["CB", "FB"].includes(player(byKey[key].name).position));
      const notes = [
        guard && L("Позиционную игру защитников модель не видит.", "The model does not see a defender's positional play."),
      ].filter(Boolean).map((note) => ` ${note}`).join("");
      $("form-source").textContent = L(
        `Источник: PitchAPI, матчи клубов в чемпионатах и еврокубках. Причины пропусков собраны вручную по новостям и есть не у всех. Где причины нет, «не в заявке» может значить травму, дисквалификацию или решение тренера.${notes}`,
        `Source: PitchAPI, club matches in the leagues and European cups. Reasons for absences are collected by hand from the news and are not known for everyone. Without one, “not in the squad” may mean an injury, a suspension or the coach's choice.${notes}`);
    }

    // голы и передачи - одной строкой под графиком, только для атакующих пар
    function goalsLine(rounds, part) {
      if (!roles.every((role) => SCORERS.includes(role))) return "";
      const plan = KEYS.map((key) => [key, project(rows[key], rounds, part[key])]);
      if (plan.some(([, p]) => !p || p.more === null)) return "";
      const text = plan.map(([key, p]) => {
        const full = `${SHORT[key]} ${num(p.done + p.more, 0)}`;
        if (!p.high) return full;
        return L(`${full} (от ${num(p.done + p.low, 0)} до ${num(p.done + p.high, 0)})`,
          `${full} (${num(p.done + p.low, 0)} to ${num(p.done + p.high, 0)})`);
      }).join(", ");
      return L(`Голы и передачи в чемпионате при нынешнем темпе: ${text}.`, `League goals and assists at this pace: ${text}.`);
    }

    // прогноз балла сезона на его конец, только пока сезон идёт
    function outlooks() {
      if (!D.meta.live) return null;
      const today = day(D.meta.lastDate);
      const end = day(D.meta.end);
      const elapsed = Math.min(1, Math.max(0, (today - first) / (end - first)));
      // день возвращения по новостям; без него считается, что игрок вернётся сразу
      const back = Object.fromEntries(KEYS.map((key) => {
        const reason = reasonNow(window.CHUNKS[byKey[key].id]);
        return [key, reason && reason.until ? Math.max(today, day(reason.until)) : today];
      }));
      const plan = Object.fromEntries(KEYS.map((key) => [key, outlook(rows[key], elapsed, back[key] > end)]));
      const ready = KEYS.filter((key) => plan[key]);
      const range = (key) => L(
        `${SHORT[key]} ${num(plan[key].score)} (от ${num(plan[key].low, 0)} до ${num(plan[key].high, 0)})`,
        `${SHORT[key]} ${num(plan[key].score)} (${num(plan[key].low, 0)} to ${num(plan[key].high, 0)})`);
      let verdict = "";
      if (ready.length === 2) {
        const [top, bottom] = [...KEYS].sort((a, b) => plan[b].score - plan[a].score);
        verdict = plan[top].low > plan[bottom].high
          ? L(`Сезон выше, скорее всего, закончит ${SHORT[top]}`, `${SHORT[top]} will most likely finish the season higher`)
          : L("Кто закончит сезон выше, пока не ясно", "Too early to say who finishes the season higher");
      }
      const numbers = ready.map(range).join(", ");
      const text = [
        ready.length ? L(
          `Справа от графика прогноз балла за весь сезон: ${numbers}. Он считается по всем матчам сезона, а линия формы только по десяти последним, поэтому числа разные. В диапазон на 2025/26 попадали около 8 игроков из 10.`,
          `To the right of the chart is the projected score for the whole season: ${numbers}. It counts every match of the season, the form line only the last ten, so the numbers differ. On 2025/26 the range held about 8 players out of 10.`) : "",
        goalsLine(D.meta.rounds, Object.fromEntries(KEYS.map((key) => [key, Math.min(1, (back[key] - today) / (end - today))]))),
        ready.length < 2 ? L(`Мало матчей для прогноза: ${KEYS.filter((key) => !plan[key]).map((key) => SHORT[key]).join(", ")}.`,
          `Too few matches for a projection: ${KEYS.filter((key) => !plan[key]).map((key) => SHORT[key]).join(", ")}.`) : "",
      ].filter(Boolean).join(" ");
      const tip = `${L("Прогноз на конец сезона", "Season-end projection")}\n${ready.map(range).join("\n")}`;
      return { plan, ready, verdict, text, tip };
    }

    // зона справа: у каждого точка прогноза и вертикальный диапазон, линия формы туда не тянется
    function drawZone({ chart, y }, { plan }, zone) {
      const from = W - RIGHT - zone;
      svg("line", { class: "cross", x1: from + 8, x2: from + 8, y1: 10, y2: PLOT }, chart);
      svg("text", { x: from + 8 + (zone - 8) / 2, y: PLOT + 20, "text-anchor": "middle",
        text: narrow ? L("итог", "finish") : L("конец сезона", "season end") }, chart);
      KEYS.forEach((key, side) => {
        if (!plan[key]) return;
        const { score, low, high } = plan[key];
        const at = from + 8 + ((zone - 8) * (side ? 3 : 1)) / 4;
        svg("line", { class: `${key} range`, x1: at, x2: at, y1: y(high), y2: y(low) }, chart);
        svg("circle", { class: key, r: 5, cx: at, cy: y(score) }, chart);
        svg("text", { class: "who", x: at, y: Math.max(12, y(high) - 7), "text-anchor": "middle", text: num(score, 0) }, chart);
      });
    }

    drawForm();
  };
})(typeof window === "undefined" ? globalThis : window);
