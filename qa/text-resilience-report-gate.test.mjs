import assert from 'node:assert/strict';
import { classifyIntentionalVisualHiding, reconcileTextResilience } from './text-resilience-report-gate.mjs';

assert.equal(classifyIntentionalVisualHiding({ selector: 'form > label.sr-only' }), 'sr-only-utility');
assert.equal(
  classifyIntentionalVisualHiding({ selector: 'div.site-header__left > button.header-search > span' }),
  'compact-header-search-label',
);
assert.equal(
  classifyIntentionalVisualHiding({ selector: 'h1.masthead__name.has-logo-image > a > span.masthead__name-text:nth-of-type(2)' }),
  'masthead-logo-text-fallback',
);
assert.equal(classifyIntentionalVisualHiding({ selector: 'div.card > p' }), null);

// Run 51507069879 (24/12): selectores reales del informe.
assert.equal(
  classifyIntentionalVisualHiding({ selector: 'a.dp-telegram-fab:nth-of-type(2) > span.dp-telegram-fab__label' }),
  'telegram-fab-hidden-label',
);
for (const selector of [
  'ul.catalogue-grid > li.catalogue-card:nth-of-type(5) > div > p.catalogue-card__description:nth-of-type(5)',
  'ul.catalogue-grid > li.catalogue-card:nth-of-type(1) > div > p.catalogue-author:nth-of-type(2)',
  'li.catalogue-card:nth-of-type(3) > div > p.catalogue-byline > a.catalogue-publisher',
  'li.catalogue-card:nth-of-type(3) > div > p.catalogue-byline > span.catalogue-publisher',
  'li.catalogue-card:nth-of-type(2) > div > h3 > a',
  'div > ul.catalogue-tags.catalogue-tags--compact > li:nth-of-type(2) > a',
]) {
  assert.equal(classifyIntentionalVisualHiding({ selector }), 'catalogue-card-designed-truncation', selector);
}
// Run 52952666906 (31/12): los mismos avances con el marcado nuevo.
for (const selector of [
  'ul.catalogue-grid > li.catalogue-card:nth-of-type(9) > div > p.catalogue-card__description:nth-of-type(4) > span',
  'ul.catalogue-grid > li.catalogue-card:nth-of-type(1) > div > p.catalogue-author:nth-of-type(2) > a',
  'div > details.concurso-detalle > summary > span.catalogue-card__description',
  'ul.catalogue-grid > li.catalogue-card.radar-card.radar-card--unconfirmed:nth-of-type(3) > div > p.concurso-premio:nth-of-type(2)',
]) {
  assert.equal(classifyIntentionalVisualHiding({ selector }), 'catalogue-card-designed-truncation', selector);
}
for (const selector of [
  'section.catalogue-related:nth-of-type(2) > ul > li:nth-of-type(3) > a:nth-of-type(2)',
  'section.catalogue-related > ul > li > p',
  'section.catalogue-related > ul > li.bk-aqui:nth-of-type(5) > strong',
  'section.bk-bloque.catalogue-related.catalogue-related--rejilla > ul.catalogue-related__rejilla > li:nth-of-type(2) > a:nth-of-type(2)',
]) {
  assert.equal(classifyIntentionalVisualHiding({ selector }), 'related-rail-designed-truncation', selector);
}
for (const selector of [
  'section.catalogue-related > h2',
  'section.catalogue-related > p',
  'section.catalogue-related > ul > li > a > span',
  'section.catalogue-faq > ul > li > a',
  'main > p.catalogue-card__description > span',
  'main > p.concurso-premio',
  'li.catalogue-card > div > p.catalogue-format > a',
]) {
  assert.equal(classifyIntentionalVisualHiding({ selector }), null, selector);
}
// Fuera de los avances de tarjeta, un recorte sigue contando.
assert.equal(classifyIntentionalVisualHiding({ selector: 'li.catalogue-card > div > p.catalogue-format' }), null);
assert.equal(classifyIntentionalVisualHiding({ selector: 'main > p.catalogue-author' }), null);
assert.equal(classifyIntentionalVisualHiding({ selector: 'section > h3 > a' }), null);

const reconciled = reconcileTextResilience({
  textResilience: {
    mode: 'report',
    checks: [
      {
        route: '/ok/',
        viewport: '320x900',
        scenario: 'resize-text-200',
        overflow: 0,
        offenders: [],
        clippedText: [{ selector: 'form > label.sr-only', hiddenX: 20, hiddenY: 10 }],
      },
      {
        route: '/overflow/',
        viewport: '320x900',
        scenario: 'resize-text-200',
        overflow: 3,
        offenders: [{ selector: 'main > div', overflow: 3 }],
        clippedText: [],
      },
      {
        route: '/clip/',
        viewport: '390x900',
        scenario: 'text-spacing',
        overflow: 0,
        offenders: [],
        clippedText: [{ selector: 'div.card > p', hiddenX: 4, hiddenY: 0 }],
      },
    ],
  },
});

assert.equal(reconciled.checkCount, 3);
assert.equal(reconciled.failureCount, 2);
assert.equal(reconciled.allowedVisualHiding['sr-only-utility'], 1);
assert.equal(reconciled.checks[0].failure, false);
assert.equal(reconciled.checks[1].failure, true);
assert.equal(reconciled.checks[2].failure, true);

// La fecha de la tarjeta cede el sitio a la nota y corta por diseño (David, 24/12); fuera de la tarjeta, no.
const FECHA = 'div > p.eyebrow.catalogue-when:nth-of-type(1) > time.catalogue-date';
assert.equal(classifyIntentionalVisualHiding({ selector: `li.catalogue-card:nth-of-type(1) > ${FECHA}` }), 'catalogue-card-designed-truncation');
assert.equal(classifyIntentionalVisualHiding({ selector: `main > ${FECHA}` }), null);

console.log('text-resilience-report-gate.test: OK');
