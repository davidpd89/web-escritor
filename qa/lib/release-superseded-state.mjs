import fs from 'node:fs';
import path from 'node:path';

// Estado SUPERSEDED del runner (ADR 0004): un fichero en RUNNER_TEMP por SHA auditado. No es un fichero del repo,
// por eso vive aquí y no en las auditorías production-*.mjs (que solo leen el repo con readPublished).

// Solo hex de un SHA: el valor viene de la API o de un fichero y acaba en logs y en el resumen del job.
export function cleanSha(value){
  return String(value||'').toLowerCase().replace(/[^0-9a-f]/g,'').slice(0,40);
}

function stateFile(expected){
  const dir=process.env.RUNNER_TEMP;
  return dir?path.join(dir,`release-superseded-${cleanSha(expected)}`):'';
}

export function rememberedTip(expected){
  const file=stateFile(expected);
  if(!file||!fs.existsSync(file)) return '';
  try{return cleanSha(fs.readFileSync(file,'utf8'))}catch{return ''}
}

export function rememberTip(expected,tip){
  const file=stateFile(expected);
  if(file) try{fs.writeFileSync(file,cleanSha(tip))}catch{}
}

// Marcador que no apareció dentro del plazo de espera: otro fichero por SHA en RUNNER_TEMP, para que los pasos
// siguientes del mismo job no repitan la espera de varios minutos (12 auditorías x 5 min agotarían el job).
function unavailableFile(expected){
  const dir=process.env.RUNNER_TEMP;
  return dir?path.join(dir,`release-unavailable-${cleanSha(expected)}`):'';
}

export function rememberedUnavailable(expected){
  const file=unavailableFile(expected);
  if(!file||!fs.existsSync(file)) return '';
  try{return fs.readFileSync(file,'utf8').slice(0,200)}catch{return ''}
}

export function rememberUnavailable(expected,detail){
  const file=unavailableFile(expected);
  if(file) try{fs.writeFileSync(file,String(detail||'unavailable').replace(/[^\w .:/()-]/g,'_').slice(0,200))}catch{}
}
