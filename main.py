import logging
import os
import re
import time
from zoneinfo import ZoneInfo

from langchain_core.messages import HumanMessage, SystemMessage
from neonize.client import NewClient
from neonize.events import MessageEv
from neonize.proto.Neonize_pb2 import ChatPresence

from core.context_manager import prepare_context_window, prune_tool_messages_for_storage
from core.functions import (
    build_system_message,
    compress_image_in_memory,
    convert_langchain_format_to_message_history,
    convert_message_history_to_langchain_format,
    delete_agent_messages_locally,
    download_and_validate_image,
    download_image_from_evt,
    extract_text_from_message,
    format_for_whatsapp,
    get_conversation_history,
    get_timezone_by_senderalt,
    save_full_conversation_history,
    save_image_message,
)
from core.init_db import init_db
from core.scheduler import start_scheduler
from core.variables import (
    # Regex pour la détection des fichiers audio (ex: MP3 YouTube)
    AUDIO_PATH_REGEX,
    DATABASE_PATH,
    DOCUMENT_PATH_REGEX,  # Regex pour la détection des documents PDF
    IMAGE_PATH_REGEX,
    IMAGE_URL_REGEX,
    MAGIC_WORD,
    # Regex pour la détection des vidéos (ex: MP4 YouTube)
    VIDEO_PATH_REGEX,
    agent,
    rescue_model,
)


class PresenceValueWrapper:
    def __init__(self, val: int):
        self.value = val


COMPOSING_PRESENCE = PresenceValueWrapper(0)  # 0 = Composing
PAUSED_PRESENCE = PresenceValueWrapper(1)     # 1 = Paused
TEXT_MEDIA = PresenceValueWrapper(0)

logging.basicConfig(level=logging.INFO)
logging.getLogger("whatsmeow").setLevel(logging.WARNING)

client = NewClient(DATABASE_PATH)
init_db()


@client.event(MessageEv)
def on_message(client: NewClient, message: MessageEv):
    # 1. Extraction et vérification présence texte/image
    text = extract_text_from_message(message) or ""
    has_image = message.Message.HasField("imageMessage")

    if not text and not has_image:
        return

    if MAGIC_WORD and MAGIC_WORD not in text.lower():
        return

    chat_jid = message.Info.MessageSource.Chat
    if chat_jid.Server == "lid":
        sender_jid = message.Info.MessageSource.Sender
        chat_jid = sender_jid if sender_jid.Server == "s.whatsapp.net" else chat_jid

    user_key = chat_jid.User if chat_jid.User else message.Info.MessageSource.Sender.User
    full_chat_jid = f"{chat_jid.User}@{chat_jid.Server}"

    clean_text = text.replace(
        MAGIC_WORD, "").strip() if MAGIC_WORD else text.strip()

    try:
        client.send_chat_presence(chat_jid, COMPOSING_PRESENCE, TEXT_MEDIA)

        # 2. Gestion de l'image reçue
        image_context_note = ""
        if has_image:
            raw_bytes = download_image_from_evt(client, message)
            processed_bytes = compress_image_in_memory(raw_bytes)

            image_id = message.Info.ID
            save_image_message(
                image_id,
                message.Info.MessageSource.Sender.User,
                clean_text,
                processed_bytes
            )
            image_context_note = f"\n[Système: Une image a été reçue avec l'ID '{image_id}'. Utilise l'outil de vision avec cet ID si nécessaire.]"

        # 3. Construction du contexte avec Fenêtre Glissante & Résumé automatique
        dynamic_system_prompt = build_system_message(
            user_key, full_chat_jid, get_timezone_by_senderalt(message)
        )

        raw_history = get_conversation_history(user_key)
        langchain_history = convert_message_history_to_langchain_format(
            raw_history)

        # Nettoyage des anciens SystemMessage et ajout du message utilisateur courant
        clean_history = [
            m for m in langchain_history if not isinstance(m, SystemMessage)]
        user_prompt_content = f"{clean_text}{image_context_note}".strip()
        clean_history.append(HumanMessage(content=user_prompt_content))

        # Préparation intégrée (Glissement + Résumé avec rescue_model si > 10 messages)
        messages_to_send = prepare_context_window(
            system_prompt=dynamic_system_prompt,
            raw_history=clean_history,
            rescue_model=rescue_model,
            max_history_turns=6,
            summary_threshold=10
        )

        # 4. Invocation de l'Agent ReAct
        response = agent.invoke({"messages": messages_to_send})

        # 5. Sauvegarde propre en BDD (Pruning des outils)
        clean_messages_to_save = prune_tool_messages_for_storage(
            response["messages"])
        updated_raw_messages = convert_langchain_format_to_message_history(
            clean_messages_to_save
        )["messages"]

        save_full_conversation_history(
            user_key, updated_raw_messages, user_key, full_chat_jid
        )

        # 6. Traitement et envoi de la réponse (Texte, Images, PDFs, Vidéos & Audios)
        raw_response = response["messages"][-1].content.strip()

        # Fallback si le modèle émet une réponse vide après outil
        if not raw_response:
            raw_response = "C'est bien pris en compte !"

        # Extraction des marqueurs médias et fichiers
        image_urls = re.findall(IMAGE_URL_REGEX, raw_response)
        image_paths = re.findall(IMAGE_PATH_REGEX, raw_response)
        doc_paths = re.findall(DOCUMENT_PATH_REGEX, raw_response)
        video_paths = re.findall(VIDEO_PATH_REGEX, raw_response)
        audio_paths = re.findall(AUDIO_PATH_REGEX, raw_response)

        # Nettoyage du texte de tous les marqueurs avant expédition WhatsApp
        clean_reply_text = re.sub(IMAGE_URL_REGEX, "", raw_response)
        clean_reply_text = re.sub(IMAGE_PATH_REGEX, "", clean_reply_text)
        clean_reply_text = re.sub(DOCUMENT_PATH_REGEX, "", clean_reply_text)
        clean_reply_text = re.sub(VIDEO_PATH_REGEX, "", clean_reply_text)
        clean_reply_text = re.sub(
            AUDIO_PATH_REGEX, "", clean_reply_text).strip()
        formatted_text = format_for_whatsapp(clean_reply_text)

        if formatted_text:
            client.reply_message(formatted_text, message)

        successful_sends = 0

        # Envoi des images téléchargeables via URL
        for url in image_urls:
            temp_file = download_and_validate_image(url.strip())
            if temp_file:
                try:
                    client.send_image(chat_jid, file=temp_file)
                    successful_sends += 1
                finally:
                    if os.path.exists(temp_file):
                        os.remove(temp_file)

        # Envoi des images locales (ex: graphiques générés dans /tmp)
        for path in image_paths:
            p = path.strip()
            if os.path.exists(p):
                client.send_image(chat_jid, file=p)
                successful_sends += 1

        # Envoi des documents PDF générés
        for path in doc_paths:
            p = path.strip()
            if os.path.exists(p):
                print(f"Envoi du document PDF : {p}")
                client.send_document(
                    chat_jid,
                    file=p,
                    filename=os.path.basename(p)
                )
                successful_sends += 1

        # Envoi des fichiers vidéo (ex: téléchargements YouTube MP4)
        for path in video_paths:
            p = path.strip()
            if os.path.exists(p):
                try:
                    print(f"Envoi de la vidéo : {p}")
                    client.send_document(
                        chat_jid, file=p, filename=os.path.basename(p))
                    successful_sends += 1
                finally:
                    if os.path.exists(p):
                        os.remove(p)

        # Envoi des fichiers audio (ex: extractions YouTube MP3)
        for path in audio_paths:
            p = path.strip()
            if os.path.exists(p):
                try:
                    print(f"Envoi du fichier audio : {p}")
                    client.send_audio(chat_jid, file=p, ptt=False)
                    successful_sends += 1
                finally:
                    if os.path.exists(p):
                        os.remove(p)

        # Notification en cas d'échec sur les images distantes
        if (image_urls or image_paths) and successful_sends == 0:
            client.reply_message(
                "⚠️ _Note : Les images distantes n'ont pas pu être chargées (liens expirés ou indisponibles)._",
                message
            )

    finally:
        client.send_chat_presence(chat_jid, PAUSED_PRESENCE, TEXT_MEDIA)


if __name__ == "__main__":
    start_scheduler(client)
    client.connect()
