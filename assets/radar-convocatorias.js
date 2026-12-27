/* Concursos literarios. Los filtros, el orden y la paginación son los del catálogo (reading-catalogue.js); aquí queda
   lo propio: las fechas en hora de Madrid, el estado de cada tarjeta al día aunque la página lleve abierta desde ayer
   y la analítica de los enlaces a las bases. */
(() => {
  'use strict';

  const MS_DAY = 86400000;
  const SITE_TIME_ZONE = 'Europe/Madrid';

  const parseCivil = (value) => {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(value || ''));
    if (!match) return null;
    const [year, month, day] = match.slice(1).map(Number);
    const stamp = Date.UTC(year, month - 1, day);
    const check = new Date(stamp);
    if (check.getUTCFullYear() !== year || check.getUTCMonth() !== month - 1 || check.getUTCDate() !== day) return null;
    return { year, month, day, stamp };
  };

  const siteCivilDate = (value = new Date()) => {
    const instant = value instanceof Date ? value : new Date(value);
    if (Number.isNaN(instant.getTime())) return null;
    const parts = Object.fromEntries(
      new Intl.DateTimeFormat('en-US', { timeZone: SITE_TIME_ZONE, year: 'numeric', month: '2-digit', day: '2-digit' })
        .formatToParts(instant).filter((part) => part.type !== 'literal').map((part) => [part.type, part.value]),
    );
    return parseCivil(`${parts.year}-${parts.month}-${parts.day}`);
  };

  const todayCivil = () => parseCivil(window.__DP_RADAR_TODAY__) || siteCivilDate(new Date());

  const between = (from, to) => {
    const start = typeof from === 'string' ? parseCivil(from) : from;
    const end = typeof to === 'string' ? parseCivil(to) : to;
    return start && end ? Math.round((end.stamp - start.stamp) / MS_DAY) : null;
  };
  const daysUntil = (deadline, today) => between(today, deadline);
  const daysSince = (verifiedAt, today) => between(verifiedAt, today);

  window.DPRadarDates = Object.freeze({ parseCivil, siteCivilDate, daysUntil, daysSince, SITE_TIME_ZONE });

  const items = [...document.querySelectorAll('[data-radar-item]')];
  if (!items.length) return;

  const emit = (event, detail = {}) => document.dispatchEvent(new CustomEvent('dp:analytics', { detail: { event, ...detail } }));
  document.addEventListener('click', (event) => {
    const source = event.target.closest?.('[data-radar-source]');
    if (source) emit('radar_source_click', { opportunity_type: source.dataset.radarSourceType || 'unknown' });
    if (event.target.closest?.('[data-radar-calendar]')) emit('radar_calendar_click');
  });

  let today = null;
  const refresh = () => {
    const current = todayCivil();
    if (!current || current.stamp === today?.stamp) return;
    today = current;
    items.forEach((item) => {
      const status = item.querySelector('[data-radar-status]');
      const remaining = daysUntil(item.dataset.cierre, today);
      if (!status || remaining === null) return;
      item.dataset.radarClosed = String(remaining < 0);
      status.textContent = remaining < 0 ? 'Cerrado' : status.dataset.abierto || (remaining === 0 ? 'Cierra hoy' : 'Abierto');
    });
  };
  // Una pestaña que se queda abierta o que se recupera al volver atrás tampoco puede anunciar un plazo que ya pasó.
  setInterval(refresh, 60000);
  document.addEventListener('visibilitychange', refresh);
  window.addEventListener('pageshow', refresh);
  refresh();
})();
