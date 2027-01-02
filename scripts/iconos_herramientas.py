"""Icono propio de cada herramienta: trazo de 24x24, sin ficheros externos.

Lo usan el índice (build-tools-hub.py) y la cabecera de cada herramienta. La clave es el `slug` de
data/tools-hub.json; una herramienta sin icono hace fallar la construcción en vez de salir con un hueco.
"""

TRAZOS = {
    "manuscrito-analisis": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M9.5 17v-3M12 17v-6M14.5 17v-4"/>',
    "dialogo": '<path d="M4 5h11v8H9l-3 3v-3H4z"/><path d="M18 9h2v8h-2v3l-3-3h-4"/>',
    "dialogo-convenciones": '<path d="M4 7h7M4 12h4M4 17h6"/><path d="m12 14 3 3 6-7"/>',
    "legibilidad": '<path d="M2.5 12S6 6 12 6s9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6z"/><circle cx="12" cy="12" r="2.6"/>',
    "repeticiones": '<rect x="4" y="4" width="11" height="11" rx="2"/><path d="M19 9v9a2 2 0 0 1-2 2H8"/><path d="M7.5 8h4M7.5 11h4"/>',
    "variedad-lexica": '<path d="m3 17 4-10 4 10M4.3 14h5.4"/><path d="M14 7h7M14 12h7M14 17h4"/>',
    "contador-palabras": '<path d="M9 4 7 20M17 4l-2 16M4 9h16M3.5 15h16"/>',
    "limpiador-manuscritos": '<path d="m14 4 6 6-8 8H8l-4-4z"/><path d="m9 9 6 6M4 21h16"/>',
    "personajes-matriz": '<circle cx="6" cy="7" r="2.6"/><circle cx="18" cy="7" r="2.6"/><circle cx="12" cy="18" r="2.6"/><path d="M8.6 7h6.8M7.3 9.3l3.3 6.4M16.7 9.3l-3.3 6.4"/>',
    "nombres-personajes": '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="8.5" cy="11" r="2"/><path d="M5.5 16c.6-1.6 1.7-2.3 3-2.3s2.4.7 3 2.3M14.5 10h4M14.5 14h4"/>',
    "distribucion-pov": '<path d="M4 6h9M16 6h4M4 12h4M11 12h9M4 18h12M19 18h1"/>',
    "metadatos-libro": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 8.5h18"/><path d="M7 12h4v4.5H7zM14 12.5h4M14 16h3"/>',
    "json-ld-escritores": '<path d="M8 4c-3 0-1 7-4 8 3 1 1 8 4 8M16 4c3 0 1 7 4 8-3 1-1 8-4 8"/><path d="M12 9v.01M12 15v.01"/>',
    "auditor-pagina-libro": '<path d="M12 20H6V4h9l3 3v4"/><circle cx="15.5" cy="15.5" r="3"/><path d="m18 18 3 3M9 9h5M9 12.5h2.5"/>',
    "kit-prensa-escritores": '<rect x="3" y="7.5" width="18" height="12" rx="2"/><path d="M9 7.5V5h6v2.5M3 12.5h18M12 11v3"/>',
    "tarjeta-estoy-leyendo": '<path d="M12 7c-2-1.6-4.5-2-8-2v13c3.5 0 6 .4 8 2 2-1.6 4.5-2 8-2V5c-3.5 0-6 .4-8 2zM12 7v13"/>',
    "eventos-ics": '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M8.5 3v4M15.5 3v4M12 12.5v5M9.5 15h5"/>',
    "tiempo-lectura-voz-alta": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3M9 21h6"/>',
    "club-sesion": '<circle cx="9" cy="8.5" r="3"/><path d="M3 19c.5-3.6 2.8-5.5 6-5.5s5.5 1.9 6 5.5M15.5 5.8a3 3 0 0 1 0 5.4M17.5 14c2 .7 3.2 2.4 3.5 5"/>',
    "entrevista-familiar": '<path d="M4 5h16v11h-7l-4 4v-4H4z"/><path d="M10 8.8c.3-1 1-1.4 2-1.4 1.2 0 2 .7 2 1.6 0 1.3-2 1.4-2 2.8M12 13.6v.01"/>',
    "ficha-objeto-heredado": '<path d="M5 20V9l7-5 7 5v11z"/><path d="M12 16.5c-2.2-1.5-3.3-2.7-3.3-4a1.7 1.7 0 0 1 3.3-.6 1.7 1.7 0 0 1 3.3.6c0 1.3-1.1 2.5-3.3 4z"/>',
    "tipo-lector": '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
    "_concursos": '<path d="M8 4h8v5a4 4 0 0 1-8 0zM8 5.5H4.5c0 3 1.3 4.5 3.7 4.7M16 5.5h3.5c0 3-1.3 4.5-3.7 4.7M12 13v4M8.5 20h7"/>',
    "_editoriales": '<path d="M5 4h4v16H5zM9 7h4v13H9zM14.3 7.6l3.8-1 3 12.6-3.8 1z"/>',
    "_candado": '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5M12 14.5v2"/>',
}


def icono(clave, clase="hta-icono"):
    """El dibujo es decorativo: el nombre de la herramienta va siempre escrito al lado."""
    if clave not in TRAZOS:
        raise ValueError(f"falta el icono de la herramienta {clave!r} en scripts/iconos_herramientas.py")
    return (
        f'<svg class="{clase}" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" '
        f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
        f"{TRAZOS[clave]}</svg>"
    )
