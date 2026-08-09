from datetime import datetime
import io
from typing import Any, Optional
from zoneinfo import ZoneInfo

import cloudinary
import cloudinary.uploader
from neonize.client import NewClient
from cryptography.fernet import Fernet
import re
import json
import sqlite3
import os
from neonize.events import MessageEv
from langchain.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
import requests
from core.variables import KEY, MAX_IMAGE_DIM, SYSTEM_PROMPT_TEMPLATE

from neonize.utils.enum import MediaType, MediaTypeToMMS

from PIL import Image
import logging

logger = logging.getLogger(__name__)

if not KEY:
    raise ValueError("ENCRYPTION_KEY non configurée !")

cipher = Fernet(KEY.encode())


def extract_text_from_message(event: MessageEv) -> str:
    """
    Extrait le texte d'un message WhatsApp selon son type 
    (texte simple, texte étendu, ou légende de média).
    """
    msg = event.Message
    if not msg:
        return ""

    if msg.conversation:
        return msg.conversation
    elif msg.extendedTextMessage and msg.extendedTextMessage.text:
        return msg.extendedTextMessage.text
    elif msg.imageMessage and msg.imageMessage.caption:
        return msg.imageMessage.caption
    elif msg.videoMessage and msg.videoMessage.caption:
        return msg.videoMessage.caption

    return ""


def get_conversation_history(user_id: str) -> dict:
    """Récupère l'historique sous forme de dict {"messages": [...]}.

    Garantit que chaque élément de la liste est bien un dictionnaire.
    """
    with sqlite3.connect("data/neonize.db", timeout=10.0) as db:
        cursor = db.cursor()
        query = "SELECT message FROM conversations WHERE user_id = ?"
        cursor.execute(query, (user_id,))
        row = cursor.fetchone()

    if row and row[0]:
        try:
            data = json.loads(decrypt_text(row[0]))
            # Sécurité : vérifier que 'messages' contient bien des dicts
            if isinstance(data, dict) and "messages" in data:
                valid_messages = [
                    m for m in data["messages"] if isinstance(m, dict)]
                return {"messages": valid_messages}
        except json.JSONDecodeError:
            pass

    return {"messages": []}


def convert_message_history_to_langchain_format(message_history: dict) -> list:
    """Convertit l'historique JSON en objets LangChain valides."""
    langchain_messages = []
    messages = message_history.get("messages", [])

    for msg in messages:
        if not isinstance(msg, dict):
            continue

        role = msg.get("role")
        content = msg.get("content", "")

        if role == "user":
            langchain_messages.append(HumanMessage(content=content))
        elif role == "assistant":
            # Reconstitution de l'AIMessage avec ses éventuels tool_calls
            tool_calls = msg.get("tool_calls", [])
            langchain_messages.append(
                AIMessage(content=content, tool_calls=tool_calls)
            )
        elif role == "system":
            langchain_messages.append(SystemMessage(content=content))
        elif role == "tool":
            tool_call_id = msg.get("tool_call_id", "call_unknown")
            tool_name = msg.get("name", "unknown_tool")
            langchain_messages.append(
                ToolMessage(
                    content=content,
                    tool_call_id=tool_call_id,
                    name=tool_name,
                )
            )

    return langchain_messages


def convert_langchain_format_to_message_history(
    langchain_messages: list,
) -> dict:
    """Série les objets LangChain en JSON en conservant la structure des tools."""
    message_history = {"messages": []}

    for msg in langchain_messages:
        if isinstance(msg, HumanMessage):
            message_history["messages"].append(
                {"role": "user", "content": msg.content}
            )
        elif isinstance(msg, AIMessage):
            # Extraction des tool_calls s'ils existent
            raw_tool_calls = getattr(msg, "tool_calls", [])
            serialized_tool_calls = []
            for tc in raw_tool_calls:
                if isinstance(tc, dict):
                    serialized_tool_calls.append(tc)

            message_history["messages"].append({
                "role": "assistant",
                "content": msg.content,
                "tool_calls": serialized_tool_calls,
            })
        elif isinstance(msg, SystemMessage):
            message_history["messages"].append(
                {"role": "system", "content": msg.content}
            )
        elif isinstance(msg, ToolMessage):
            message_history["messages"].append({
                "role": "tool",
                "content": msg.content,
                "tool_call_id": getattr(msg, "tool_call_id", "call_unknown"),
                "name": getattr(msg, "name", ""),
            })

    return message_history


def update_conversation_history(user_id: str, new_message: dict):
    """
    Met à jour l'historique des messages pour un utilisateur spécifique.

    Args:
        user_id (str): L'identifiant de l'utilisateur.
        new_message (dict): Le nouveau message à ajouter à l'historique.
    """
    db = sqlite3.connect("data/neonize.db")
    cursor = db.cursor()

    # Récupérer l'historique actuel
    current_history = get_conversation_history(user_id)

    # Ajouter le nouveau message
    current_history["messages"].append(new_message)

    # Mettre à jour la base de données
    update_query = """
        INSERT INTO conversations (user_id, message)
        VALUES (?, ?)
        ON CONFLICT(user_id) DO UPDATE SET message=excluded.message
    """
    cursor.execute(update_query, (user_id, json.dumps(current_history)))

    db.commit()
    db.close()


def save_full_conversation_history(user_id: str, formatted_messages: list, user_key: str, chat_jid: str):
    """Sauvegarde directement la liste complète des messages (dict) pour un utilisateur."""
    history_dict = {"messages": formatted_messages}

    encrypted_content = encrypt_text(json.dumps(history_dict))

    with sqlite3.connect("data/neonize.db", timeout=10.0) as db:
        cursor = db.cursor()
        update_query = """
            INSERT INTO conversations (user_id, message, user_key, chat_jid)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET message=excluded.message
        """
        cursor.execute(
            update_query, (user_id, encrypted_content, user_key, chat_jid))
        db.commit()


def format_for_whatsapp(text: str) -> str:
    """Nettoie et convertit le Markdown standard et le LaTeX vers le formatage natif WhatsApp."""
    if not text:
        return ""

    # --- 1. NETTOYAGE & CONVERSION DU LATEX ---

    # Convertir les fractions : \frac{a}{b} -> (a / b)
    text = re.sub(r"\\frac\{([^}]+)\}\{([^}]+)\}", r"(\1 / \2)", text)

    # Convertir les racines carrées : \sqrt{x} -> √(x)
    text = re.sub(r"\\sqrt\{([^}]+)\}", r"√(\1)", text)

    # Nettoyer les fonctions usuelles : \ln, \cos, \sin, \log, etc.
    text = re.sub(r"\\(ln|log|exp|sin|cos|tan)\b", r"\1", text)

    # Remplacer les symboles LaTeX par des caractères Unicode
    latex_symbols = {
        r"\cdot": "×",
        r"\times": "×",
        r"\div": "÷",
        r"\pi": "π",
        r"\approx": "≈",
        r"\neq": "≠",
        r"\leq": "≤",
        r"\geq": "≥",
        r"\pm": "±",
        r"\infty": "∞",
    }
    for cmd, sym in latex_symbols.items():
        text = text.replace(cmd, sym)

    # Supprimer les délimiteurs LaTeX $$ et $
    text = re.sub(r"\$\$(.*?)\$\$", r"\1", text, flags=re.DOTALL)
    text = re.sub(r"\$(.*?)\$", r"\1", text)

    # --- 2. FORMATAGE MARKDOWN VERS WHATSAPP ---

    # Convertir les titres (## Titre) en MAJUSCULES
    text = re.sub(
        r"^#{1,6}\s*(.+)$",
        lambda m: f"📌 *{m.group(1).upper()}*",
        text,
        flags=re.MULTILINE,
    )

    # Remplacer le double astérisque **gras** par un seul *gras*
    text = re.sub(r"\*\*(.*?)\*\*", r"*\1*", text)

    # Remplacer le souligné Markdown __texte__ par *texte*
    text = re.sub(r"__(.*?)__", r"*\1*", text)

    # Nettoyer les lignes horizontales (--- ou ***)
    text = re.sub(r"^[-*]{3,}$", "───────────────", text, flags=re.MULTILINE)

    return text.strip()


def encrypt_text(text: str) -> str:
    """Chiffre une chaîne de caractères en base64."""
    if not text:
        return ""
    return cipher.encrypt(text.encode("utf-8")).decode("utf-8")


def decrypt_text(token: str) -> str:
    """Déchiffre un token base64 en chaîne originale."""
    if not token:
        return ""
    return cipher.decrypt(token.encode("utf-8")).decode("utf-8")


def delete_agent_messages_locally(client, message_ev, sent_msg_info):
    try:
        chat_jid = message_ev.Info.MessageSource.Chat

        # Uniquement supprimer le message envoyé par le bot
        # Ordre strict : (chat, sender, id)
        if sent_msg_info:
            client.delete_message(
                chat_jid,
                client.me.JID,       # sender en 2e position
                sent_msg_info.ID     # ID (string) en 3e position
            )
    except Exception as e:
        print(f"⚠ Erreur suppression : {e}")


def get_timezone_by_senderalt(message: MessageEv) -> str:
    """
    Récupère le fuseau horaire de l'expéditeur à partir de l'attribut SenderAlt.
    Parcourt les indicatifs téléphoniques internationaux existants.
    Retourne 'UTC' par défaut si non disponible.
    """
    COUNTRY_TIMEZONES = {
        # Afrique
        "20": "Africa/Cairo",        # Égypte
        "211": "Africa/Juba",        # Soudan du Sud
        "212": "Africa/Casablanca",  # Maroc
        "213": "Africa/Algiers",     # Algérie
        "216": "Africa/Tunis",       # Tunisie
        "218": "Africa/Tripoli",     # Libye
        "220": "Africa/Banjul",      # Gambie
        "221": "Africa/Dakar",       # Sénégal
        "222": "Africa/Nouakchott",  # Mauritanie
        "223": "Africa/Bamako",      # Mali
        "224": "Africa/Conakry",     # Guinée
        "225": "Africa/Abidjan",     # Côte d'Ivoire
        "226": "Africa/Ouagadougou",  # Burkina Faso
        "227": "Africa/Niamey",      # Niger
        "228": "Africa/Lome",        # Togo
        "229": "Africa/Porto-Novo",  # Bénin
        "230": "Indian/Mauritius",   # Maurice
        "231": "Africa/Monrovia",    # Libéria
        "232": "Africa/Freetown",    # Sierra Leone
        "233": "Africa/Accra",       # Ghana
        "234": "Africa/Lagos",       # Nigeria
        "235": "Africa/Ndjamena",    # Tchad
        "236": "Africa/Bangui",      # République Centrafricaine
        "237": "Africa/Douala",      # Cameroun
        "238": "Atlantic/Cape_Verde",  # Cap-Vert
        "239": "Africa/Sao_Tome",    # São Tomé-et-Príncipe
        "240": "Africa/Malabo",      # Guinée équatoriale
        "241": "Africa/Libreville",  # Gabon
        "242": "Africa/Brazzaville",  # Congo-Brazzaville
        "243": "Africa/Kinshasa",    # RDC
        "244": "Africa/Luanda",      # Angola
        "245": "Africa/Bissau",      # Guinée-Bissau
        "248": "Indian/Mahe",        # Seychelles
        "249": "Africa/Khartoum",    # Soudan
        "250": "Africa/Kigali",      # Rwanda
        "251": "Africa/Addis_Ababa",  # Éthiopie
        "252": "Africa/Mogadishu",   # Somalie
        "253": "Africa/Djibouti",    # Djibouti
        "254": "Africa/Nairobi",     # Kenya
        "255": "Africa/Dar_es_Salaam",  # Tanzanie
        "256": "Africa/Kampala",     # Ouganda
        "257": "Africa/Bujumbura",   # Burundi
        "258": "Africa/Maputo",      # Mozambique
        "260": "Africa/Lusaka",      # Zambie
        "261": "Indian/Antananarivo",  # Madagascar
        "262": "Indian/Reunion",     # Réunion / Mayotte
        "263": "Africa/Harare",      # Zimbabwe
        "264": "Africa/Windhoek",    # Namibie
        "265": "Africa/Blantyre",    # Malawi
        "266": "Africa/Maseru",      # Lesotho
        "267": "Africa/Gaborone",    # Botswana
        "268": "Africa/Mbabane",     # Eswatini
        "269": "Indian/Comoro",      # Comores
        "27": "Africa/Johannesburg",  # Afrique du Sud
        "290": "Atlantic/St_Helena",  # Sainte-Hélène
        "291": "Africa/Asmara",      # Érythrée

        # Europe
        "30": "Europe/Athens",       # Grèce
        "31": "Europe/Amsterdam",    # Pays-Bas
        "32": "Europe/Brussels",     # Belgique
        "33": "Europe/Paris",        # France
        "34": "Europe/Madrid",       # Espagne
        "351": "Europe/Lisbon",      # Portugal
        "352": "Europe/Luxembourg",  # Luxembourg
        "353": "Europe/Dublin",      # Irlande
        "354": "Atlantic/Reykjavik",  # Islande
        "355": "Europe/Tirana",      # Albanie
        "356": "Europe/Malta",       # Malte
        "357": "Asia/Nicosia",       # Chypre
        "358": "Europe/Helsinki",    # Finlande
        "359": "Europe/Sofia",       # Bulgarie
        "36": "Europe/Budapest",     # Hongrie
        "370": "Europe/Vilnius",     # Lituanie
        "371": "Europe/Riga",        # Lettonie
        "372": "Europe/Tallinn",     # Estonie
        "373": "Europe/Chisinau",    # Moldavie
        "374": "Asia/Yerevan",       # Arménie
        "375": "Europe/Minsk",       # Biélorussie
        "376": "Europe/Andorra",     # Andorre
        "377": "Europe/Monaco",      # Monaco
        "378": "Europe/San_Marino",  # Saint-Marin
        "380": "Europe/Kyiv",        # Ukraine
        "381": "Europe/Belgrade",    # Serbie
        "382": "Europe/Podgorica",   # Monténégro
        "383": "Europe/Belgrade",    # Kosovo
        "385": "Europe/Zagreb",      # Croatie
        "386": "Europe/Ljubljana",   # Slovénie
        "387": "Europe/Sarajevo",    # Bosnie-Herzégovine
        "389": "Europe/Skopje",      # Macédoine du Nord
        "39": "Europe/Rome",         # Italie
        "40": "Europe/Bucharest",    # Roumanie
        "41": "Europe/Zurich",       # Suisse
        "420": "Europe/Prague",      # République Tchèque
        "421": "Europe/Bratislava",  # Slovaquie
        "423": "Europe/Vaduz",       # Liechtenstein
        "43": "Europe/Vienna",       # Autriche
        "44": "Europe/London",       # Royaume-Uni
        "45": "Europe/Copenhagen",   # Danemark
        "46": "Europe/Stockholm",    # Suède
        "47": "Europe/Oslo",         # Norvège
        "48": "Europe/Warsaw",       # Pologne
        "49": "Europe/Berlin",       # Allemagne

        # Amériques & Caraïbes
        "1": "America/New_York",     # USA / Canada (NANP)
        "501": "America/Belize",     # Belize
        "502": "America/Guatemala",  # Guatemala
        "503": "America/El_Salvador",  # El Salvador
        "504": "America/Tegucigalpa",  # Honduras
        "505": "America/Managua",    # Nicaragua
        "506": "America/Costa_Rica",  # Costa Rica
        "507": "America/Panama",     # Panama
        "508": "America/Miquelon",   # Saint-Pierre-et-Miquelon
        "509": "America/Port-au-Prince",  # Haïti
        "51": "America/Lima",        # Pérou
        "52": "America/Mexico_City",  # Mexique
        "53": "America/Havana",      # Cuba
        "54": "America/Argentina/Buenos_Aires",  # Argentine
        "55": "America/Sao_Paulo",   # Brésil
        "56": "America/Santiago",    # Chili
        "57": "America/Bogota",      # Colombie
        "58": "America/Caracas",     # Venezuela
        "590": "America/Guadeloupe",  # Guadeloupe
        "591": "America/La_Paz",     # Bolivie
        "592": "America/Guyana",     # Guyana
        "593": "America/Guayaquil",  # Équateur
        "594": "America/Cayenne",    # Guyane Française
        "595": "America/Asuncion",   # Paraguay
        "596": "America/Martinique",  # Martinique
        "597": "America/Paramaribo",  # Suriname
        "598": "America/Montevideo",  # Uruguay
        "599": "America/Curacao",    # Curaçao / Bonaire

        # Asie & Moyen-Orient
        "7": "Europe/Moscow",        # Russie / Kazakhstan
        "81": "Asia/Tokyo",          # Japon
        "82": "Asia/Seoul",          # Corée du Sud
        "84": "Asia/Ho_Chi_Minh",    # Viêt Nam
        "850": "Asia/Pyongyang",     # Corée du Nord
        "852": "Asia/Hong_Kong",     # Hong Kong
        "853": "Asia/Macau",         # Macao
        "855": "Asia/Phnom_Penh",    # Cambodge
        "856": "Asia/Vientiane",     # Laos
        "86": "Asia/Shanghai",       # Chine
        "880": "Asia/Dhaka",         # Bangladesh
        "886": "Asia/Taipei",        # Taïwan
        "90": "Europe/Istanbul",     # Turquie
        "91": "Asia/Kolkata",        # Inde
        "92": "Asia/Karachi",        # Pakistan
        "93": "Asia/Kabul",          # Afghanistan
        "94": "Asia/Colombo",        # Sri Lanka
        "95": "Asia/Yangon",         # Myanmar
        "960": "Indian/Maldives",    # Maldives
        "961": "Asia/Beirut",        # Liban
        "962": "Asia/Amman",         # Jordanie
        "963": "Asia/Damascus",      # Syrie
        "964": "Asia/Baghdad",       # Irak
        "965": "Asia/Kuwait",        # Koweït
        "966": "Asia/Riyadh",        # Arabie Saoudite
        "967": "Asia/Aden",          # Yémen
        "968": "Asia/Muscat",        # Oman
        "970": "Asia/Gaza",          # Palestine
        "971": "Asia/Dubai",         # Émirats Arabes Unis
        "972": "Asia/Tel_Aviv",      # Israël
        "973": "Asia/Bahrain",       # Bahreïn
        "974": "Asia/Qatar",         # Qatar
        "975": "Asia/Thimphu",       # Bhoutan
        "976": "Asia/Ulaanbaatar",   # Mongolie
        "977": "Asia/Kathmandu",     # Népal
        "98": "Asia/Tehran",         # Iran
        "992": "Asia/Dushanbe",      # Tadjikistan
        "993": "Asia/Ashgabat",      # Turkménistan
        "994": "Asia/Baku",          # Azerbaïdjan
        "995": "Asia/Tbilisi",       # Géorgie
        "996": "Asia/Bishkek",       # Kirghizistan
        "998": "Asia/Tashkent",      # Ouzbékistan

        # Océanie / Asie du Sud-Est
        "60": "Asia/Kuala_Lumpur",   # Malaisie
        "61": "Australia/Sydney",    # Australie
        "62": "Asia/Jakarta",        # Indonésie
        "63": "Asia/Manila",         # Philippines
        "64": "Pacific/Auckland",    # Nouvelle-Zélande
        "65": "Asia/Singapore",      # Singapour
        "66": "Asia/Bangkok",        # Thaïlande
        "670": "Asia/Dili",          # Timor oriental
        "673": "Asia/Brunei",        # Brunei
        "674": "Pacific/Nauru",      # Nauru
        "675": "Pacific/Port_Moresby",  # Papouasie-Nouvelle-Guinée
        "676": "Pacific/Tongatapu",  # Tonga
        "677": "Pacific/Guadalcanal",  # Îles Salomon
        "678": "Pacific/Efate",      # Vanuatu
        "679": "Pacific/Fiji",       # Fidji
        "680": "Pacific/Palau",      # Palaos
        "681": "Pacific/Wallis",     # Wallis-et-Futuna
        "682": "Pacific/Rarotonga",  # Îles Cook
        "683": "Pacific/Niue",       # Niue
        "685": "Pacific/Apia",       # Samoa
        "686": "Pacific/Tarawa",     # Kiribati
        "687": "Pacific/Noumea",     # Nouvelle-Calédonie
        "688": "Pacific/Funafuti",   # Tuvalu
        "689": "Pacific/Tahiti",     # Polynésie française
        "691": "Pacific/Chuuk",      # Micronésie
        "692": "Pacific/Majuro",     # Îles Marshall
    }

    try:
        phone = str(message.Info.MessageSource.SenderAlt.User).replace(
            '+', '').strip()

        # Teste les préfixes de 4, 3, 2 puis 1 chiffre(s) pour trouver la correspondance exacte
        for length in (4, 3, 2, 1):
            prefix = phone[:length]
            if prefix in COUNTRY_TIMEZONES:
                return COUNTRY_TIMEZONES[prefix]

        return "UTC"
    except Exception:
        return "UTC"


def build_system_message(user_jid: str, chat_jid: str, user_tz: str = "Africa/Porto-Novo") -> SystemMessage:
    tz = ZoneInfo(user_tz)
    now = datetime.now(tz)

    formatted_prompt = SYSTEM_PROMPT_TEMPLATE.format(
        current_time_str=now.strftime("%Y-%m-%d %H:%M:%S (%A)"),
        user_tz=user_tz,
        user_key=user_jid,
        chat_jid=chat_jid
    )

    return SystemMessage(content=formatted_prompt)


def save_image_message(msg_id: str, sender: str, caption: str, raw_bytes: bytes):
    with sqlite3.connect("data/neonize.db") as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO image_logs (id, sender, caption, image_data)
            VALUES (?, ?, ?, ?)
            """,
            (msg_id, sender, caption, sqlite3.Binary(raw_bytes)),
        )
        conn.commit()


def get_image_bytes(msg_id: str) -> bytes:
    with sqlite3.connect("data/neonize.db") as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT image_data FROM image_logs WHERE id = ?", (msg_id,)
        )
        row = cursor.fetchone()
        return row[0] if row else None


def compress_image_in_memory(image_bytes: bytes) -> bytes:
    """Redimensionne et compresse l'image en mémoire pour accélérer le traitement LLM."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        img.thumbnail((MAX_IMAGE_DIM, MAX_IMAGE_DIM))
        output_buffer = io.BytesIO()
        img.save(output_buffer, format="JPEG", quality=85)
        return output_buffer.getvalue()


def get_image_bytes_from_db(
    image_id: str
) -> Optional[bytes]:
    """Récupère les octets (BLOB) d'une image en BDD SQLite à partir de son ID."""
    try:
        with sqlite3.connect("data/neonize.db") as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT image_data FROM image_logs WHERE id = ?", (image_id,)
            )
            row = cursor.fetchone()

            # Renvoie directement le buffer binaire `bytes` s'il existe
            return bytes(row[0]) if row and row[0] else None

    except sqlite3.Error as e:
        print(f"Erreur BDD lors de la récupération de l'image {image_id}: {e}")
        return None


def download_image_from_evt(client: NewClient, evt: MessageEv) -> bytes:
    """Extrait et télécharge l'image reçue depuis l'événement Neonize."""
    img_msg = evt.Message.imageMessage

    return client.download_media_with_path(
        direct_path=img_msg.directPath,
        enc_file_hash=img_msg.fileEncSHA256,  # Nom exact du champ Protobuf
        file_hash=img_msg.fileSHA256,
        media_key=img_msg.mediaKey,
        file_length=img_msg.fileLength,
        media_type=MediaType.MediaImage,
        mms_type=MediaTypeToMMS.MediaImage,
    )


cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET"),
)


def upload_temp_image(raw_bytes: bytes) -> str:
    """Envoie l'image sur Cloudinary et retourne son URL publique temporaire."""
    response = cloudinary.uploader.upload(
        raw_bytes,
        folder="arise_temp",
        resource_type="image",
    )
    return response["secure_url"]


def download_and_validate_image(url: str, timeout: int = 5) -> str | None:
    """Télécharge et valide une image distante. Retourne le chemin du fichier temporaire ou None."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    try:
        res = requests.get(url, headers=headers, timeout=timeout, stream=True)
        if res.status_code != 200:
            return None

        content_type = res.headers.get("Content-Type", "").lower()
        if not any(t in content_type for t in ["image/jpeg", "image/png", "image/webp"]):
            return None

        temp_path = f"/tmp/dist_{os.urandom(4).hex()}.jpg"
        with open(temp_path, "wb") as f:
            for chunk in res.iter_content(chunk_size=8192):
                f.write(chunk)

        return temp_path
    except Exception as e:
        logger.warning(
            f"Impossible de récupérer l'image distante ({url}) : {e}")
        return None
