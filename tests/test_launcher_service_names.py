"""No function of launcher_service binds a name of the module's own functions or imports.

A local `catalogue = ...` in main() made Python treat `catalogue` as local in all of main(), so the Builds page's
`catalogue(edition)` call failed with UnboundLocalError."""
import ast
from pathlib import Path
import unittest


class ServiceNameTests(unittest.TestCase):
    def test_no_local_shadows_a_module_function_or_import(self):
        tree = ast.parse((Path(__file__).resolve().parents[1] / 'scripts/launcher_service.py').read_text())
        top = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        top |= {a.asname or a.name.split('.')[0] for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        for function in (n for n in tree.body if isinstance(n, ast.FunctionDef)):
            bound = set()
            for node in ast.walk(function):
                targets = node.targets if isinstance(node, ast.Assign) else \
                    [node.target] if isinstance(node, (ast.AugAssign, ast.AnnAssign, ast.For, ast.comprehension)) else []
                for target in targets:
                    bound |= {t.id for t in ast.walk(target) if isinstance(t, ast.Name)}
            with self.subTest(function=function.name):
                self.assertEqual(bound & top, set())


if __name__ == '__main__':
    unittest.main()
