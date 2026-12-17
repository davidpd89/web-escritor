## Summary

Qué cambia y por qué, en dos o tres frases.

- **Causa:** (si arregla un fallo) la causa raíz y la clase de fallo, no solo el caso.
- **ADR:** (si cambia arquitectura) `docs/decisiones/NNNN-...md`; si no, «no aplica».
- **Lección:** entrada de `config/lecciones/<id>.json` con su control, o «no aplica».

## Evidence

Tests de lo tocado ejecutados en local (comando y resultado) y runs de Actions relevantes. Un run lanzado no es
un run aprobado.

## Merge Danger

Qué puede romper al fusionar (carga nocturna, despliegue, datos, otras PR abiertas) y cómo se revierte.
