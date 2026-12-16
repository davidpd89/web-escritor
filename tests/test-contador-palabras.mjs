import { createRequire } from 'module';
const require = createRequire(import.meta.url);
const api = require('../assets/contador-palabras-engine.js');
function ok(cond, msg) { if (!cond) throw new Error(msg); }

// Caso base: 5 palabras, 2 frases, 1 párrafo.
{
  const r = api.count('Hola mundo, esto es una prueba. Segunda frase aquí.');
  ok(r.wordCount === 9, `wordCount esperado 9, obtenido ${r.wordCount}`);
  ok(r.sentenceCount === 2, `sentenceCount esperado 2, obtenido ${r.sentenceCount}`);
  ok(r.paragraphCount === 1, `paragraphCount esperado 1, obtenido ${r.paragraphCount}`);
}

// Párrafos separados por línea en blanco.
{
  const r = api.count('Primer párrafo con palabras.\n\nSegundo párrafo distinto con más palabras.');
  ok(r.paragraphCount === 2, `paragraphCount esperado 2, obtenido ${r.paragraphCount}`);
}

// Texto vacío: todos los contadores en cero, sin división por cero.
{
  const r = api.count('');
  ok(r.wordCount === 0 && r.sentenceCount === 0 && r.paragraphCount === 0, 'texto vacío debe dar todo a 0');
  ok(r.avgWordLength === 0 && r.avgWordsPerSentence === 0, 'promedios en 0 sin NaN');
  ok(!Number.isNaN(r.avgWordLength) && !Number.isNaN(r.avgWordsPerSentence), 'no debe haber NaN');
}

// Solo espacios en blanco: igual que vacío.
{
  const r = api.count('   \n\n   ');
  ok(r.wordCount === 0, 'solo espacios en blanco -> 0 palabras');
}

// Caracteres con y sin espacios.
{
  const r = api.count('ab cd');
  ok(r.charsWithSpaces === 5, `charsWithSpaces esperado 5, obtenido ${r.charsWithSpaces}`);
  ok(r.charsNoSpaces === 4, `charsNoSpaces esperado 4, obtenido ${r.charsNoSpaces}`);
}

// Acentos y apóstrofos cuentan como parte de la palabra (español).
{
  const r = api.count('árbol niño corazón d’Artagnan');
  ok(r.wordCount === 4, `wordCount con acentos esperado 4, obtenido ${r.wordCount}`);
}

// Tiempo de lectura: escalado por README_WPM.
{
  const words = Array.from({ length: api.READING_WPM }, () => 'palabra').join(' ');
  const r = api.count(words);
  ok(Math.abs(r.readingMinutes - 1) < 1e-9, `readingMinutes esperado ~1, obtenido ${r.readingMinutes}`);
  ok(api.formatReadingTime(0.4) === '< 1 min', 'formatReadingTime < 1 min');
  ok(api.formatReadingTime(75) === '1 h 15 min', `formatReadingTime 75 -> obtenido ${api.formatReadingTime(75)}`);
  ok(api.formatReadingTime(120) === '2 h', `formatReadingTime 120 -> obtenido ${api.formatReadingTime(120)}`);
}

// Guion, raya corta o apóstrofo sueltos no son palabras («- Hola» como diálogo, «a - b»).
{
  ok(api.count('a - b').wordCount === 2, `«a - b» debe dar 2 palabras, dio ${api.count('a - b').wordCount}`);
  ok(api.count('- Hola\n- Adiós').wordCount === 2, 'rayas de diálogo con guion no cuentan como palabra');
  ok(api.count("'' - ''").wordCount === 0, 'solo signos: 0 palabras');
  ok(api.count("Ana-María d'Artagnan -y-").wordCount === 3, 'guion y apóstrofo dentro de la palabra sí cuentan');
}

// Un emoji (incluido el compuesto con ZWJ) es 1 carácter, no 2 unidades UTF-16.
{
  const r = api.count('😀😀 hi');
  ok(r.charsWithSpaces === 5, `«😀😀 hi» debe medir 5 caracteres, midió ${r.charsWithSpaces}`);
  ok(r.charsNoSpaces === 4, `sin espacios debe medir 4, midió ${r.charsNoSpaces}`);
  ok(api.count('👨‍👩‍👧').charsWithSpaces === 1, 'familia con ZWJ = 1 carácter');
}

// Sin puntuación final no hay coste cuadrático: 200.000 caracteres sin un solo punto.
{
  const t0 = Date.now();
  const r = api.count('palabra '.repeat(25000));
  ok(Date.now() - t0 < 1500, `texto largo sin puntuación tardó ${Date.now() - t0} ms`);
  ok(r.wordCount === 25000 && r.sentenceCount === 1, 'recuento correcto sin puntuación final');
  ok(api.count('Uno... dos.').sentenceCount === 2 && api.count('Hola. Adiós!').sentenceCount === 2, 'frases con puntuación intactas');
}

console.log('tests/test-contador-palabras: OK');
