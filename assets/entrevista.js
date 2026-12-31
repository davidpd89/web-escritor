/* La voz del libro: cuestionario y botones de copiar de la guía.
 * El enlace del correo lleva los datos de la persona detrás de «#» (no llegan al servidor). Se leen, se guardan en su
 * navegador y se quitan de la dirección. Lo que escribe tampoco sale de ahí: lo copia y lo pega en su correo. */
(() => {
  'use strict';
  const MARCA = '■';
  const CLAVE = 'entrevista-persona';
  const guardar = (clave, valor) => { try { localStorage.setItem(clave, JSON.stringify(valor)); return true; } catch { return false; } };
  const cargar = (clave) => { try { return JSON.parse(localStorage.getItem(clave)); } catch { return null; } };
  const texto = (valor, largo) => (typeof valor === 'string' ? valor.slice(0, largo) : '');

  const limpiar = (dato) => ({
    n: texto(dato.n, 80), l: texto(dato.l, 160), o: texto(dato.o, 20), i: texto(dato.i, 2500),
    p: (Array.isArray(dato.p) ? dato.p : []).slice(0, 5).map((x) => texto(x, 300)).filter(Boolean),
  });

  const deLaDireccion = () => {
    const m = /^#p=([\w-]+)$/.exec(location.hash);
    if (!m) return null;
    history.replaceState(null, '', location.pathname + location.search);
    try {
      const bytes = Uint8Array.from(atob(m[1].replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
      return limpiar(JSON.parse(new TextDecoder().decode(bytes)));
    } catch { return null; }
  };

  const recibida = deLaDireccion();
  if (recibida) guardar(CLAVE, recibida);
  const persona = recibida || limpiar(cargar(CLAVE) || {});

  const copiar = async (contenido) => {
    try { await navigator.clipboard.writeText(contenido); return true; } catch {
      const area = document.createElement('textarea');
      area.value = contenido;
      area.style.cssText = 'position:fixed;opacity:0';
      document.body.append(area);
      area.select();
      const bien = document.execCommand('copy');
      area.remove();
      return bien;
    }
  };

  const botonesDeCodigo = () => document.querySelectorAll('[data-copiar]').forEach((boton) => {
    const antes = boton.textContent;
    boton.addEventListener('click', async () => {
      const bien = await copiar(boton.parentElement.querySelector('code').textContent);
      boton.textContent = bien ? 'Copiado' : 'Selecciónalo y cópialo';
      setTimeout(() => { boton.textContent = antes; }, 2500);
    });
  });

  const montar = () => {
    botonesDeCodigo();
    const form = document.querySelector('[data-cuestionario]');
    if (!form) return;
    const RESPUESTAS = `entrevista-respuestas:${persona.n}`;
    const aviso = document.querySelector('[data-aviso]');

    if (persona.n) document.querySelector('[data-saludo]').textContent = `${persona.n}, cuéntame ${persona.l ? `«${persona.l}»` : 'tu libro'}`;
    const cita = form.querySelector('[data-presentacion]');
    if (persona.i) { cita.textContent = persona.i; cita.hidden = false; } else form.querySelector('[data-campo="presentacion"]').remove();

    const hueco = form.querySelector('[data-propias]');
    persona.p.forEach((pregunta, n) => {
      const campo = document.createElement('div');
      campo.className = 'solapa-campo solapa-campo--propia';
      campo.dataset.campo = `propia-${n}`;
      campo.dataset.pregunta = pregunta;
      const rotulo = document.createElement('label');
      rotulo.htmlFor = `c-propia-${n}`;
      rotulo.textContent = pregunta;
      const area = document.createElement('textarea');
      Object.assign(area, { id: `c-propia-${n}`, name: `propia-${n}`, rows: 4 });
      campo.append(rotulo, area);
      hueco.append(campo);
    });

    const valores = (nombre) => new FormData(form).getAll(nombre).map((v) => v.trim()).filter(Boolean);
    const respuesta = (campo) => (campo.hidden ? '' : valores(campo.dataset.campo).join('\n'));

    const previas = cargar(RESPUESTAS) || {};
    if (persona.o && !previas.oficio) previas.oficio = [persona.o];
    for (const control of form.elements) {
      const suyos = previas[control.name];
      if (!Array.isArray(suyos)) continue;
      if (control.type === 'radio' || control.type === 'checkbox') control.checked = suyos.includes(control.value);
      else control.value = suyos[0] || '';
    }

    const refrescar = () => {
      const oficio = valores('oficio')[0];
      form.querySelectorAll('[data-oficio]').forEach((c) => { c.hidden = c.dataset.oficio !== oficio; });
      form.querySelectorAll('[data-si]').forEach((c) => { c.hidden = !valores(c.dataset.si).includes(c.dataset.siValor); });
      form.querySelectorAll('.solapa-paso').forEach((paso) => {
        const campos = [...paso.querySelectorAll('[data-campo]')].filter((c) => !c.hidden);
        const hechos = campos.filter(respuesta).length;
        const estado = paso.querySelector('[data-estado]');
        estado.dataset.tiempo ||= estado.textContent;
        estado.textContent = hechos ? `${hechos} de ${campos.length}` : estado.dataset.tiempo;
      });
    };

    const persistir = () => {
      const datos = {};
      new Set([...form.elements].map((c) => c.name).filter(Boolean)).forEach((nombre) => {
        const v = new FormData(form).getAll(nombre).filter(Boolean);
        if (v.length) datos[nombre] = v;
      });
      if (!guardar(RESPUESTAS, datos)) aviso.textContent = 'Este navegador no deja guardar: copia tus respuestas antes de cerrar.';
    };

    const redactar = () => [...form.querySelectorAll('[data-campo]')]
      .map((c) => [c.dataset.pregunta, respuesta(c)]).filter(([, r]) => r)
      .map(([p, r]) => `${MARCA} ${p}\n${r}`).join('\n\n');

    form.addEventListener('input', () => { refrescar(); persistir(); });
    form.addEventListener('submit', (e) => e.preventDefault());

    document.querySelector('[data-copiar-respuestas]').addEventListener('click', async () => {
      const contenido = redactar();
      if (!contenido) { aviso.textContent = 'Todavía no has escrito nada.'; return; }
      const bien = await copiar(contenido);
      const falta = valores('permiso').length ? '' : ' Te falta contestar al permiso, el último apartado.';
      aviso.textContent = (bien ? 'Copiado. Ahora pégalo contestando a mi correo.' : 'No he podido copiarlo: usa «Descargarlas».') + falta;
    });
    document.querySelector('[data-descargar]').addEventListener('click', () => {
      const contenido = redactar();
      if (!contenido) { aviso.textContent = 'Todavía no has escrito nada.'; return; }
      const enlace = document.createElement('a');
      enlace.href = URL.createObjectURL(new Blob([contenido], { type: 'text/plain;charset=utf-8' }));
      enlace.download = 'mis-respuestas.txt';
      enlace.click();
      setTimeout(() => URL.revokeObjectURL(enlace.href), 1000);
      aviso.textContent = 'Descargado. Adjúntalo al contestar a mi correo.';
    });
    document.querySelector('[data-borrar]').addEventListener('click', () => {
      if (!confirm('¿Borrar todo lo que has escrito?')) return;
      form.reset();
      try { localStorage.removeItem(RESPUESTAS); } catch { /* sin almacenamiento no hay nada que borrar */ }
      refrescar();
      aviso.textContent = 'Borrado.';
    });
    refrescar();
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', montar); else montar();
})();
