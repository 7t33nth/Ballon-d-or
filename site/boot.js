"use strict";

// Матчи, удары и касания лежат порциями в players/. Для выбранной пары
// подгружаются только нужные файлы, потом запускается сама страница.
(function () {
  window.CHUNKS = {};
  const load = (src) => new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = src;
    script.onload = resolve;
    script.onerror = reject;
    document.body.append(script);
  });
  // обычное сравнение начинается с этой пары
  window.DEFAULT_PAIR = ["Erling Haaland", "Mohamed Salah"];
  const params = new URLSearchParams(window.location.search);
  let ids = [params.get("a"), params.get("b")];
  let season = params.get("season");
  // в предпросмотре страница открыта в рамке, где адрес не меняется: выбор помнится во вкладке
  if (window.self !== window.top) {
    try {
      ids = JSON.parse(sessionStorage.getItem("pair")) || ids;
      season = sessionStorage.getItem("season") || season;
      document.body.dataset.page = sessionStorage.getItem("page") || document.body.dataset.page;
    } catch (e) { /* память закрыта */ }
  }
  // идущий сезон открывается первым; разбор «Золотого мяча» всегда за свой сезон
  const live = document.body.dataset.page !== "ball" && window.DATA.live && season !== window.DATA.meta.season;
  const root = live ? "live/" : "";

  load(`${root}pool.js`).then(() => {
    const byId = (id) => window.POOL.players.find((p) => p.id === id);
    const byName = (name) => window.POOL.players.find((p) => p.name === name);
    // кого-то из пары по умолчанию в новом сезоне может не быть: тогда следующий из запасных
    window.DEFAULT_PAIR = [...window.DEFAULT_PAIR, "Harry Kane", "Kylian Mbappé"].filter(byName).slice(0, 2);
    window.LOST = ids.some((id) => id && !byId(id));
    if (!ids.every(byId)) ids = window.DEFAULT_PAIR.map((name) => byName(name).id);
    window.CHOSEN = ids;
    start(byId);
  });

  function start(byId) {
    const needed = document.body.dataset.page === "ball" ? [] : [...new Set(ids.map((id) => byId(id).chunk))];
    Promise.all(needed.map((chunk) => load(`${root}players/${chunk}.js`)))
      .catch(() => {
        document.body.prepend("Не удалось загрузить данные игроков. Обновите страницу.");
      })
      .then(() => load("form.js"))
      .then(() => load("app.js"));
  }
})();
