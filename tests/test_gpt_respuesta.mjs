import assert from 'node:assert/strict';
import {respuestaCompleta} from '../scripts/gpt-respuesta.mjs';
// Antes: una respuesta de prosa breve acabada nunca salía del bucle de 25 min.
assert(respuestaCompleta('ChatGPT dijo: Cambios comprobados.', true));
assert(!respuestaCompleta('ChatGPT dijo: Cambios comprobados.', false));
assert(!respuestaCompleta('ChatGPT dijo:  ', true));
assert(respuestaCompleta('ChatGPT dijo: {"libros":[]}', false));
assert(!respuestaCompleta('ChatGPT dijo: {"libros":[', false));
console.log('PASS gpt-respuesta: prosa breve terminada, incompleta, vacía y JSON');
