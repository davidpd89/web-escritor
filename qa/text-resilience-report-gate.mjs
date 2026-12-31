import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { rutaSalidaSegura } from './lib/salida-qa.mjs';

const DEFAULT_INPUT = 'artifacts/sitewide-reflow/sitewide-reflow-report.json';
const DEFAULT_OUTPUT = 'artifacts/sitewide-reflow/text-resilience-gate-report.json';

export function classifyIntentionalVisualHiding(entry) {
  const selector = String(entry?.selector || '');
  if (!selector) return null;

  // Canonical visually-hidden utility. Source: assets/v1-base.css.
  if (selector.includes('.sr-only')) return 'sr-only-utility';

  // Narrow-shell search keeps the accessible label in the DOM while the
  // visible icon becomes the compact control. Source: v1-shell-base.css.
  if (selector.includes('button.header-search') && /\s>\s*span(?:[:.#]|$)/.test(selector)) {
    return 'compact-header-search-label';
  }

  // When the masthead wordmark image is present, its text fallback stays
  // available to accessibility APIs but is visually clipped. This is a
  // component-level equivalent, not a route exception.
  if (selector.includes('.masthead__name.has-logo-image') && selector.includes('.masthead__name-text')) {
    return 'masthead-logo-text-fallback';
  }

  // Floating Telegram button: the label is a 1px clipped visually-hidden span
  // (accessible name of an icon control). Source: v1-recommendations.css.
  if (selector.includes('a.dp-telegram-fab') && selector.includes('.dp-telegram-fab__label')) {
    return 'telegram-fab-hidden-label';
  }

  // Catalogue card teasers truncate by design (equal-height cards approved by
  // David, #2779, 23/12): title/description line-clamp, author/publisher
  // ellipsis, one row of compact tags. The full text lives on the linked
  // fiche and stays in the DOM. Only these teaser elements, nothing else in
  // the card; counted apart so the debt stays visible.
  const lastStep = selector.split(' > ').pop() || '';
  if (selector.includes('li.catalogue-card')
    && /^(p\.catalogue-card__description|p\.catalogue-author|a\.catalogue-publisher|span\.catalogue-publisher)(?:[:.]|$)/.test(lastStep)) {
    return 'catalogue-card-designed-truncation';
  }
  if (selector.includes('li.catalogue-card') && /\bh3 > a(?:[:.]|$)/.test(selector) && lastStep.startsWith('a')) {
    return 'catalogue-card-designed-truncation';
  }
  // «30 de septiembre de 2026 ★ 4,1 (81)»: one line by the same design; the date gives way to the grade.
  if (selector.includes('li.catalogue-card') && /^time\.catalogue-date(?:[:.]|$)/.test(lastStep)) {
    return 'catalogue-card-designed-truncation';
  }
  if (selector.includes('ul.catalogue-tags.catalogue-tags--compact') && /^a(?:[:.]|$)/.test(lastStep)) {
    return 'catalogue-card-designed-truncation';
  }
  // Same card teasers after two markup changes: the description text moved into
  // an inner span (that span carries the line-clamp) and the author is a link.
  if (selector.includes('li.catalogue-card')
    && /(^| > )p\.(?:catalogue-card__description[^ ]* > span|catalogue-author[^ ]* > a)(?::nth-of-type\(\d+\))?$/.test(selector)) {
    return 'catalogue-card-designed-truncation';
  }
  // Literary calls: teaser inside a <summary> (opening it shows the full text)
  // and prize clamped to three lines. Source: radar-convocatorias.css.
  if (/details\.concurso-detalle[^ ]* > summary > span\.catalogue-card__description(?:[:.]|$)/.test(selector)
    || (selector.includes('li.catalogue-card.radar-card') && /^p\.concurso-premio(?:[:.]|$)/.test(lastStep))) {
    return 'catalogue-card-designed-truncation';
  }
  // Related-books rail: cover, title clamped to two lines and author on one
  // line. The full title and author are the linked fiche's own heading; the
  // current book (li.bk-aqui, not a link) is the h1 of the page itself.
  // Source: ficha-libro.css. Only direct children of the rail's items.
  if (/section\.[^ ]*catalogue-related[^ ]* > ul[^ ]* > li[^ ]* > (?:a|p|strong)(?::nth-of-type\(\d+\))?$/.test(selector)) {
    return 'related-rail-designed-truncation';
  }

  return null;
}

// resize-text-200-plus-spacing (added 2026-09-01) checks a real interaction
// (a low-vision user can hit 200% zoom AND text-spacing at once) that no
// prior scenario covered, and it immediately surfaced ~20 routes with real,
// previously-invisible overflow -- sitewide pre-existing debt, not
// anything introduced alongside it. It was piloted in report-only mode
// (tracked and visible in the artifact/console, not counted toward
// failureCount) while that backlog got its own dedicated remediation pass
// (2026-09-01: every pilot finding fixed, 27 -> 0). Now enforced the same
// way resize-text-200/text-spacing already are.
const PILOT_SCENARIOS = new Set([]);

export function reconcileTextResilience(report) {
  const checks = report?.textResilience?.checks || [];
  const reconciledChecks = [];
  const allowedVisualHiding = {};
  const pilotChecks = [];

  for (const check of checks) {
    const ignoredClips = [];
    const residualClips = [];
    for (const clip of check.clippedText || []) {
      const reason = classifyIntentionalVisualHiding(clip);
      if (reason) {
        ignoredClips.push({ ...clip, reason });
        allowedVisualHiding[reason] = (allowedVisualHiding[reason] || 0) + 1;
      } else {
        residualClips.push(clip);
      }
    }

    const overflowFailure = Number(check.overflow || 0) > 1;
    const failure = overflowFailure || residualClips.length > 0;
    const reconciled = {
      route: check.route,
      viewport: check.viewport,
      scenario: check.scenario,
      wcag: check.wcag || null,
      overflow: Number(check.overflow || 0),
      offenders: check.offenders || [],
      clippedText: residualClips,
      ignoredClips,
      failure,
    };

    if (PILOT_SCENARIOS.has(check.scenario)) {
      pilotChecks.push(reconciled);
    } else {
      reconciledChecks.push(reconciled);
    }
  }

  const failures = reconciledChecks.filter((check) => check.failure);
  const pilotFailures = pilotChecks.filter((check) => check.failure);
  return {
    generatedAt: new Date().toISOString(),
    sourceMode: report?.textResilience?.mode || null,
    checkCount: reconciledChecks.length,
    failureCount: failures.length,
    allowedVisualHiding,
    checks: reconciledChecks,
    failures,
    pilotScenarios: [...PILOT_SCENARIOS],
    pilotCheckCount: pilotChecks.length,
    pilotFailureCount: pilotFailures.length,
    pilotChecks,
    pilotFailures,
  };
}

export function runGate({ input = DEFAULT_INPUT, output = DEFAULT_OUTPUT, mode = 'report' } = {}) {
  if (!['report', 'enforce'].includes(mode)) {
    throw new Error(`Invalid TEXT_RESILIENCE_GATE_MODE=${mode}; expected report|enforce`);
  }
  const report = JSON.parse(fs.readFileSync(input, 'utf8'));
  const reconciled = reconcileTextResilience(report);
  fs.mkdirSync(path.dirname(output), { recursive: true });
  fs.writeFileSync(output, `${JSON.stringify(reconciled, null, 2)}\n`, 'utf8');

  const allowed = Object.entries(reconciled.allowedVisualHiding)
    .map(([reason, count]) => `${reason}=${count}`)
    .join(', ') || 'none';
  console.log(`text-resilience-gate: ${reconciled.failureCount === 0 ? 'OK' : 'FINDINGS'} (${reconciled.checkCount} checks; residual failures=${reconciled.failureCount}; intentional visual hiding: ${allowed})`);
  if (reconciled.pilotCheckCount > 0) {
    console.log(`text-resilience-gate: PILOT ${reconciled.pilotScenarios.join(', ')} -- ${reconciled.pilotCheckCount} checks, ${reconciled.pilotFailureCount} findings (report-only, not gating)`);
  }

  if (mode === 'enforce' && reconciled.failureCount > 0) {
    const sample = reconciled.failures.slice(0, 12)
      .map((item) => `${item.route}@${item.viewport}/${item.scenario}: overflow=${item.overflow}, clips=${item.clippedText.length}`)
      .join('\n');
    throw new Error(`F.2 text resilience gate failed with ${reconciled.failureCount} residual checks.\n${sample}`);
  }
  return reconciled;
}

const isCli = process.argv[1] && pathToFileURL(path.resolve(process.argv[1])).href === import.meta.url;
if (isCli) {
  const input = process.env.TEXT_RESILIENCE_REPORT || process.argv[2] || DEFAULT_INPUT;
  // La salida llega por argumento o entorno: solo vale dentro del repo (qa/lib/salida-qa.mjs, Sonar path traversal).
  const output = rutaSalidaSegura(process.env.TEXT_RESILIENCE_GATE_OUT || process.argv[3] || DEFAULT_OUTPUT);
  const mode = process.env.TEXT_RESILIENCE_GATE_MODE || 'report';
  runGate({ input, output, mode });
}
