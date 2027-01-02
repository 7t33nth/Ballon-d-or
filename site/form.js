"use strict";

// График формы и прогноз на остаток чемпионата. Расчёт отделён от рисования:
// tests/test_form.py проверяет его на прошлом сезоне.
(function (root) {
  const WINDOW = 5;        // матчей в скользящем среднем
  const BREAK = 3;         // столько пропусков подряд рвут линию
  const MIN_MINUTES = 450; // меньше сыграно в чемпионате - прогноза нет
  // Границы «8 из 10» подобраны на сезоне 2025/26. Вниз шире: лидеры чаще сбавляют и
  // пропускают матчи, чем прибавляют.
  const SPREAD = 1.2;
  const SHORTFALL = 0.25;
  // то же для оборонительных действий защитников: разброс между игроками у них больше
  const GUARD_SPREAD = 2.4;
  const GUARD_SHORTFALL = 0.4;
  const BENCH = -1;
  const ABSENT = -2;

  const match = ([date, competition, rival, minutes, goals, chances, defence]) =>
    ({ date, competition, rival, minutes, goals, chances, defence, played: minutes > 0 });

  // скользящее среднее по сыгранным матчам; отрезки между долгими пропусками
  // field - что усредняется: моменты (chances) или оборонительные действия (defence)
  function rolling(rows, field = "chances") {
    const parts = [[]];
    const last = [];
    let missed = 0;
    for (const game of rows.map(match)) {
      if (!game.played) {
        missed += game.minutes === ABSENT ? 1 : 0;
        continue;
      }
      if (missed >= BREAK && parts[parts.length - 1].length) parts.push([]);
      missed = 0;
      last.push(game);
      if (last.length > WINDOW) last.shift();
      if (last.length < WINDOW) continue;
      const minutes = last.reduce((sum, g) => sum + g.minutes, 0);
      parts[parts.length - 1].push({ ...game, value: (90 * last.reduce((sum, g) => sum + g[field], 0)) / minutes });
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
  // field - что прогнозируется: голы и передачи или оборонительные действия (defence)
  function project(rows, rounds, away = 0, field = "goals") {
    const pace = field === "defence" ? "defence" : "chances";
    const [wide, short] = field === "defence" ? [GUARD_SPREAD, GUARD_SHORTFALL] : [SPREAD, SHORTFALL];
    const league = rows.map(match).filter((g) => g.competition in rounds);
    if (!league.length) return null;
    const competition = league[league.length - 1].competition;
    const games = league.filter((g) => g.competition === competition);
    const minutes = games.reduce((sum, g) => sum + Math.max(g.minutes, 0), 0);
    const left = Math.max(0, rounds[competition] - games.length);
    const done = league.reduce((sum, g) => sum + g[field], 0);
    if (minutes < MIN_MINUTES || !left) return { done, left, more: null };
    const listed = games.filter((g) => g.minutes !== ABSENT).length;
    const more = (games.reduce((sum, g) => sum + g[pace], 0) / listed) * left * (1 - away);
    if (!more) return { done, left, more, low: 0, high: 0 }; // до конца сезона не сыграет
    const spread = wide * Math.sqrt(more + 0.5);
    return { done, left, more, low: Math.max(0, more - spread - short * more), high: more + spread };
  }

  root.Form = { rolling, absence, reasonNow, project, match, BENCH, ABSENT };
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

    // общий каркас двух графиков: сетка, месяцы, перекрестие с подсказкой
    function frame(box, { max, step, until, extra = 0, label, digits }) {
      const x = (d) => LEFT + ((d - first) / (until - first)) * (W - LEFT - RIGHT);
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
    function hover({ chart, x }, points, describe, strip = []) {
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
          played: L(`${game.minutes} мин, ${did(game)}`, `${game.minutes} min, ${did(game)}`),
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

    // у двух защитников атака почти ничего не говорит: вместо неё объём обороны
    const roles = KEYS.map((key) => player(byKey[key].name).position);
    const guards = roles.every((position) => position === "CB" || position === "FB");
    const field = guards ? "defence" : "chances";
    const digits = guards ? 1 : 2;
    const did = (g) => (guards
      ? L(`отборы, перехваты и блоки ${g.defence}`, `tackles, interceptions and blocks ${g.defence}`)
      : L(`голы и передачи ${g.goals}`, `goals and assists ${g.goals}`));

    function drawForm() {
      const parts = Object.fromEntries(KEYS.map((key) => [key, rolling(rows[key], field)]));
      const values = KEYS.flatMap((key) => parts[key].flat().map((p) => p.value));
      const top = Math.max(0, ...values);
      const step = guards ? (top > 12 ? 4 : top > 6 ? 2 : 1) : (top > 1.5 ? 0.5 : 0.25);
      const max = guards ? Math.max(1, Math.ceil(top / step)) * step : Math.max(0.5, Math.ceil(top * 4) / 4);
      const now = Object.fromEntries(KEYS.map((key) => [key, (parts[key].flat().pop() || {}).value]));
      const known = KEYS.every((key) => now[key] !== undefined);
      const [a, b] = KEYS.map((key) => now[key]);
      const better = a >= b ? 0 : 1;
      $("form-claim").textContent = !known
        ? L("Кто-то из двоих сыграл меньше пяти матчей, сравнивать форму рано", "One of the two has played fewer than five matches, too early to compare form")
        : num(a, digits) === num(b, digits)
          ? L("В последних пяти матчах оба идут вровень", "Level over their last five matches")
          : guards
            ? L(`В последних пяти матчах оборонительной работы больше у ${SHORT[KEYS[better]]}: ${num([a, b][better], 1)} против ${num([a, b][1 - better], 1)}`,
              `${SHORT[KEYS[better]]} did more defending over the last five matches, ${num([a, b][better], 1)} to ${num([a, b][1 - better], 1)}`)
            : L(`В своих последних пяти матчах острее ${SHORT[KEYS[better]]}: ${num([a, b][better], 2)} против ${num([a, b][1 - better], 2)}`,
              `${SHORT[KEYS[better]]} is sharper over the last five matches, ${num([a, b][better], 2)} to ${num([a, b][1 - better], 2)}`);
      if (guards) {
        $("form-unit").textContent = L(
          "Отборы, перехваты и блоки за 90 минут, в среднем за пять последних матчей. Линия рвётся там, где он пропустил три матча подряд и больше.",
          "Tackles, interceptions and blocks per 90 minutes, averaged over his last five matches. The line breaks where he missed three matches or more in a row.");
      }

      const end = day(dates[dates.length - 1]) + 4;
      const area = frame($("form-chart"), {
        max, step, until: end, extra: 124, digits: guards ? 0 : 2,
        label: KEYS.map((key) => `${SHORT[key]}: ${now[key] === undefined ? "–" : num(now[key], digits)}`).join(", "),
      });
      const points = {};
      const strip = [];
      svg("text", { class: "who", x: LEFT, y: PLOT + 44, text: narrow
        ? L("Матчи клуба: чем выше, тем больше минут", "Club matches: taller means more minutes")
        : L("Матчи клуба: по столбику на матч, чем выше, тем больше минут на поле", "Club matches: one bar per match, taller means more minutes played") }, area.chart);
      KEYS.forEach((key, side) => {
        points[key] = parts[key].flat().map((p) => ({ ...p, x: area.x(day(p.date)), y: area.y(p.value) }));
        for (const part of parts[key]) {
          svg("path", { class: `line ${key}`, d: path(part.map((p) => [area.x(day(p.date)), area.y(p.value)])) }, area.chart);
          // отрезок из одного матча линией не виден
          if (part.length === 1) svg("circle", { class: key, r: 3, cx: area.x(day(part[0].date)), cy: area.y(part[0].value) }, area.chart);
        }
        drawMatches(area, key, PLOT + 72 + side * 50, strip);
      });
      hover(area, points, (p) => L(
        `${num(p.value, digits)} за 90 минут\n${shortDate(p.date)}, ${tr(p.rival)}: ${p.minutes} мин, ${did(p)}`,
        `${num(p.value, digits)} per 90\n${shortDate(p.date)}, ${tr(p.rival)}: ${p.minutes} min, ${did(p)}`), strip);

      const back = roles.some((position) => position === "CB" || position === "FB");
      const caveat = guards
        ? L(" Это только объём: он зависит от соперника и от того, сколько мяч у команды, и качества обороны не показывает.",
          " This is volume only: it depends on the opponent and on how much of the ball the team has, and says nothing about the quality of defending.")
        : back ? L(" Для защитников график говорит мало: оборона в него не входит.", " It says little about defenders: defending is not included.") : "";
      $("form-source").textContent = L(
        `Источник: PitchAPI, матчи клубов в чемпионатах и еврокубках. Причины пропусков собраны вручную по новостям и есть не у всех. Где причины нет, «не в заявке» может значить травму, дисквалификацию или решение тренера.${caveat}`,
        `Source: PitchAPI, club matches in the leagues and European cups. Reasons for absences are collected by hand from the news and are not known for everyone. Without one, “not in the squad” may mean an injury, a suspension or the coach's choice.${caveat}`);
    }

    function drawPace() {
      if (!D.meta.live) return;
      const rounds = D.meta.rounds;
      const today = day(D.meta.lastDate);
      const end = day(D.meta.end);
      // день возвращения по новостям; без него считается, что игрок вернётся сразу
      const back = Object.fromEntries(KEYS.map((key) => {
        const reason = reasonNow(window.CHUNKS[byKey[key].id]);
        return [key, reason && reason.until ? Math.min(end, Math.max(today, day(reason.until))) : today];
      }));
      const plan = Object.fromEntries(KEYS.map((key) => [key, project(rows[key], rounds, (back[key] - today) / (end - today), guards ? "defence" : "goals")]));
      if (KEYS.some((key) => !plan[key])) return;
      $("pace").hidden = false;
      const full = (key) => plan[key].done + plan[key].more;
      const range = (key) => (!plan[key].high ? `${SHORT[key]} ${num(full(key), 0)}` : L(
        `${SHORT[key]} ${num(full(key), 0)} (от ${num(plan[key].done + plan[key].low, 0)} до ${num(plan[key].done + plan[key].high, 0)})`,
        `${SHORT[key]} ${num(full(key), 0)} (${num(plan[key].done + plan[key].low, 0)} to ${num(plan[key].done + plan[key].high, 0)})`));
      const ready = KEYS.filter((key) => plan[key].more !== null);
      const what = guards ? L(" отборов, перехватов и блоков", " for tackles, interceptions and blocks") : "";
      $("pace-claim").textContent = ready.length
        ? L(`Если темп сохранится, к концу чемпионата${what}: ${ready.map(range).join(", ")}`, `At this pace, by the end of the league season${what}: ${ready.map(range).join(", ")}`)
        : L("Для прогноза пока мало минут в чемпионате", "Not enough league minutes for a projection yet");
      $("pace-unit").textContent = guards ? L(
        "Отборы, перехваты и блоки в чемпионате с начала сезона. Пунктир продолжает нынешний темп, пропущенные матчи темп не снижают. В закрашенную область попадали не меньше 8 защитников из 10.",
        "League tackles, interceptions and blocks since the start of the season. The dashed line continues the current pace; missed matches do not lower it. The shaded area held at least 8 defenders out of 10.")
        : L(
        "Голы и передачи в чемпионате с начала сезона. Пунктир продолжает нынешний темп по созданным моментам, пропущенные матчи темп не снижают. В закрашенную область попадали не меньше 8 игроков из 10.",
        "League goals and assists since the start of the season. The dashed line continues the current pace by chances created; missed matches do not lower it. The shaded area held at least 8 players out of 10.");
      const short = KEYS.filter((key) => plan[key].more === null);
      const out = KEYS.filter((key) => absence(rows[key]));
      $("pace-source").textContent = [
        L(`Границы подобраны на сезоне 2025/26: прогноз из его середины сравнён с тем, что вышло к концу. ${guards ? "Защитники" : "Лидеры"} чаще не дотягивали до прогноза, поэтому вниз область шире. Пунктир считает, что игрок остаётся в заявке.`,
          `The range was fitted on 2025/26: projections made mid-season against the final totals. ${guards ? "Defenders" : "Leaders"} fell short more often, so the area is wider below. The dashed line assumes the player stays in the squad.`),
        ...out.map((key) => (back[key] > today
          ? L(`Пока ${SHORT[key]} не вернётся, его линия не растёт; срок взят из новостей.`, `${SHORT[key]}'s line stays flat until the expected return, which comes from the news.`)
          : L(`${SHORT[key]} сейчас пропускает матчи: если пауза затянется, выйдет меньше.`, `${SHORT[key]} is missing matches now: the longer that lasts, the lower the total.`))),
        short.length && ready.length ? L(`Мало минут для прогноза: ${short.map((key) => SHORT[key]).join(", ")}.`,
          `Too few minutes for a projection: ${short.map((key) => SHORT[key]).join(", ")}.`) : "",
      ].filter(Boolean).join(" ");

      const top = Math.max(...KEYS.map((key) => plan[key].done + (plan[key].high || 0)), 4);
      const step = top > 200 ? 50 : top > 100 ? 25 : top > 40 ? 10 : top > 16 ? 5 : top > 8 ? 2 : 1;
      const area = frame($("pace-chart"), {
        max: Math.ceil(top / step) * step, step, until: end, digits: 0, label: $("pace-claim").textContent,
      });
      const points = {};
      for (const key of KEYS) {
        let sum = 0;
        points[key] = rows[key].map(match).filter((g) => g.competition in rounds && g.played)
          .map((g) => { sum += guards ? g.defence : g.goals; return { ...g, sum, x: area.x(day(g.date)), y: area.y(sum) }; });
        const { done, more, low, high } = plan[key];
        const now = [area.x(today), area.y(done)];
        const from = [area.x(back[key]), area.y(done)];
        if (more !== null) {
          const to = area.x(end);
          svg("path", { class: `band ${key}`, d: `${path([from, [to, area.y(done + high)], [to, area.y(done + low)]])}Z` }, area.chart);
          svg("path", { class: `line dashed ${key}`, d: path([now, from, [to, area.y(done + more)]]) }, area.chart);
        }
        // счёт растёт ступеньками: гол не размазан между матчами
        const steps = [[area.x(first), area.y(0)]];
        for (const p of points[key]) steps.push([p.x, steps[steps.length - 1][1]], [p.x, p.y]);
        svg("path", { class: `line ${key}`, d: path([...steps, now]) }, area.chart);
      }
      hover(area, points, (p) => L(
        `${p.sum} к ${shortDate(p.date)}\n${tr(p.rival)}: ${p.minutes} мин, ${did(p)}`,
        `${p.sum} by ${shortDate(p.date)}\n${tr(p.rival)}: ${p.minutes} min, ${did(p)}`));
    }

    drawForm();
    drawPace();
  };
})(typeof window === "undefined" ? globalThis : window);
