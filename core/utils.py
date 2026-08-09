import json


def clean_search_results(raw_json_str: str, max_organic: int = 4) -> str:
    """Transforme le JSON brut de recherche en un résumé textuel ultra-compact."""
    try:
        data = json.loads(raw_json_str) if isinstance(
            raw_json_str, str) else raw_json_str
    except Exception:
        return str(raw_json_str)[:1000]

    output = []

    # 1. Extraction du Knowledge Graph
    kg = data.get("knowledgeGraph", {})
    if kg:
        output.append("[KNOWLEDGE GRAPH]")
        output.append(f"{kg.get('title', '')} ({kg.get('type', '')})")
        if "description" in kg:
            output.append(f"Description: {kg['description']}")

        attrs = kg.get("attributes", {})
        if attrs:
            attr_str = " | ".join([f"{k}: {v}" for k, v in attrs.items()])
            output.append(f"Détails: {attr_str}")
        output.append("")

    # 2. Extraction des résultats organiques clés
    organic = data.get("organic", [])
    if organic:
        output.append("[RÉSULTATS WEB]")
        for item in organic[:max_organic]:
            title = item.get("title", "")
            link = item.get("link", "")
            snippet = item.get("snippet", "")
            output.append(f"• {title} ({link})\n  {snippet}")

    return "\n".join(output)


def clean_web_search_output(raw_response: str | dict, max_chars: int = 1800) -> str:
    """Nettoyeur universel pour Serper Search, Serper Scrape et texte brut."""
    if isinstance(raw_response, str):
        try:
            data = json.loads(raw_response)
        except json.JSONDecodeError:
            return raw_response[:max_chars]
    else:
        data = raw_response

    # CAS 1 : Format Scrape Web (ex: Hacker News, articles) -> présence du champ 'text' ou 'markdown'
    if "text" in data or "markdown" in data:
        content = data.get("text") or data.get("markdown", "")
        # Nettoyage des lignes vides répétitives et espaces superflus
        clean_lines = [line.strip()
                       for line in content.split("\n") if line.strip()]
        result_text = "\n".join(clean_lines)

        if len(result_text) > max_chars:
            return result_text[:max_chars] + "\n... [Contenu tronqué]"
        return result_text

    # CAS 2 : Format Recherche Web (Google Search) -> présence de 'organic'
    elif "organic" in data or "knowledgeGraph" in data:
        parts = []

        # Knowledge Graph
        kg = data.get("knowledgeGraph")
        if kg:
            title = kg.get("title", "")
            desc = kg.get("description", "")
            attrs = kg.get("attributes", {})
            kg_text = f"[KNOWLEDGE GRAPH]\n{title}\nDescription: {desc}"
            if attrs:
                kg_text += "\nDétails: " + \
                    " | ".join([f"{k}: {v}" for k, v in attrs.items()])
            parts.append(kg_text)

        # Résultats organiques (Top 3)
        organic = data.get("organic", [])
        if organic:
            results = ["[RÉSULTATS WEB]"]
            for item in organic[:3]:
                t = item.get("title", "")
                l = item.get("link", "")
                s = item.get("snippet", "").replace("\n", " ")
                results.append(f"• {t}\n  URL: {l}\n  Extrait: {s}")
            parts.append("\n".join(results))

        return "\n\n".join(parts)

    # CAS 3 : Fallback pour toute autre structure JSON inconnue
    return json.dumps(data, ensure_ascii=False)[:max_chars]


def clean_image_search_output(raw_response: str | dict, max_results: int = 5) -> str:
    """
    Formate la réponse brute de l'API Serper (Images ou Web) en un rendu texte
    ultra-compact et directement exploitable par WhatsApp et l'agent.
    """
    if isinstance(raw_response, str):
        try:
            data = json.loads(raw_response)
        except json.JSONDecodeError:
            return raw_response[:1000]
    else:
        data = raw_response

    output = []

    # 1. CAS 1 : Recherche d'images dédiée (endpoint /images -> clé 'images')
    images = data.get("images", [])
    if images:
        output.append("📌 *RÉSULTATS RECHERCHE IMAGES* :\n")
        count = 0
        for item in images:
            title = item.get("title", "Image").strip()
            img_url = item.get("imageUrl", "")
            source_link = item.get("link", "")
            domain = item.get("domain", "")

            # Exclure les protocoles non supportés ou URLs vides
            if not img_url or img_url.startswith("x-raw-image"):
                continue

            count += 1
            output.append(f"🔹 *{count}. {title}* ({domain})")
            if source_link:
                output.append(f"   Source : {source_link}")
            output.append(f"[SEND_IMAGE_URL:{img_url}]\n")

            if count >= max_results:
                break

        return "\n".join(output) if count > 0 else "Aucune image valide trouvée."

    # 2. CAS 2 : Fallback si la recherche retourne du JSON Web standard (organic / knowledgeGraph)
    kg = data.get("knowledgeGraph")
    if kg:
        output.append("[KNOWLEDGE GRAPH]")
        output.append(f"{kg.get('title', '')} ({kg.get('type', '')})")
        if kg.get("imageUrl"):
            output.append(f"[SEND_IMAGE_URL:{kg['imageUrl']}]")
        output.append("")

    organic = data.get("organic", [])
    if organic:
        output.append("[RÉSULTATS WEB]")
        for item in organic[:max_results]:
            t = item.get("title", "")
            l = item.get("link", "")
            s = item.get("snippet", "").replace("\n", " ")
            output.append(f"• {t}\n  URL: {l}\n  Extrait: {s}")

    return "\n".join(output) if output else "Aucun résultat trouvé."
