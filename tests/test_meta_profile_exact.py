"""El filtro PowerShell real conserva perfiles que solo comparten un prefijo."""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import meta_web


@unittest.skipUnless(os.name == 'nt', 'Filtro de procesos exclusivo de Windows')
class ExactProfileTests(unittest.TestCase):
    def test_exact_quoted_profile_and_prefix_collision(self):
        profile = str(Path("perfil con espacio y 'apostrofo").resolve())
        execute = Mock(return_value=SimpleNamespace(stdout=''))
        with patch.dict(os.environ, {'META_EDGE_PROFILE': profile}):
            meta_web.matar_perfil(9229, ejecutar=execute)
        script = execute.call_args.args[0][-1]
        rows = []
        for pid, suffix in [(101, ''), (102, '-otro'), (103, '/hijo')]:
            command = ('msedge.exe "--user-data-dir=' + profile + suffix + '" --no-first-run').replace("'", "''")
            rows.append("[pscustomobject]@{ProcessId=" + str(pid) + ";CommandLine='" + command + "'}")
        # Sustitutos locales: el filtro es el real, pero nunca se consultan ni cierran procesos.
        prelude = ('function Get-CimInstance { ' + ';'.join(rows) + ' }; '
                   'function Stop-Process { param($Id,[switch]$Force,$ErrorAction) }; ')
        result = subprocess.run(['powershell', '-NoProfile', '-Command', prelude + script],
                                capture_output=True, text=True, timeout=30, check=True)
        self.assertEqual(result.stdout.split(), ['101'])


if __name__ == '__main__':
    unittest.main()
