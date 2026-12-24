// Lector real: ¿se puede tocar de verdad cada enlace/botón de la ficha mientras se baja la página?
// Para cada elemento interactivo visible en el viewport comprueba, con elementFromPoint en su centro,
// que lo recibe él (o un hijo/padre) y no un elemento fijo (botón flotante, aviso, cabecera).
// Uso: QA_FICHAS_JSON=ruta/hallazgos.json QA_OUT=dir node qa/fichas-toques-tapados.mjs
import { chromium } from "playwright";
import fs from "node:fs/promises";

const origin = process.env.QA_ORIGIN || "https://davidportodiaz.com";
const out = process.env.QA_OUT || "qa-artifacts/toques";
await fs.mkdir(out, { recursive: true });
const base = JSON.parse(await fs.readFile(process.env.QA_FICHAS_JSON, "utf8"));
const urls = [...base.fichas, "/recomendaciones/autores/luis-martin-rebollo/", "/recomendaciones/categorias/novela/fantasia/", "/recomendaciones/novedades-de-la-semana/"];
const vps = [
  { nombre: "movil", viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true },
  { nombre: "escritorio", viewport: { width: 1280, height: 800 } },
];
const browser = await chromium.launch();
const res = [];
for (const vp of vps) {
  const ctx = await browser.newContext({ viewport: vp.viewport, hasTouch: !!vp.hasTouch, isMobile: !!vp.isMobile, deviceScaleFactor: 1, locale: "es-ES" });
  for (const u of urls) {
    const page = await ctx.newPage();
    await page.goto(origin + u, { waitUntil: "load", timeout: 45000 }).catch(() => {});
    await page.waitForTimeout(800);
    await page.evaluate(() => document.querySelector("dialog[open]")?.close());
    const alto = await page.evaluate(() => document.documentElement.scrollHeight);
    const tapados = new Map();
    for (let y = 0; y < alto; y += vp.viewport.height * 0.6) {
      await page.evaluate((yy) => window.scrollTo(0, yy), y);
      await page.waitForTimeout(120);
      const r = await page.evaluate(() => {
        const o = [];
        for (const e of document.querySelectorAll("main a[href], main button, main summary, main input, main select")) {
          if (e.closest("[aria-hidden=true]") || e.closest("[data-related-carousel]") && !e.closest("[data-related-controls]")) continue;
          const b = e.getBoundingClientRect();
          if (b.width < 4 || b.height < 4 || b.bottom < 0 || b.top > innerHeight || b.right < 0 || b.left > innerWidth) continue;
          const cs = getComputedStyle(e); if (cs.visibility === "hidden" || cs.display === "none") continue;
          // punto: centro del trozo visible
          const x = Math.min(Math.max((Math.max(b.left, 0) + Math.min(b.right, innerWidth)) / 2, 1), innerWidth - 1);
          const yv = Math.min(Math.max((Math.max(b.top, 0) + Math.min(b.bottom, innerHeight)) / 2, 1), innerHeight - 1);
          const top = document.elementFromPoint(x, yv);
          if (!top || e.contains(top) || top.contains(e)) continue;
          const fijo = (() => { for (let n = top; n && n !== document.body; n = n.parentElement) { const p = getComputedStyle(n).position; if (p === "fixed" || p === "sticky") return n; } return null; })();
          o.push({ el: (e.textContent || e.getAttribute("aria-label") || "").trim().slice(0, 40), href: (e.getAttribute("href") || "").slice(0, 60), tapa: fijo ? `${fijo.tagName.toLowerCase()}#${fijo.id}.${String(fijo.className).slice(0, 40)}` : `${top.tagName.toLowerCase()}.${String(top.className).slice(0, 40)}`, fijo: !!fijo });
        }
        return o;
      });
      for (const t of r) tapados.set(t.el + "|" + t.tapa, { ...t, y });
    }
    for (const t of tapados.values()) res.push({ vp: vp.nombre, url: u, ...t });
    await page.close();
  }
  await ctx.close();
}
await browser.close();
await fs.writeFile(`${out}/tapados.json`, JSON.stringify(res, null, 1));
const agg = {};
for (const r of res) { const k = `${r.vp} ${r.fijo ? "FIJO" : "otro"} ${r.tapa}`; (agg[k] ||= []).push(`${r.url.split("/").filter(Boolean).pop().slice(0, 30)}:${r.el.slice(0, 20)}`); }
for (const [k, v] of Object.entries(agg)) console.log(v.length, k, v.slice(0, 3).join(" | "));
