// Draws one year-in-review card on a canvas, 1080 × 1350 (4:5, the size a feed shows whole).
//
// The card is drawn, not laid out in the page and photographed, for one reason: what a person saves is then the
// very pixels they were looking at, in every browser, with the interface's own fonts. Nothing here knows about
// React, the server or the language — it is handed a finished description (`CardSpec`, built in reviewSpec.ts)
// and paints it.
//
// The look is the ledger's own. The one large figure on a card stands on a double rule, as a total does at the
// foot of a column; everything else is quiet. The footer says how many ledger lines the figure came from, which
// is the thing this product has that a drawing of numbers does not.

export type CardTheme = "navy" | "blue" | "paper" | "sky";

export type CardSpec = {
  id: string;
  theme: CardTheme;
  dir: "ltr" | "rtl";
  company: string;                 // top row, at the start
  period: string;                  // top row, at the end ("2026", "Jan – Oct 2026")
  title: string;
  hero: string;                    // the one large figure, or a word
  heroUnit?: string;               // a small word after it ("days")
  line: string;                    // the sentence under the rule
  note?: string;                   // a second, quieter sentence
  bars?: { values: number[]; labels: string[]; mark?: number };
  rows?: { label: string; value: string; share: number }[];
  split?: { share: number; start: string; end: string };
  facts?: string[];
  source: string;                  // "From 460 ledger lines"
  alt: string;                     // the card in words, for people who cannot see it
};

export type Brand = { mono: string; monoTransform: string; wordmark: string };

export const CARD_W = 1080;
export const CARD_H = 1350;
const M = 84;                      // the margin every edge keeps
const SANS = '"Inter", "IBM Plex Sans Arabic", "Segoe UI", system-ui, sans-serif';

type Palette = { bg: string; ink: string; soft: string; rule: string; bar: string; mark: string; tile: string; tileInk: string };
const THEMES: Record<CardTheme, Palette> = {
  navy: { bg: "#14243A", ink: "#FFFFFF", soft: "rgba(255,255,255,.68)", rule: "rgba(255,255,255,.3)", bar: "rgba(255,255,255,.16)", mark: "#3B82F6", tile: "#2563EB", tileInk: "#FFFFFF" },
  blue: { bg: "#2563EB", ink: "#FFFFFF", soft: "rgba(255,255,255,.8)", rule: "rgba(255,255,255,.4)", bar: "rgba(255,255,255,.26)", mark: "#FFFFFF", tile: "#FFFFFF", tileInk: "#2563EB" },
  paper: { bg: "#F8FAFC", ink: "#14243A", soft: "#64748B", rule: "#CBD5E1", bar: "#E2E8F0", mark: "#2563EB", tile: "#2563EB", tileInk: "#FFFFFF" },
  sky: { bg: "#EFF6FF", ink: "#14243A", soft: "#516079", rule: "#BFD3F5", bar: "#D5E3FB", mark: "#2563EB", tile: "#14243A", tileInk: "#FFFFFF" },
};

const RTL_CHARS = /[֐-ࣿיִ-﷿ﹰ-﻿]/;

/** The fonts a card is drawn with, so the page can wait for them before the first paint. */
export const CARD_FONTS = ['800 200px "Inter"', '600 40px "Inter"', '500 40px "Inter"', '400 40px "Inter"',
  '700 200px "IBM Plex Sans Arabic"', '600 40px "IBM Plex Sans Arabic"', '500 40px "IBM Plex Sans Arabic"', '400 40px "IBM Plex Sans Arabic"'];

export function drawCard(canvas: HTMLCanvasElement, spec: CardSpec, brand: Brand): void {
  canvas.width = CARD_W;
  canvas.height = CARD_H;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const p = THEMES[spec.theme];
  const rtl = spec.dir === "rtl";
  const startX = rtl ? CARD_W - M : M;
  const endX = rtl ? M : CARD_W - M;
  const width = CARD_W - 2 * M;
  const sign = rtl ? -1 : 1;                       // which way "further along the line" goes

  const font = (weight: number, size: number) => { ctx.font = `${weight} ${size}px ${SANS}`; };
  // Text at the start (or end) edge. A string with no right-to-left letters — a figure, a percentage, a Latin
  // name — is laid out left to right even on an Arabic card, as figures are everywhere else in the interface;
  // otherwise "+95%" comes out with its signs on the wrong sides.
  const text = (s: string, x: number, y: number, edge: "start" | "end" = "start") => {
    const natural = rtl && RTL_CHARS.test(s);
    ctx.direction = natural ? "rtl" : "ltr";
    const atRight = (edge === "start") === rtl;
    ctx.textAlign = atRight ? "right" : "left";
    ctx.fillText(s, x, y);
  };
  const fit = (s: string, weight: number, size: number, max: number, min: number): number => {
    let px = size;
    for (font(weight, px); ctx.measureText(s).width > max && px > min; font(weight, px)) px -= 4;
    return px;
  };
  const wrap = (s: string, max: number, limit: number): string[] => {
    const lines: string[] = [];
    let cur = "";
    for (const word of s.split(/\s+/).filter(Boolean)) {
      const next = cur ? `${cur} ${word}` : word;
      if (cur && ctx.measureText(next).width > max) { lines.push(cur); cur = word; } else cur = next;
    }
    if (cur) lines.push(cur);
    if (lines.length > limit) {
      const kept = lines.slice(0, limit);
      let last = kept[limit - 1];
      while (last.length > 1 && ctx.measureText(`${last}…`).width > max) last = last.slice(0, -1).trimEnd();
      kept[limit - 1] = `${last}…`;
      return kept;
    }
    return lines;
  };
  const clip = (s: string, max: number): string => {
    if (ctx.measureText(s).width <= max) return s;
    let out = s;
    while (out.length > 1 && ctx.measureText(`${out}…`).width > max) out = out.slice(0, -1).trimEnd();
    return `${out}…`;
  };
  const box = (x: number, y: number, w: number, h: number, r: number) => {
    ctx.beginPath();
    ctx.roundRect(Math.min(x, x + w), y, Math.abs(w), h, r);
    ctx.fill();
  };

  // ---- ground --------------------------------------------------------------------------------------------------
  ctx.fillStyle = p.bg;
  ctx.fillRect(0, 0, CARD_W, CARD_H);
  ctx.textBaseline = "alphabetic";

  // ---- top row: whose year, and which --------------------------------------------------------------------------
  font(500, 30);
  ctx.fillStyle = p.soft;
  const periodW = ctx.measureText(spec.period).width;
  text(spec.period, endX, 128, "end");
  font(600, 30);
  ctx.fillStyle = p.ink;
  text(clip(spec.company, width - periodW - 48), startX, 128);
  ctx.fillStyle = p.rule;
  ctx.fillRect(M, 158, width, 2);

  // ---- title ---------------------------------------------------------------------------------------------------
  font(600, 46);
  ctx.fillStyle = p.soft;
  text(clip(spec.title, width), startX, 262);

  // ---- the figure, on its double rule --------------------------------------------------------------------------
  const unitW = spec.heroUnit ? (font(600, 60), ctx.measureText(spec.heroUnit).width + 26) : 0;
  const wordy = /[^\d\s.,+\-−%٪()/×:]/.test(spec.hero.replace(/[A-Z$€£¥₹]{1,3}/g, "")) && spec.hero.length > 6;
  const heroPx = fit(spec.hero, 800, wordy ? 168 : 232, width - unitW, 84);
  font(800, heroPx);
  const heroBox = ctx.measureText(spec.hero);
  const heroW = heroBox.width;
  const base = 520;
  // the rule clears whatever hangs below the line: Arabic letters and a Latin y or p reach further than digits do
  const drop = Math.max(44, Math.ceil(heroBox.actualBoundingBoxDescent || 0) + 26);
  ctx.fillStyle = p.ink;
  text(spec.hero, startX, base);
  if (spec.heroUnit) {
    font(600, 60);
    ctx.fillStyle = p.soft;
    text(spec.heroUnit, startX + sign * (heroW + 26), base);
  }
  const ruleW = Math.max(220, Math.min(width, heroW + unitW));
  ctx.fillStyle = p.ink;
  ctx.fillRect(rtl ? startX - ruleW : startX, base + drop, ruleW, 6);
  ctx.fillRect(rtl ? startX - ruleW : startX, base + drop + 16, ruleW, 6);

  // ---- what the figure is ----------------------------------------------------------------------------------------
  let y = base + drop + 106;
  font(500, 46);
  ctx.fillStyle = p.ink;
  for (const ln of wrap(spec.line, width, 3)) { text(ln, startX, y); y += 62; }
  if (spec.note) {
    y += 8;
    font(400, 34);
    ctx.fillStyle = p.soft;
    for (const ln of wrap(spec.note, width, 2)) { text(ln, startX, y); y += 48; }
  }

  // ---- the picture, standing on the footer ---------------------------------------------------------------------
  const floor = 1150;
  if (spec.bars && spec.bars.values.length) {
    const { values, labels, mark } = spec.bars;
    const n = values.length;
    const gap = 14;
    const colW = (width - gap * (n - 1)) / n;
    const top = Math.max(y + 10, floor - 250);
    const tall = floor - 40 - top;
    const peak = Math.max(...values.map((v) => Math.max(v, 0)), 1e-9);
    font(500, 24);
    values.forEach((v, i) => {
      const x = rtl ? CARD_W - M - (i + 1) * colW - i * gap : M + i * (colW + gap);
      const h = Math.max(6, (Math.max(v, 0) / peak) * tall);
      ctx.fillStyle = i === mark ? p.mark : mark === undefined ? p.mark : p.bar;
      if (mark === undefined) ctx.globalAlpha = 0.45 + 0.55 * (Math.max(v, 0) / peak);
      box(x, floor - 40 - h, colW, h, 8);
      ctx.globalAlpha = 1;
      ctx.fillStyle = i === mark ? p.ink : p.soft;
      ctx.direction = "ltr";
      ctx.textAlign = "center";
      ctx.fillText(labels[i] || "", x + colW / 2, floor);
    });
  } else if (spec.rows && spec.rows.length) {
    const pitch = 104;
    let ry = floor - spec.rows.length * pitch + 44;
    const peak = Math.max(...spec.rows.map((r) => r.share), 1e-9);
    spec.rows.forEach((r, i) => {
      font(600, 34);
      ctx.fillStyle = p.ink;
      const vw = ctx.measureText(r.value).width;
      text(r.value, endX, ry, "end");
      font(500, 34);
      text(clip(r.label, width - vw - 36), startX, ry);
      ctx.fillStyle = p.bar;
      box(M, ry + 20, width, 16, 8);
      ctx.fillStyle = i === 0 ? p.mark : p.soft;
      const w = Math.max(16, (r.share / peak) * width);
      box(rtl ? CARD_W - M - w : M, ry + 20, w, 16, 8);
      ry += pitch;
    });
  } else if (spec.split) {
    const s = Math.min(Math.max(spec.split.share, 0), 1);
    const top = floor - 150;
    ctx.fillStyle = p.bar;
    box(M, top, width, 64, 12);
    ctx.fillStyle = p.mark;
    const kept = Math.max(0, (1 - s) * width);
    if (kept > 0) box(rtl ? M : CARD_W - M - kept, top, kept, 64, 12);
    font(500, 32);
    ctx.fillStyle = p.soft;
    text(spec.split.start, startX, top + 116);
    ctx.fillStyle = p.ink;
    text(spec.split.end, endX, top + 116, "end");
  } else if (spec.facts && spec.facts.length) {
    const pitch = 70;
    let fy = floor - (spec.facts.length - 1) * pitch - 20;
    font(500, 36);
    for (const f of spec.facts) {
      ctx.fillStyle = p.mark;
      box(rtl ? startX - 14 : startX, fy - 22, 14, 14, 3);
      ctx.fillStyle = p.ink;
      text(clip(f, width - 40), startX + sign * 40, fy);
      fy += pitch;
    }
  }

  // ---- footer: where the figure came from, and whose product drew it ----------------------------------------------
  ctx.fillStyle = p.rule;
  ctx.fillRect(M, 1214, width, 2);
  const fy = 1280;
  // an auditor's tick, then the count of lines
  ctx.strokeStyle = p.mark === p.bg ? p.ink : p.mark;
  ctx.lineWidth = 5;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.beginPath();
  const tx = rtl ? startX - 34 : startX;
  ctx.moveTo(tx + 2, fy - 12);
  ctx.lineTo(tx + 12, fy - 2);
  ctx.lineTo(tx + 32, fy - 24);
  ctx.stroke();
  font(500, 28);
  ctx.fillStyle = p.ink;
  // the brand: the monogram on its tile, then the wordmark
  const tile = 46;
  const wordH = 21;
  const wordW = (605 / 79.12) * wordH;
  const brandW = tile + 14 + wordW;
  text(clip(spec.source, width - brandW - 48 - 50), startX + sign * 50, fy);
  const bx = rtl ? M : CARD_W - M - brandW;
  ctx.fillStyle = p.tile;
  box(bx, fy - 34, tile, tile, 10);
  ctx.save();
  ctx.translate(bx, fy - 34);
  ctx.scale(tile / 512, tile / 512);
  const t = /translate\(([\d.]+)\s+([\d.]+)\)\s*scale\(([\d.]+)\)/.exec(brand.monoTransform);
  if (t) { ctx.translate(Number(t[1]), Number(t[2])); ctx.scale(Number(t[3]), Number(t[3])); }
  ctx.fillStyle = p.tileInk;
  ctx.fill(new Path2D(brand.mono), "evenodd");
  ctx.restore();
  ctx.save();
  ctx.translate(bx + tile + 14, fy - 22);
  ctx.scale(wordH / 79.12, wordH / 79.12);
  ctx.fillStyle = p.ink;
  ctx.fill(new Path2D(brand.wordmark), "evenodd");
  ctx.restore();
}
