import ast

FORBIDDEN_MODULES = {
    "os", "sys", "subprocess", "shutil", "socket",
    "pty", "commands", "ctypes", "pathlib", "requests"
}

FORBIDDEN_BUILTINS = {
    "eval", "exec", "open", "__import__", "compile"
}


def is_code_safe(code: str) -> tuple[bool, str]:
    """Vérifie la sécurité du code via analyse AST."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return False, f"Erreur de syntaxe : {e}"

    for node in ast.walk(tree):
        # Bloque 'import os', 'import subprocess', etc.
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split('.')[0] in FORBIDDEN_MODULES:
                    return False, f"Module interdit détecté : {alias.name}"

        # Bloque 'from os import path'
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.module.split('.')[0] in FORBIDDEN_MODULES:
                return False, f"Importation depuis un module interdit : {node.module}"

        # Bloque les appels aux builtins dangereux comme open(), eval()
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_BUILTINS:
                return False, f"Fonction système interdite : {node.func.id}"

    return True, "Code validé"
