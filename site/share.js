"use strict";

// Картинка сравнения для мессенджеров и соцсетей, 1080 на 1350. Фото игроков сюда не попадают:
// их лицензии просят подпись автора на каждой копии.
(function (root) {
  const W = 1080;
  const H = 1350;
  const PAD = 64;
  const BAND = 452;
  const COLORS = {
    band: "#241046", onBand: "#ffffff", soft: "#c4b8e6", bg: "#ffffff", ink: "#16111f", muted: "#605a6e", line: "#e1dcec",
    kane: "#c8102e", mbappe: "#1555c0", kaneBand: "#ff5c6c", mbappeBand: "#55a0ff",
  };
  const LOGO = "M4 28h8v24h-8zM52 28h8v24h-8zM12 44h40v8h-40zM16 20h8v20h-8zM28 8h8v32h-8zM40 16h8v24h-8zM8 52h8v8h-8zM48 52h8v8h-8z";
  const TEXT = '"IBM Plex Sans", system-ui, sans-serif';
  const DIGITS = '"IBM Plex Sans Condensed", "Arial Narrow", sans-serif';

  // card: season, sides [{name, about, score, value}], outOf, verdict, mode,
  // rows [{title, weight, off, values: [число, число], labels: [строка, строка]}], address
  async function draw(card) {
    const words = JSON.stringify(card);
    await Promise.all([
      ...[400, 500, 600].map((weight) => document.fonts.load(`${weight} 20px "IBM Plex Sans"`, words)),
      document.fonts.load('700 20px "IBM Plex Sans Condensed"', words),
    ]).catch(() => { /* без шрифтов рисуем системным */ });

    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const c = canvas.getContext("2d");
    const box = (color, x, y, w, h) => { c.fillStyle = color; c.fillRect(x, y, w, h); };
    // если строка не влезла, шрифт уменьшается
    const text = (value, x, y, size, { color = COLORS.ink, weight = 400, align = "left", font = TEXT, max = W - 2 * PAD } = {}) => {
      let fitted = size;
      do {
        c.font = `${weight} ${fitted}px ${font}`;
        fitted -= 1;
      } while (c.measureText(value).width > max && fitted > 14);
      c.fillStyle = color;
      c.textAlign = align;
      c.fillText(value, x, y);
      return c.measureText(value).width;
    };

    box(COLORS.bg, 0, 0, W, H);
    box(COLORS.band, 0, 0, W, BAND);

    c.save();
    c.translate(PAD - 5, 32);
    c.fillStyle = COLORS.onBand;
    c.fill(new Path2D(LOGO));
    c.restore();
    text("SOFIST", PAD + 70, 80, 40, { color: COLORS.onBand, weight: 700, font: DIGITS });
    text(card.season, W - PAD, 78, 26, { color: COLORS.soft, align: "right", max: 640 });

    const half = (W - 2 * PAD) / 2 - 20;
    card.sides.forEach((side, i) => {
      const align = i ? "right" : "left";
      const x = i ? W - PAD : PAD;
      const color = i ? COLORS.mbappeBand : COLORS.kaneBand;
      text(side.name, x, 184, 52, { color: COLORS.onBand, weight: 600, align, max: half });
      text(side.about, x, 224, 25, { color: COLORS.soft, align, max: half });
      const width = text(side.score, x, 386, 170, { color, weight: 700, font: DIGITS, align });
      text(card.outOf, i ? x - width - 16 : x + width + 16, 386, 25, { color: COLORS.soft, align });
    });
    const [a, b] = card.sides.map((side) => side.value);
    const split = a + b ? (W * a) / (a + b) : W / 2;
    box(COLORS.kane, 0, BAND - 16, split, 16);
    box(COLORS.mbappe, split, BAND - 16, W - split, 16);
    box(COLORS.bg, split - 2, BAND - 16, 4, 16);

    text(card.verdict, PAD, BAND + 62, 38, { weight: 600 });
    text(card.mode, PAD, BAND + 102, 26, { color: COLORS.muted });

    const top = BAND + 130;
    const bottom = H - 92;
    const step = (bottom - top) / card.rows.length;
    const middle = W / 2;
    const reach = middle - PAD - 110;
    card.rows.forEach((row, i) => {
      const y = top + i * step;
      box(COLORS.line, PAD, y, W - 2 * PAD, 1);
      // блок без веса в счёт не идёт, поэтому бледный
      c.globalAlpha = row.off ? 0.4 : 1;
      const line = y + step / 2 - 8;
      text(row.title, PAD, line, 27, { weight: 600, max: 640 });
      text(row.weight, W - PAD, line, 25, { color: COLORS.muted, align: "right" });
      const bar = y + step / 2 + 9;
      [COLORS.kane, COLORS.mbappe].forEach((color, side) => {
        const own = row.values[side];
        const ahead = own >= row.values[1 - side];
        const length = (reach * own) / 100;
        text(row.labels[side], side ? W - PAD : PAD, bar + 20, 34,
          { color: ahead ? color : COLORS.muted, weight: 700, font: DIGITS, align: side ? "right" : "left" });
        const alpha = c.globalAlpha;
        c.globalAlpha = alpha * (ahead ? 1 : 0.35);
        box(color, side ? middle + 2 : middle - 2 - length, bar, length, 18);
        c.globalAlpha = alpha;
      });
      c.globalAlpha = 1;
    });

    box(COLORS.band, 0, H - 72, W, 72);
    text(card.address, PAD, H - 26, 27, { color: COLORS.onBand, weight: 500 });
    return canvas;
  }

  root.drawCard = draw;
})(window);
