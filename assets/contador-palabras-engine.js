(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.WordCounter = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const READING_WPM = 200; // velocidad de lectura silenciosa media en español

  // Zero-width space/joiners and BOM are invisible in the textarea but match
  // nothing in \p{L}\p{N} -- one landing inside a word (a real artifact from
  // some PDF/OCR extraction pipelines) split it into two word-matches,
  // confirmed live to inflate the count (e.g. 3 words -> 4 from a single
  // stray character). Stripped once here so every derived count (words,
  // chars, sentences) agrees with what the writer actually sees.
  const INVISIBLE_RE = /[\u200B-\u200D\uFEFF]/g;
  const HAS_LETTER_OR_DIGIT = /[\p{L}\p{N}]/u;

  // Se cuentan los caracteres que ve el escritor, no unidades UTF-16: un emoji pesa 1, no 2.
  // Sin marcas combinantes, ZWJ, selectores de variaci\u00F3n ni pares sustitutos, longitud = caracteres.
  const NEEDS_SEGMENTING = /[\u0300-\u036F\u200D\uD800-\uDFFF]|[\uFE00-\uFE0F]/;
  const SEGMENTER = typeof Intl !== 'undefined' && Intl.Segmenter ? new Intl.Segmenter('es', { granularity: 'grapheme' }) : null;
  function visibleLength(str) {
    if (!NEEDS_SEGMENTING.test(str)) return str.length;
    if (!SEGMENTER) return Array.from(str).length;
    let n = 0;
    for (const _ of SEGMENTER.segment(str)) n += 1;
    return n;
  }

  function count(text) {
    // NFC vs NFD affects charsWithSpaces directly, not just word-splitting:
    // an accented letter is 1 codepoint in NFC ("\u00E9") but 2 in NFD ("e" +
    // combining acute) -- a writer perceives "\u00E9" as one character either
    // way, so NFD-encoded paste input (a real artifact from some sources)
    // would otherwise inflate the character count for text that looks
    // identical on screen.
    const raw = String(text ?? '').normalize('NFC').replace(INVISIBLE_RE, '');
    const trimmed = raw.trim();

    // Una palabra lleva al menos una letra o cifra: un guion o apóstrofo suelto («a - b»,
    // «- Hola» como raya de diálogo) no cuenta, igual que en las demás herramientas.
    const words = trimmed ? (trimmed.match(/[\p{L}\p{N}'’-]+/gu) || []).filter(w => HAS_LETTER_OR_DIGIT.test(w)) : [];
    const wordCount = words.length;

    // El ZWJ (U+200D) se quitó arriba para no partir palabras, pero une los emojis compuestos
    // (👨‍👩‍👧): para los caracteres se conserva y el segmentador lo une al anterior.
    const forChars = String(text ?? '').normalize('NFC').replace(/[​‌﻿]/g, '');
    const charsWithSpaces = visibleLength(forChars);
    const charsNoSpaces = visibleLength(forChars.replace(/\s/g, ''));

    // Una frase = una racha de .!?… precedida de algo que no lo sea. Patrón lineal:
    // `[^.!?…]+[.!?…]+` reintentaba desde cada posición y un texto largo sin puntuación final
    // (un poema, subtítulos, 80.000 caracteres) tardaba segundos y congelaba la página.
    const sentenceCount = trimmed ? Math.max((trimmed.match(/[^.!?…][.!?…]+/gu) || []).length, 1) : 0;

    const paragraphs = trimmed ? trimmed.split(/\n\s*\n+/).map(p => p.trim()).filter(Boolean) : [];
    const paragraphCount = paragraphs.length;

    const avgWordLength = wordCount ? words.reduce((sum, w) => sum + w.length, 0) / wordCount : 0;
    const avgWordsPerSentence = sentenceCount ? wordCount / sentenceCount : 0;
    const avgWordsPerParagraph = paragraphCount ? wordCount / paragraphCount : 0;

    const readingMinutes = wordCount / READING_WPM;

    return {
      wordCount,
      charsWithSpaces,
      charsNoSpaces,
      sentenceCount,
      paragraphCount,
      avgWordLength,
      avgWordsPerSentence,
      avgWordsPerParagraph,
      readingMinutes,
    };
  }

  function formatReadingTime(minutes) {
    if (minutes < 1) return '< 1 min';
    const whole = Math.round(minutes);
    if (whole < 60) return `${whole} min`;
    const h = Math.floor(whole / 60);
    const m = whole % 60;
    return m ? `${h} h ${m} min` : `${h} h`;
  }

  return { count, formatReadingTime, READING_WPM };
});
