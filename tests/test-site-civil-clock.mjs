import assert from 'node:assert/strict';
import { SITE_TIME_ZONE, releaseAuditDay, siteCivilDate } from '../qa/site-civil-clock.mjs';

assert.equal(SITE_TIME_ZONE,'Europe/Madrid');
assert.equal(siteCivilDate('2026-01-01T23:30:00Z'),'2026-01-02','CET boundary');
assert.equal(siteCivilDate('2026-07-01T22:30:00Z'),'2026-07-02','CEST boundary');
assert.equal(siteCivilDate('2026-07-01T21:30:00Z'),'2026-07-01','CEST pre-boundary');
assert.equal(siteCivilDate('2026-03-29T00:30:00Z'),'2026-03-29','DST spring day remains stable');
assert.equal(siteCivilDate('2026-10-25T00:30:00Z'),'2026-10-25','DST autumn day remains stable');
assert.equal(siteCivilDate('not-a-date'),null,'invalid instant');

// Día de auditoría (17/12/2026, fallo real): desplegado el 17/12 en Madrid y auditado ya el 18/12 a las 00:xx.
const tras=new Date('2026-12-17T23:36:31Z'); // 00:36 del 18/12 en Madrid (CET)
assert.equal(siteCivilDate(tras),'2026-12-18');
assert.equal(releaseAuditDay('2026-12-17',tras),'2026-12-17','lo publicado para el 17/12 se audita con el 17/12');
assert.equal(releaseAuditDay('2026-12-18',tras),'2026-12-18','el despliegue de las 00:05 se audita con su día');
assert.equal(releaseAuditDay(undefined,tras),'2026-12-18','sin version.json, reloj real');
assert.throws(()=>releaseAuditDay('2026-12-16',tras),/no se desplegó/,'dos días de retraso es un fallo real');
assert.throws(()=>releaseAuditDay('2026-12-19',tras),/no se desplegó/,'un día futuro no es válido');
assert.throws(()=>releaseAuditDay('17/12/2026',tras),/sin día válido/);
assert.equal(releaseAuditDay('2026-07-01',new Date('2026-07-01T22:30:00Z')),'2026-07-01','CEST: 00:30 del 02/07 aún se audita con el 01/07');
console.log('PASS JS site civil clock: Europe/Madrid across CET/CEST and DST boundaries');
