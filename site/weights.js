"use strict";

// Веса, при которых меняется победитель, и запись весов в ссылку. Без страницы, чтобы проверять из tests/test_weights.py.
// gaps - разница баллов по блокам: больше нуля сильнее первый игрок, меньше нуля второй.
(function (root) {
  // буква блока в ссылке: порядок блоков может меняться, а старые ссылки должны открываться
  const LETTERS = {
    Result: "r", Creation: "c", Finishing: "f", Volume: "v", Defence: "d", Possession: "p", Team: "t", FairPlay: "y",
  };
  const MARGIN = 0.11; // такой перевес виден и после округления до десятых

  const sum = (w) => Object.values(w).reduce((a, b) => a + b, 0);
  const toHundred = (w) => Object.fromEntries(Object.entries(w).map(([code, value]) => [code, (100 * value) / sum(w)]));
  const gapWith = (gaps, w) => Object.keys(gaps).reduce((acc, code) => acc + gaps[code] * w[code], 0) / sum(w);

  // Крайний набор в пользу игрока: весь вес у блока, где он сильнее всего (при равенстве поровну).
  // side 1 - первый игрок, -1 - второй. null, если он нигде не сильнее: никакие веса его не выведут вперёд.
  function best(gaps, side) {
    const top = Math.max(...Object.values(gaps).map((gap) => gap * side));
    if (top < MARGIN) return null;
    const codes = Object.keys(gaps).filter((code) => top - gaps[code] * side < 1e-9);
    const weights = Object.fromEntries(Object.keys(gaps).map((code) => [code, codes.includes(code) ? 100 / codes.length : 0]));
    return { weights, codes };
  }

  // Ближайшие к модели веса, при которых впереди отстающий. moves (ballon.analysis.flip_weights
  // и pair.js) приводят ровно к ничьей, поэтому набор чуть сдвигается в его сторону.
  function turn(gaps, model, moves) {
    const start = gapWith(gaps, model);
    if (!moves || !moves.length || !start) return null;
    const far = best(gaps, start > 0 ? -1 : 1);
    if (!far) return null;
    const even = toHundred(model);
    for (const { from, to, amount } of moves) {
      even[from] = Math.max(0, even[from] - amount);
      even[to] += amount;
    }
    const part = Math.min(1, MARGIN / Math.abs(gapWith(gaps, far.weights)));
    return Object.fromEntries(Object.entries(even).map(([code, value]) => [code, value * (1 - part) + far.weights[code] * part]));
  }

  // r20c16.5...: доли в процентах, нулевые блоки не пишутся
  function encode(weights) {
    return Object.entries(toHundred(weights))
      .map(([code, value]) => [LETTERS[code], Number(value.toFixed(2))])
      .filter(([, value]) => value > 0)
      .map(([letter, value]) => letter + value)
      .join("");
  }

  // в ссылке есть вес блока, которого на этой странице больше нет
  const dropped = (text, codes) => !codes.includes("Finishing") && /f\d*[1-9]/.test(text || "");

  // null, если запись испорчена или в ней нет ни одного блока этой страницы
  function decode(text, codes) {
    if (!/^([a-z]\d{1,3}(\.\d{1,2})?)+$/.test(text || "")) return null;
    const values = Object.fromEntries([...text.matchAll(/([a-z])([\d.]+)/g)].map(([, letter, value]) => [letter, Number(value)]));
    // реализацию модель больше не считает: её вес из старой ссылки переходит к голам и передачам
    if (dropped(text, codes)) values.r = (values.r || 0) + values.f;
    const weights = Object.fromEntries(codes.map((code) => [code, values[LETTERS[code]] || 0]));
    return sum(weights) > 0 ? toHundred(weights) : null;
  }

  // ползунки: сумма как у модели, но ни один не длиннее шкалы
  function fit(weights, total, limit) {
    const scale = Math.min(total, (limit * sum(weights)) / Math.max(...Object.values(weights))) / sum(weights);
    return Object.fromEntries(Object.entries(weights).map(([code, value]) => [code, value * scale]));
  }

  Object.assign(root, { WEIGHTS: { LETTERS, best, turn, encode, decode, dropped, fit, gapWith } });
})(typeof window === "undefined" ? module.exports : window);
