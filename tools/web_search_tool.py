import requests
import os
from langchain.tools import tool
from dotenv import load_dotenv

from core.utils import clean_image_search_output, clean_search_results, clean_web_search_output

load_dotenv()  # Charge les variables d'environnement depuis le fichier .env
SERPER_API_KEY = os.getenv('SERPER_API_KEY')  # Récupère la clé API SERPER


@tool
def search_image(query: str, country: str = "bj", language: str = "fr", data_range: str = "", page: int = 1) -> str:
    """
    Effectue une recherche d'images sur le Web via l'API Serper.dev et retourne les résultats.

    Args:
        query (str): Les mots-clés ou le sujet des images à rechercher.
        country (str): Le code pays (ISO 2 lettres) pour cibler la recherche (par défaut "bj").
        language (str): La langue de la recherche (par défaut "fr").
        data_range (str): La plage temporelle pour filtrer les images. 
                          Valeurs autorisées : 'past_hour', 'past_day', 'past_week', 'past_month', 'past_year' (par défaut "").
        page (int): Le numéro de page des résultats à récupérer (par défaut 1).

    Returns:
        str: La liste des images trouvées (titres, sources, URLs) sous forme de texte.
    """

    url = "https://google.serper.dev/images"

    payload = {
        "q": query,
        "gl": country,
        "hl": language,
        "tbs": f"qdr:{data_range.replace('past_', '')[0] if data_range else ''}",
        "page": page
    }
    headers = {
        'X-API-KEY': SERPER_API_KEY,
        'Content-Type': 'application/json'
    }

    response = requests.request("POST", url, headers=headers, json=payload)

    return clean_image_search_output(response.text)


@tool
def search_info(query: str, country: str = "bj", language: str = "fr", data_range: str = "", page: int = 1) -> str:
    """
    Effectue une recherche sur le web en utilisant l'API de SerpApi et retourne les résultats.

    Args:
        query (str): La requête de recherche.
        country (str): Le code du pays pour la recherche (par défaut "bj").
        language (str): La langue des résultats (par défaut "fr").
        data_range (str): La plage de dates pour filtrer les résultats. Valeurs acceptées: past_hour, past_day, past_week, past_month, past_year (par défaut "").
        page (int): Le numéro de page des résultats à récupérer (par défaut 1).

    Returns:
        str: Les résultats de la recherche sous forme de texte.
    """

    url = "https://google.serper.dev/search"

    payload = {
        "q": query,
        "gl": country,
        "hl": language,
        "tbs": f"qdr:{data_range.replace('past_', '')[0] if data_range else ''}",
        "page": page
    }
    headers = {
        'X-API-KEY': SERPER_API_KEY,
        'Content-Type': 'application/json'
    }

    response = requests.request("POST", url, headers=headers, json=payload)

    return clean_search_results(response.text)


@tool
def explore_specific_url(target_url: str, include_markdown: bool = False) -> str:
    """
    Explore un site web spécifique et retourne le contenu de la page.

    Args:
        target_url (str): L'URL du site web à explorer.
        include_markdown (bool): Indique si le contenu doit être retourné en Markdown.

    Returns:
        str: Le contenu de la page web sous forme de texte.
    """

    url = "https://scrape.serper.dev"

    payload = {
        "url": target_url,
        "includeMarkdown": include_markdown
    }
    headers = {
        'X-API-KEY': SERPER_API_KEY,
        'Content-Type': 'application/json'
    }

    response = requests.request("POST", url, headers=headers, json=payload)

    return clean_web_search_output(response.text)


@tool
def reverse_image_search(image_id: str, gl: str = "bj", hl: str = "fr", max_results: int = 5) -> str:
    """
    Effectue une recherche visuelle inversée (Google Lens) à partir de l'ID d'une image stockée en BDD.
    Utilise cet outil pour identifier un objet, un produit, un monument, une plante, un logo ou trouver des sources/images similaires sur le Web.

    Args:
        image_id (str): L'identifiant unique (ID) de l'image reçue dans la conversation et sauvegardée.
        gl (str): Code pays ISO à 2 lettres pour cibler la recherche (ex: 'bj' pour Bénin, 'fr' pour France).
        hl (str): Code langue pour les résultats (ex: 'fr' pour Français, 'en' pour Anglais).
        max_results (int): Nombre maximum de résultats visuels à retourner (par défaut 5).

    Returns:
        str: Liste des résultats pertinents avec titres, sources web et marqueurs d'images [SEND_IMAGE_URL:...].
    """

    url = "https://google.serper.dev/lens"

    from core.functions import get_image_bytes_from_db, upload_temp_image

    raw_bytes = get_image_bytes_from_db(image_id)

    if not raw_bytes:
        return "Impossible de charger l'image depuis la base de données."
    image_url = upload_temp_image(raw_bytes)

    if not image_url:
        return "Erreur lors du téléchargement de l'image."

    payload = {
        "url": image_url,
        "gl": gl,
        "hl": hl
    }
    headers = {
        'X-API-KEY': SERPER_API_KEY,
        'Content-Type': 'application/json'
    }

    response = requests.request("POST", url, headers=headers, json=payload)

    data = response.json()

    organic = data.get("organic", [])
    if not organic:
        return "Aucun résultat visuel trouvé."

    output = ["📌 *RÉSULTATS DE LA RECHERCHE VISUELLE* :\n"]
    count = 0

    for item in organic:
        img_url = item.get("imageUrl", "")
        # Filtrage des protocoles non supportés
        if not img_url or img_url.startswith("x-raw-image"):
            continue

        count += 1
        output.append(f"🔹 *{count}. {item.get('title', 'Image')}*")
        output.append(f"   Source : {item.get('source')} ({item.get('link')})")
        output.append(f"[SEND_IMAGE_URL:{img_url}]\n")

        if count >= max_results:
            break

    return "\n".join(output)
