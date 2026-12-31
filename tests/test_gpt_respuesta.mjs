import assert from 'node:assert/strict';
import {respuestaCompleta, segundosDeCalma, vecesEn} from '../scripts/gpt-respuesta.mjs';
// Antes: una respuesta de prosa breve acabada nunca salía del bucle de 25 min.
assert(respuestaCompleta('ChatGPT dijo: Cambios comprobados.', true));
assert(!respuestaCompleta('ChatGPT dijo: Cambios comprobados.', false));
assert(!respuestaCompleta('ChatGPT dijo:  ', true));
assert(respuestaCompleta('ChatGPT dijo: {"libros":[]}', false));
assert(!respuestaCompleta('ChatGPT dijo: {"libros":[', false));
// 25/12: caja vacía no es pregunta enviada; se cuenta si su principio aparece una vez más en la conversación.
const pregunta = 'Corrige la reseña con estos fallos:\n- apertura de plantilla';
assert.equal(vecesEn('Has dicho: otra cosa', pregunta), 0);
assert.equal(vecesEn('Corrige la  reseña con estos\nfallos: - apertura de plantilla … Corrige la reseña con estos fallos: - apertura de plantilla', pregunta), 2);
assert.equal(vecesEn('lo que sea', ''), 0);
// 31/12: con la respuesta terminada no se dejan pasar 60 s; sin los botones del turno se sigue esperando.
assert.equal(segundosDeCalma('ChatGPT dijo: {"parrafos":["uno"]}', true), 10);
assert.equal(segundosDeCalma('ChatGPT dijo: {"libros":[]}', false), 60);
assert.equal(segundosDeCalma('ChatGPT dijo: {"parrafos":["uno', false), Infinity);
console.log('PASS gpt-respuesta: prosa breve terminada, incompleta, vacía, JSON y pregunta enviada');
