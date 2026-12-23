// Linter mínimo del JS del sitio (21/12): #2599 borró `apartReady` y dejó una asignación que en modo estricto lanzaba
// ReferenceError y rompía la búsqueda. Solo reglas de fallo seguro: variables sin declarar y declaradas sin usar.
// Lo corre la puerta previa (scripts/puerta_previa.py) y el workflow js-lint.yml.
import globals from 'globals';

const MODULOS = [
  'analizador-capitulos-engine', 'analizador-capitulos', 'analizador-capitulos.worker', 'assistant-config',
  'assistant-copy', 'assistant-embed', 'assistant-source-registry', 'assistant-widget', 'assistant',
  'auditor-pagina-libro', 'book-page-audit-rules', 'club-session-builder', 'club-session-engine',
  'dialogo-convenciones', 'dialogo-espanol', 'entrevista-familiar-core', 'entrevista-familiar',
  'evento-escritor-core', 'generador-evento-escritor', 'jsonld-escritores-core', 'jsonld-escritores',
  'kit-prensa-core', 'kit-prensa-escritor', 'legibilidad-engine', 'legibilidad-espanol', 'mapa-personajes-core',
  'mapa-personajes', 'metadatos-libro', 'nombres-personajes-engine-compat', 'nombres-personajes-engine',
  'objeto-heredado-core', 'objeto-heredado', 'repeticiones-engine', 'repeticiones-espanol', 'silabajs-lite-2.1.0',
  'tarjeta-estoy-leyendo-core', 'tarjeta-estoy-leyendo', 'tiempo-lectura-voz-alta', 'v1-home-editorial-v3',
  'variedad-lexica-engine', 'variedad-lexica', 'zip-store-lite',
].map((nombre) => `assets/${nombre}.js`);

const reglas = {
  'no-undef': 'error',
  'no-unused-vars': ['error', { args: 'none', caughtErrors: 'none', varsIgnorePattern: '^_' }],
};
const entorno = { ...globals.browser, ...globals.worker };

export default [
  { files: ['assets/*.js'], ignores: MODULOS,
    languageOptions: { ecmaVersion: 'latest', sourceType: 'script', globals: entorno }, rules: reglas },
  { files: MODULOS, languageOptions: { ecmaVersion: 'latest', sourceType: 'module', globals: entorno }, rules: reglas },
  // Motores UMD: exportan con `typeof module !== 'undefined' && module.exports` para los tests de Node.
  { files: ['assets/*-engine.js'], languageOptions: { globals: { module: 'readonly' } } },
  // Globales que define script.js (se carga antes) y usan los scripts extraídos de él.
  { files: ['assets/newsletter-popup.js', 'assets/manecillas-funnel.js', 'assets/samuel-buy-modal.js'],
    languageOptions: { globals: Object.fromEntries(['scheduleTask', 'postNewsletter', 'isValidNewsletterEmail',
      'installNewsletterHoneypot', 'honeypotValue', 'newsletterErrorMessage', 'IS_STAGING',
      'STAGING_DISABLED_MESSAGE', '_gcEvent'].map((n) => [n, 'readonly'])) } },
  // Recorridos de QA (23/12): #2695 dejó `let s` dentro de un bloque y recorrido-bugs-movil.mjs lanzaba
  // ReferenceError en cada dispositivo. Solo no-undef: el código de page.evaluate corre en el navegador.
  { files: ['qa/**/*.mjs'], languageOptions: { ecmaVersion: 'latest', sourceType: 'module',
    globals: { ...globals.node, ...globals.browser } }, rules: { 'no-undef': 'error' } },
  // Global que define la página probada (assets/radar-convocatorias.js) y se usa dentro de page.evaluate.
  { files: ['qa/pro-resources-browser.mjs'], languageOptions: { globals: { DPRadarDates: 'readonly' } } },
];
