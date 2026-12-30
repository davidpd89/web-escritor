"""Escritura única de data/content-registry.json: una entrada por línea.

Con `indent=2` cada entrada ocupaba unas quince líneas y el fichero llegó a 57,7 MB (30/12/2026): GitHub avisa a
partir de 50 MB y rechaza a los 100. Con una entrada por línea baja a 45 MB y un cambio se ve en el diff como una
sola línea por página. Lo escriben el catálogo y el Atlas; los dos pasan por aquí para no deshacerse el formato.
"""
import json


def serializar(registro: dict) -> str:
    def valor(clave, contenido):
        if clave == 'entries' and contenido:
            return '[\n' + ',\n'.join(json.dumps(e, ensure_ascii=False, separators=(',', ':')) for e in contenido) + '\n  ]'
        return json.dumps(contenido, ensure_ascii=False, indent=2).replace('\n', '\n  ')

    partes = [f'  {json.dumps(k, ensure_ascii=False)}: {valor(k, v)}' for k, v in registro.items()]
    return '{\n' + ',\n'.join(partes) + '\n}\n'
