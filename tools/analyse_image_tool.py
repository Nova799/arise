import base64
import logging
import os
from dotenv import load_dotenv
from langchain_core.tools import tool
import ollama

load_dotenv()
logger = logging.getLogger(__name__)

# 1. Configuration des serveurs et modèles
MAIN_HOST = os.getenv("MODEL_BASE_URL")
LOCAL_HOST = "http://localhost:11434"

MODEL_NAME = os.getenv("MODEL_NAME")
RESCUE_MODEL_NAME = os.getenv("RESCUE_MODEL_NAME")

VISION_MODEL_NAME = os.getenv("VISION_MODEL_NAME")

# Stratégie de secours : (Serveur, Modèle)
TRY_CONFIGS = []

# Option 1 : Serveur distant (Kaggle) avec le modèle principal
if MAIN_HOST:
    TRY_CONFIGS.append((MAIN_HOST, VISION_MODEL_NAME))

# Option 2 : Serveur local avec le modèle principal
# TRY_CONFIGS.append((LOCAL_HOST, MODEL_NAME))

# Option 3 : Serveur local avec le modèle de secours (Rescue)
TRY_CONFIGS.append((LOCAL_HOST, VISION_MODEL_NAME))


@tool
def analyze_image_tool(image_id: str, query: str) -> str:
    """Analyse une image stockée en BDD (via son image_id) pour répondre à une question ou extraire du texte.

    Args:
        image_id: L'identifiant unique (ID) de l'image reçue.
        query: La question précise ou l'instruction d'analyse à exécuter sur l'image.

    Returns:
        str: Résultat de l'analyse visuelle.
    """
    from core.functions import get_image_bytes_from_db

    raw_bytes = get_image_bytes_from_db(image_id)
    if not raw_bytes:
        return f"Erreur : Aucune image trouvée en base pour l'ID '{image_id}'."

    last_error = None

    image_base64 = base64.b64encode(raw_bytes).decode("utf-8")

    # 2. Boucle de tentative à travers la cascade (Host, Modèle)
    for host, model in TRY_CONFIGS:
        try:
            logger.info(
                f"Tentative d'analyse visuelle sur {host} avec le modèle '{model}'...")
            client = ollama.Client(host=host)

            response = client.chat(
                model=model,
                messages=[
                    {
                        "role": "user",
                        "content": f"Analyse cette image et réponds précisément à : {query}",
                        "images": [image_base64],
                    }
                ],
            )
            # Succès : on retourne immédiatement la réponse du modèle actif
            return response["message"]["content"]

        except Exception as e:
            logger.warning(
                f"Échec sur {host} avec '{model}' : {e}"
            )
            last_error = e

    # 3. Échec global si toutes les tentatives ont échoué
    return f"Erreur : Impossible d'analyser l'image (tous les serveurs et modèles de secours ont échoué). Détail : {last_error}"
