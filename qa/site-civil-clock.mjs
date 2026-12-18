const SITE_TIME_ZONE='Europe/Madrid';

export function siteCivilDate(value=new Date()){
  const instant=value instanceof Date?value:new Date(value);
  if(Number.isNaN(instant.getTime())) return null;
  const parts=Object.fromEntries(
    new Intl.DateTimeFormat('en-US',{
      timeZone:SITE_TIME_ZONE,
      year:'numeric',
      month:'2-digit',
      day:'2-digit',
    }).formatToParts(instant).filter(part=>part.type!=='literal').map(part=>[part.type,part.value]),
  );
  return `${parts.year}-${parts.month}-${parts.day}`;
}

// Día contra el que se audita lo publicado. El despliegue sella el día de Madrid con el que construyó (/version.json
// «hoy») y rehace con él lo que depende del día (radar incluido). Auditar contra el reloj real hace fallar la auditoría
// cuando la medianoche cae entre el despliegue y la auditoría, aunque lo publicado sea correcto para su día
// (17/12: «diversidad-entre-piratas-2026: expired 2026-12-17»). La frescura sigue vigilada: lo publicado no puede ser
// de un día futuro ni de hace más de uno (el cambio de día de las 00:05 de Madrid tiene que haberse desplegado).
export function releaseAuditDay(hoy,now=new Date()){
  const real=siteCivilDate(now);
  if(hoy===undefined||hoy===null||hoy==='') return real;
  if(!/^\d{4}-\d{2}-\d{2}$/.test(String(hoy))||Number.isNaN(Date.parse(`${hoy}T00:00:00Z`))) throw new Error(`version.json sin día válido: ${hoy}`);
  const lag=(Date.parse(`${real}T00:00:00Z`)-Date.parse(`${hoy}T00:00:00Z`))/86400000;
  if(!(lag>=0&&lag<=1)) throw new Error(`lo publicado es del día ${hoy} y hoy en Madrid es ${real}: el cambio de día no se desplegó`);
  return String(hoy);
}

export { SITE_TIME_ZONE };
