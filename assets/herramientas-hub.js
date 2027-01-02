(() => {
  const botones = [...document.querySelectorAll('[data-filter]')];
  const tarjetas = [...document.querySelectorAll('[data-tool]')];
  const secciones = [...document.querySelectorAll('[data-tool-section]')];
  const cuenta = document.querySelector('[data-tool-count]');
  const busca = document.querySelector('[data-tool-search]');
  const vacio = document.querySelector('[data-tool-empty]');
  if (!botones.length || !tarjetas.length) return;
  const llano = texto => texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const textos = new Map(tarjetas.map(tarjeta => [tarjeta, llano(tarjeta.textContent)]));
  let filtro = 'all';

  function aplicar() {
    const palabras = llano(busca?.value || '').split(/\s+/).filter(Boolean);
    let visibles = 0;
    secciones.forEach(seccion => {
      let quedan = 0;
      seccion.querySelectorAll('[data-tool]').forEach(tarjeta => {
        const sale = (filtro === 'all' || seccion.dataset.grupo === filtro)
          && palabras.every(palabra => textos.get(tarjeta).includes(palabra));
        tarjeta.hidden = !sale;
        if (sale) quedan++;
      });
      seccion.hidden = !quedan;
      visibles += quedan;
    });
    botones.forEach(boton => boton.setAttribute('aria-pressed', String(boton.dataset.filter === filtro)));
    if (vacio) vacio.hidden = visibles > 0;
    if (cuenta) cuenta.textContent = `${visibles} ${visibles === 1 ? 'herramienta' : 'herramientas'}`;
  }

  botones.forEach(boton => boton.addEventListener('click', () => {
    filtro = boton.dataset.filter;
    if (busca) busca.value = '';
    aplicar();
  }));
  // Buscar es buscar en todas: con una pastilla puesta, «calendario» no saldría y parecería que no existe.
  busca?.addEventListener('input', () => {
    if (busca.value.trim()) filtro = 'all';
    aplicar();
  });
  // Al volver atrás, el navegador puede devolver el campo ya escrito.
  if (busca?.value) aplicar();
})();
