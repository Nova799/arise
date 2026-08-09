import docker
from langchain_core.tools import tool
from core.validator import is_code_safe

docker_client = docker.from_env()


@tool
def execute_python_code(code: str) -> str:
    """
    Exécute du code Python dans un conteneur Isolé (Docker Sandbox).
    Utilise cet outil pour des calculs mathématiques, de la logique pure ou de l'analyse de données (pandas, matplotlib, seaborn, numpy).

    Args:
        code (str): Le code Python à exécuter.

    Returns:
        str: Le résultat ou l'erreur exacte d'exécution.

    Notes:
        - Librairies disponibles : pandas, numpy, matplotlib, seaborn, scipy, requests.
        - Pour les graphiques : ajoute OBLIGATOIREMENT `import matplotlib; matplotlib.use('Agg')` au début du script, enregistre sous `/tmp/nom.png` et affiche `print("[SEND_IMAGE:/tmp/nom.png]")`.
        - Utilise toujours `print()` pour capturer la sortie.
    """

    # 1. Validation de sécurité préalable (AST)
    safe, msg = is_code_safe(code)
    if not safe:
        return f"🚫 Refus de sécurité : {msg}"

    # 2. Nettoyage du code
    cleaned_code = code.strip().removeprefix(
        "```python").removeprefix("```").removesuffix("```").strip()

    # 3. Exécution dans le conteneur éphémère
    try:
        container = docker_client.containers.run(
            image="arise-python-sandbox",
            command=["python", "-c", cleaned_code],
            network_mode="none",
            mem_limit="512m",
            nano_cpus=1000000000,
            volumes={'/tmp': {'bind': '/tmp', 'mode': 'rw'}},
            detach=False,
            remove=True,
            stdout=True,
            stderr=True,
        )

        result = container.decode('utf-8').strip()
        if not result:
            return "⚠️ Code exécuté avec succès mais AUCUNE sortie imprimée. N'oublie pas d'utiliser `print()` pour afficher tes résultats ou le marqueur d'image !"

        return f"✅ RÉSULTAT EXÉCUTION :\n{result}"

    except docker.errors.ContainerError as e:
        error_msg = e.stderr.decode('utf-8').strip() if e.stderr else str(e)

        # --- INJECTION DE CONSEILS DE DÉBOGAGE DYNAMIQUES ---
        hint = ""
        if "DISPLAY" in error_msg or "tkinter" in error_msg or "TclError" in error_msg:
            hint = (
                "\n\n💡 INDICE DE DÉBOGAGE :"
                "\nL'erreur est liée à l'absence d'écran graphique (X11). "
                "\nAjoute impérativement cette ligne au TOUT DÉBUT de ton script :"
                "\n`import matplotlib; matplotlib.use('Agg')`"
            )
        elif "PermissionError" in error_msg:
            hint = "\n\n💡 INDICE DE DÉBOGAGE : Enregistre toujours tes fichiers/images dans le dossier `/tmp/`."
        elif "ModuleNotFoundError" in error_msg:
            hint = "\n\n💡 INDICE DE DÉBOGAGE : Vérifie le nom du module. Seuls pandas, numpy, matplotlib, seaborn, scipy et requests sont installés."

        return f"❌ ERREUR D'EXÉCUTION PYTHON :\n{error_msg}{hint}\n\n👉 Corrige ton code et réessaie."

    except Exception as e:
        return f"❌ ERREUR SYSTÈME DOCKER : {str(e)}"
