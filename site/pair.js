"use strict";

// Расчёт для любой пары нападающих прямо в браузере. Повторяет ballon/model.py
// и ballon/analysis.py; tests/test_pair.py сверяет оба расчёта на паре по умолчанию.
(function (root) {
  const STATS_SAMPLES = 5000;
  const SPACE_SAMPLES = 200000;
  const BODY = { RightFoot: 0, LeftFoot: 1, Header: 2 };

  // одно и то же зерно: при повторном открытии пары числа не меняются
  function random(seed) {
    let a = seed >>> 0;
    return () => {
      a = (a + 0x6d2b79f5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function rates(totals) {
    const per90 = totals.minutes > 0 ? 90 / totals.minutes : 0;
    const goals = totals.goals - totals.pen_goals;
    const shots = Math.max(totals.shots - totals.pens_taken, goals);
    const offences = totals.fouls + 3 * totals.yellow + 9 * totals.red;
    return {
      npga_p90: (goals + totals.assists) * per90,
      xa_p90: totals.xa * per90,
      chances_p90: totals.chances_created * per90,
      conversion: shots > 0 ? (100 * goals) / shots : 0,
      overperformance: goals - totals.npxg,
      shots_p90: shots * per90,
      tackles_int_p90: (totals.tackles + totals.interceptions) * per90,
      recoveries_p90: totals.recoveries * per90,
      discipline_p90: offences * per90,
      block_clear_p90: (totals.blocks + totals.clearances) * per90,
      aerials_won_p90: totals.aerials_won * per90,
      dribbles_p90: totals.dribbles * per90,
      fouled_p90: totals.was_fouled * per90,
      progression_p90: (totals.prog_passes + totals.prog_carries) * per90,
      passes_p90: totals.passes_cmp * per90,
      retention: totals.actions > 0 ? 1 - totals.lost / totals.actions : 0,
    };
  }

  // сколько значений отсортированного пула меньше (или не больше) value
  function below(pool, value, inclusive) {
    let low = 0;
    let high = pool.length;
    while (low < high) {
      const mid = (low + high) >> 1;
      if (pool[mid] < value || (inclusive && pool[mid] === value)) low = mid + 1;
      else high = mid;
    }
    return low;
  }

  const BLOCK_METRICS = {
    Result: ["npga_p90"],
    Creation: ["xa_p90", "chances_p90"],
    Volume: ["shots_p90"],
    Defence: ["tackles_int_p90", "recoveries_p90", "block_clear_p90", "aerials_won_p90"],
    Possession: ["progression_p90", "passes_p90", "retention", "dribbles_p90", "fouled_p90"],
    FairPlay: ["discipline_p90"],
  };

  const LOWER_IS_BETTER = ["discipline_p90"];

  // пополам место в пуле и величина между худшим и лучшим
  function blend(values, value) {
    const left = below(values, value, false);
    const right = below(values, value, true);
    const rank = ((left + right + (right > left ? 1 : 0)) * 50) / values.length;
    const low = values[0];
    const high = values[values.length - 1];
    const size = high > low ? Math.min(100, Math.max(0, (100 * (value - low)) / (high - low))) : 50;
    return (rank + size) / 2;
  }

  // group - пул роли из pool.js, names - порядок метрик в его mean и k
  function statBlocks(group, names, totals) {
    const own = rates(totals);
    const result = {};
    for (const [block, metrics] of Object.entries(BLOCK_METRICS)) {
      let sum = 0;
      let total = 0;
      for (const name of metrics) {
        // поправка на малое время: подмешиваются минуты «среднего игрока»
        const at = names.indexOf(name);
        const share = totals.minutes / (totals.minutes + group.k[at]);
        // значения пула округлены в pool.js, свои округляются так же
        const value = Math.round((share * own[name] + (1 - share) * group.mean[at]) * 1e3) / 1e3;
        // где меньше значит лучше, шкала переворачивается
        const mixed = blend(group.metrics[name], value);
        const weight = group.weights[name] || 1;
        sum += weight * (LOWER_IS_BETTER.includes(name) ? 100 - mixed : mixed);
        total += weight;
      }
      result[block] = blend(group.blocks[block], Math.round((sum / total) * 1e6) / 1e6);
    }
    return result;
  }

  function score(blocks, weights) {
    let total = 0;
    let sum = 0;
    for (const [code, weight] of Object.entries(weights)) {
      total += blocks[code] * weight;
      sum += weight;
    }
    return total / sum;
  }

  function quantile(sorted, q) {
    const at = q * (sorted.length - 1);
    const low = Math.floor(at);
    const high = Math.ceil(at);
    return sorted[low] + (sorted[high] - sorted[low]) * (at - low);
  }

  // options.trophies = false - обычное сравнение: только игра и дисциплина
  function buildPair(base, POOL, ids, chunks, options = {}) {
    const trophies = options.trophies !== false;
    const chosen = ids.map((id) => ({ ...POOL.players.find((p) => p.id === id), ...chunks[id] }));
    // у пары из разных позиций веса усредняются, у одной позиции берутся как есть
    const weights = Object.fromEntries(Object.keys(base.weights).map((code) =>
      [code, (POOL.weights[chosen[0].position][code] + POOL.weights[chosen[1].position][code]) / 2]));
    // доля дисциплины в итоге зависит от роли, у пары из разных ролей она средняя
    let fairplay;
    if (!trophies) {
      delete weights.Team;
      fairplay = (POOL.fairplay[chosen[0].role] + POOL.fairplay[chosen[1].role]) / 2;
      weights.FairPlay = (base.statBlocks.reduce((sum, code) => sum + weights[code], 0) * fairplay) / (100 - fairplay);
    }
    const blockList = base.blocks.filter((b) => trophies || b.code !== "Team");
    const D = { ...base, weights, fairplay, blocks: blockList };
    const codes = D.blocks.map((b) => b.code);
    const counts = POOL.counts;

    const teamScore = (player, variant) => Math.min(100, (100 * player.points[variant]) / POOL.references[variant]);
    const blocksOf = (player, variant, team) => {
      const row = player.blocks[POOL.variants.indexOf(variant)];
      const blocks = Object.fromEntries(POOL.statBlocks.map((code, i) => [code, row[i]]));
      blocks.Team = team === undefined ? teamScore(player, 0) : team;
      return blocks;
    };
    const totalsOf = (player) =>
      Object.fromEntries(["matches", ...counts].map((name, i) => [name, player.totals[i]]));

    const blocks = chosen.map((p) => blocksOf(p, "base"));

    function card(player) {
      // в другом сезоне места в голосовании и короткие имена прошлых номинантов не годятся
      const found = POOL.meta ? null : D.players.find((c) => c.name === player.name);
      const totals = totalsOf(player);
      return {
        id: player.id,
        name: player.name,
        short: found ? found.short : player.short,
        subject: true,
        votePlace: found ? found.votePlace : null,
        votePoints: found ? found.votePoints : null,
        blocks: blocksOf(player, "base"),
        totals,
        rates: rates(totals),
        honours: player.honours.map(([kind, competition, tier, source]) => ({
          kind,
          title: POOL.honourTitles[kind],
          competition: POOL.competitionTitles[competition] || competition,
          points: POOL.honourPoints[kind],
          counted: tier === "main",
          source,
        })),
      };
    }

    const major = (stats, team, fairplay) => {
      const statSum = D.statBlocks.reduce((sum, code) => sum + D.weights[code], 0);
      const weights = Object.fromEntries(D.statBlocks.map((code) => [code, (stats * D.weights[code]) / statSum]));
      return trophies ? { ...weights, Team: team, FairPlay: fairplay } : { ...weights, FairPlay: fairplay };
    };
    const MAJOR = {
      stats: [100, 0, 0], team: [0, 100, 0], fairplay: [0, 0, 100],
      equal: trophies ? [1, 1, 1] : [1, 0, 1],
      no_fairplay: [65, 35, 0], no_team: [80, 0, 20],
    };
    // без трофеев эти варианты не отличаются от основного расчёта или не имеют смысла
    const ABOUT_TROPHIES = ["team_share", "minor", "trophies", "team", "no_fairplay", "no_team"];

    function scenarioBlocks(code) {
      if (POOL.variants.includes(code)) return chosen.map((p) => blocksOf(p, code));
      if (code === "minor") return chosen.map((p) => blocksOf(p, "base", teamScore(p, 1)));
      if (code === "trophies") return chosen.map((p) => blocksOf(p, "base", teamScore(p, 2)));
      if (code === "team_share") {
        const sum = chosen[0].points[0] + chosen[1].points[0];
        return chosen.map((p) => blocksOf(p, "base", sum ? (100 * p.points[0]) / sum : 0));
      }
      return blocks;
    }

    const TITLES = trophies ? {} : { equal: "Игра и дисциплина поровну" };
    const scenarios = D.scenarios.filter((s) => trophies || !ABOUT_TROPHIES.includes(s.code)).map((row) => {
      const { code, group } = row;
      const scenario = TITLES[code] || row.scenario;
      const weights = MAJOR[code] ? major(...MAJOR[code]) : D.weights;
      const [a, b] = scenarioBlocks(code).map((own) => score(own, weights));
      return { code, group, scenario, kane: a, mbappe: b, gap: a - b };
    });

    // разность считается от лидера, чтобы перенос весов искался в пользу отстающего
    const lead = score(blocks[0], D.weights) >= score(blocks[1], D.weights) ? 1 : -1;
    const difference = Object.fromEntries(codes.map((code) => [code, blocks[0][code] - blocks[1][code]]));
    const gapWith = (weights) => score(difference, weights);

    // наименьшее перераспределение весов, при котором впереди второй
    function flipWeights() {
      const sum = codes.reduce((acc, code) => acc + D.weights[code], 0);
      const weights = Object.fromEntries(codes.map((code) => [code, (100 * D.weights[code]) / sum]));
      const own = Object.fromEntries(codes.map((code) => [code, lead * difference[code]]));
      const order = [...codes].sort((a, b) => own[b] - own[a]);
      const target = order[order.length - 1];
      let gap = score(own, weights);
      // переносить нечего, если отстающий нигде не сильнее или отрыва нет
      if (own[target] >= 0 || gap <= 0) return null;
      const moves = [];
      for (const source of order) {
        if (gap <= 1e-9) break;
        const step = (own[source] - own[target]) / 100;
        if (source === target || step <= 0) continue;
        const amount = Math.min(weights[source], gap / step);
        if (amount > 0) {
          moves.push({ from: source, to: target, amount });
          gap -= amount * step;
        }
      }
      return gap <= 1e-9 ? moves : null;
    }

    // доля всех возможных весов, при которых впереди второй
    function weightSpace() {
      const next = random(2026);
      const statIndex = D.statBlocks.map((code) => codes.indexOf(code));
      let wins = 0;
      let ordered = 0;
      let orderedWins = 0;
      const w = new Array(codes.length);
      for (let i = 0; i < SPACE_SAMPLES; i += 1) {
        let sum = 0;
        for (let j = 0; j < codes.length; j += 1) {
          w[j] = -Math.log(1 - next());
          sum += w[j];
        }
        let gap = 0;
        for (let j = 0; j < codes.length; j += 1) gap += w[j] * difference[codes[j]];
        if (gap < 0) wins += 1;
        const stats = statIndex.reduce((acc, j) => acc + w[j], 0) / sum;
        const team = trophies ? w[codes.indexOf("Team")] / sum : 0;
        const fair = w[codes.indexOf("FairPlay")] / sum;
        if (stats >= team && team >= fair) {
          ordered += 1;
          if (gap < 0) orderedWins += 1;
        }
      }
      return {
        samples: SPACE_SAMPLES,
        second_wins: wins / SPACE_SAMPLES,
        ordered_samples: ordered,
        second_wins_ordered: ordered ? orderedWins / ordered : 0,
      };
    }

    // сезон каждого пересобирается из его матчей с повторами
    function bootstrap() {
      const next = random(2026);
      const totals = chosen.map((player, side) => {
        const result = new Float64Array(STATS_SAMPLES);
        const sums = {};
        for (let i = 0; i < STATS_SAMPLES; i += 1) {
          for (const name of counts) sums[name] = 0;
          for (let m = 0; m < player.matches.length; m += 1) {
            const match = player.matches[Math.floor(next() * player.matches.length)];
            for (let c = 0; c < counts.length; c += 1) sums[counts[c]] += match[c];
          }
          const own = statBlocks(POOL.pool[player.role], POOL.metrics, sums);
          if (trophies) own.Team = blocks[side].Team;
          result[i] = score(own, D.weights);
        }
        return result;
      });
      const gaps = totals[0].map((value, i) => value - totals[1][i]).sort();
      const interval = (values) => {
        const sorted = Float64Array.from(values).sort();
        return { low: quantile(sorted, 0.05), median: quantile(sorted, 0.5), high: quantile(sorted, 0.95) };
      };
      const edges = [];
      const end = Math.ceil(gaps[gaps.length - 1]) + 2;
      // чётные границы: ноль попадает на границу, и столбик не делится между игроками
      for (let edge = 2 * Math.floor(gaps[0] / 2); edge < end; edge += 2) edges.push(edge);
      const bins = new Array(edges.length - 1).fill(0);
      for (const gap of gaps) bins[Math.min(bins.length - 1, Math.floor((gap - edges[0]) / 2))] += 1;
      return {
        samples: STATS_SAMPLES,
        second_wins: gaps.filter((gap) => gap < 0).length / STATS_SAMPLES,
        gap: interval(gaps),
        kane: interval(totals[0]),
        mbappe: interval(totals[1]),
        histogram: { edges, counts: bins },
      };
    }

    // веса внутри статистики: голы и передачи и создание меняются, оборона берёт остаток
    function gridStats() {
      const statSum = D.statBlocks.reduce((sum, code) => sum + D.weights[code], 0);
      const rows = [];
      for (let result = 15; result <= 40; result += 2.5) {
        for (let creation = 5; creation <= 30; creation += 2.5) {
          const rest = D.weights.Volume + D.weights.Possession;
          const defence = statSum - result - creation - rest;
          // оборона может выйти не больше чем на 10 выше своего веса
          if (defence < 0 || defence > D.weights.Defence + 10) continue;
          const own = { ...D.weights, Result: result, Creation: creation, Defence: defence };
          const [a, b] = blocks.map((values) => score(values, own));
          rows.push({ result_w: result, creation_w: creation, defence_w: defence, kane: a, mbappe: b, gap: a - b });
        }
      }
      return rows;
    }

    const cards = chosen.map(card);
    const others = (POOL.meta ? [] : D.players)
      .filter((c) => !chosen.some((p) => p.name === c.name))
      .map((c) => ({ ...c, subject: false }));
    const byName = (get) => Object.fromEntries(chosen.map((p) => [p.name, get(p)]));

    return {
      ...D,
      players: [...cards, ...others],
      positions: chosen.map((p) => p.position),
      poolNpga: POOL.shown[chosen[0].position],
      meta: { ...D.meta, ...POOL.meta, pool: POOL.shown[chosen[0].position].length },
      scenarios,
      flip: flipWeights(),
      space: weightSpace(),
      noise: bootstrap(),
      gridStats: gridStats(),
      shots: byName((p) => p.shots.map(([x, y, xg, goal, penalty, body]) => [x, y, xg, goal, penalty, BODY[body] ?? 3])),
      heatmaps: byName((p) => ({
        matches: p.heat ? p.heat.matches : 0,
        of: p.matches.length,
        cells: p.heat ? p.heat.cells : [],
      })),
      profiles: {
        ...(POOL.meta ? {} : D.profiles),
        ...Object.fromEntries(chosen.filter((p) => POOL.meta || !D.profiles[p.name])
          .map((p) => [p.name, { player: p.name, club: p.team, country: p.country }])),
      },
    };
  }

  root.buildPair = buildPair;
})(typeof window === "undefined" ? module.exports : window);
