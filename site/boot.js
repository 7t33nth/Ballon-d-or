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
  // в предпросмотре страница открыта в рамке, где адрес не меняется: пара помнится во вкладке
  if (window.self !== window.top) {
    try {
      ids = JSON.parse(sessionStorage.getItem("pair")) || ids;
      document.body.dataset.page = sessionStorage.getItem("page") || document.body.dataset.page;
    } catch (e) { /* память закрыта */ }
  }
  const byId = (id) => window.POOL.players.find((p) => p.id === id);
  if (!ids.every(byId)) ids = window.DEFAULT_PAIR.map((name) => window.POOL.players.find((p) => p.name === name).id);
  window.CHOSEN = ids;
  const needed = document.body.dataset.page === "ball" ? [] : [...new Set(ids.map((id) => byId(id).chunk))];
  Promise.all(needed.map((chunk) => load(`players/${chunk}.js`)))
    .catch(() => {
      document.body.prepend("Не удалось загрузить данные игроков. Обновите страницу.");
    })
    .then(() => load("app.js"));
})();
