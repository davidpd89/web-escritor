// Los controles del turno permiten reconocer prosa breve ya terminada.
export function respuestaCompleta(texto, terminada=false) {
  const contenido=texto.replace(/^ChatGPT dijo:\s*/, '').trim();
  return Boolean(contenido) && (terminada || contenido.length>1500 || /"(?:libros|issues)"[\s\S]*\]\s*\}/.test(contenido));
}

// Cuántas veces sale en la página el principio de una pregunta: sirve para saber si de verdad entró en el chat.
export function vecesEn(pagina, pregunta) {
  const plano = (t) => t.replace(/\s+/g, ' ').trim();
  const inicio = plano(pregunta).slice(0, 50);
  return inicio ? plano(pagina).split(inicio).length - 1 : 0;
}
