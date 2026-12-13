// Los controles del turno permiten reconocer prosa breve ya terminada.
export function respuestaCompleta(texto, terminada=false) {
  const contenido=texto.replace(/^ChatGPT dijo:\s*/, '').trim();
  return Boolean(contenido) && (terminada || contenido.length>1500 || /"(?:libros|issues)"[\s\S]*\]\s*\}/.test(contenido));
}
