---
estado: "[x]"
prioridad: "normal"
tarea: "x1: builds pesados locales sin cerrojo (dos worktrees saturan RAM; pre-push >20 min por test_git_rutas_nul que materializaba). Arreglo: scripts/cerrojo_build_pesado.py + tope calculado en antes_de_push + test sin materializar"
pr: "#2441"
---
x1: builds pesados locales sin cerrojo (dos worktrees saturan RAM; pre-push >20 min por test_git_rutas_nul que materializaba). Arreglo: scripts/cerrojo_build_pesado.py + tope calculado en antes_de_push + test sin materializar
  - 23/12: verificado: cerrojo_build_pesado.py en main y en uso real (cerrojo tomado por otro worktree con materializar_generados); test_cerrojo_build_pesado pasa.
