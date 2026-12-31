/* La voz del libro: botones de copiar de la guía. */
(() => {
  'use strict';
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
  document.querySelectorAll('[data-copiar]').forEach((boton) => {
    const antes = boton.textContent;
    boton.addEventListener('click', async () => {
      const bien = await copiar(boton.parentElement.querySelector('code').textContent);
      boton.textContent = bien ? 'Copiado' : 'Selecciónalo y cópialo';
      setTimeout(() => { boton.textContent = antes; }, 2500);
    });
  });
})();
