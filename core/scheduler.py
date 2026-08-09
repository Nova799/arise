import datetime
import logging
import os
import sqlite3
from apscheduler.schedulers.background import BackgroundScheduler
from core.variables import DATABASE_PATH
from neonize.client import NewClient
# from neonize.proto.waCommon.WACommon_pb2 import JID
from neonize.utils.jid import build_jid

from tools.send_mail_tool import send_email

logger = logging.getLogger(__name__)

# Instance globale d'APScheduler
scheduler = BackgroundScheduler()
client = None  # Sera injecté lors du démarrage du scheduler


def check_and_send_reminders(client: NewClient):
    """Vérifie la BDD et envoie les rappels dus via WhatsApp."""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT id, chat_jid, reminder_text 
        FROM reminders 
        WHERE remind_at <= ? AND is_sent = 0
    """,
        (now,),
    )

    due_reminders = cursor.fetchall()

    for r_id, chat_jid_str, text in due_reminders:
        try:
            # Vérification et découpage sécurisé du JID
            if "@" in chat_jid_str:
                user_part, server_part = chat_jid_str.split("@", 1)
            else:
                print("here")
                user_part = chat_jid_str
                server_part = "lid"  # Serveur par défaut si manquant

            target_jid = build_jid(user_part, server_part)
            message_content = f"⏰ *Rappel ARISE*\n\n{text}"
            client.send_message(target_jid, message_content)

            # Marquer comme envoyé
            cursor.execute(
                "UPDATE reminders SET is_sent = 1 WHERE id = ?", (r_id,)
            )
            conn.commit()
            logger.info(f"Rappel envoyé avec succès à {chat_jid_str}")

        except Exception as e:
            logger.error(f"Erreur envoi rappel #{r_id} : {e}")

    conn.close()


def start_scheduler(client: NewClient):
    """Démarre le planificateur d'arrière-plan."""
    scheduler = BackgroundScheduler()
    # Vérification toutes les 15 secondes
    scheduler.add_job(
        check_and_send_reminders,
        "interval",
        seconds=15,
        args=[client],
        id="reminder_checker",
    )
    scheduler.start()
    return scheduler


def execute_scheduled_email(
    chat_jid: str,
    to_email: str,
    subject: str,
    body: str,
    persistent_attachment_path: str = "",
):
    """Tâche exécutée à l'heure programmée pour envoyer l'email et notifier WhatsApp."""
    logger.info(f"📧 Exécution de l'email programmé pour {to_email}...")

    # Envoi via l'outil SMTP
    result = send_email.invoke(
        {
            "to_email": to_email,
            "subject": subject,
            "body": body,
            "attachment_path": persistent_attachment_path,
        }
    )

    # Notification WhatsApp si client disponible
    if client and chat_jid:
        notification = (
            f"📧 *EMAIL PROGRAMMÉ ENVOYÉ*\n\n"
            f"• *Destinataire :* {to_email}\n"
            f"• *Sujet :* {subject}\n"
            f"• *Statut :* {result}"
        )
        try:
            client.send_message(chat_jid, notification)
        except Exception as e:
            logger.error(
                f"Impossible d'envoyer la notification WhatsApp : {e}"
            )

    # Nettoyage du fichier temporaire conservé
    if persistent_attachment_path and os.path.exists(
        persistent_attachment_path
    ):
        try:
            os.remove(persistent_attachment_path)
        except Exception as e:
            logger.warning(
                f"Erreur lors de la suppression de {persistent_attachment_path}: {e}"
            )


def start_scheduler(client_instance):
    """Démarre le scheduler en lui injectant l'instance du client Neonize."""
    global client
    client = client_instance
    if not scheduler.running:
        scheduler.start()
        logger.info("⏰ Scheduler démarré avec succès.")
