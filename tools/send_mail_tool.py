from datetime import datetime, timedelta
import os
import shutil
import smtplib
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import uuid
from zoneinfo import ZoneInfo
from langchain_core.tools import tool

# Configuration SMTP Gmail depuis l'environnement
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_SENDER = "ARISE Assistant <{SMTP_USER}>"

STORAGE_DIR = "storage/scheduled_emails"


@tool
def send_email(to_email: str, subject: str, body: str, attachment_path: str = "") -> str:
    """
    Envoie un email via un serveur SMTP standard (ex: Gmail).
    Permet d'envoyer un message au format texte/HTML et d'attacher optionnellement un fichier sous /tmp/.

    Args:
        to_email (str): L'adresse email du destinataire.
        subject (str): L'objet de l'email.
        body (str): Le contenu textuel ou HTML du message.
        attachment_path (str, optional): Chemin local d'un fichier à joindre (ex: '/tmp/rapport.pdf').

    Returns:
        str: Confirmation d'envoi ou message d'erreur.
    """
    if not SMTP_USER or not SMTP_PASSWORD:
        return "❌ Erreur : Identifiants SMTP (SMTP_USER / SMTP_PASSWORD) non configurés dans le fichier .env."

    try:
        msg = MIMEMultipart()
        msg["From"] = SMTP_SENDER
        msg["To"] = to_email
        msg["Subject"] = subject

        # Insertion du corps du message (HTML ou Texte brut)
        body_type = "html" if "<" in body and ">" in body else "plain"
        msg.attach(MIMEText(body.replace("\n", "<br>")
                   if body_type == "html" else body, body_type, "utf-8"))

        # Traitement de la pièce jointe (ex: PDF ou image sous /tmp/)
        if attachment_path and os.path.exists(attachment_path):
            filename = os.path.basename(attachment_path)
            with open(attachment_path, "rb") as f:
                part = MIMEApplication(f.read(), Name=filename)
                part["Content-Disposition"] = f'attachment; filename="{filename}"'
                msg.attach(part)

        # Envoi sécurisé TLS via SMTP
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)

        return f"✅ Email envoyé avec succès à {to_email} !"

    except Exception as e:
        return f"❌ Échec de l'envoi SMTP : {str(e)}"


@tool
def schedule_email(
    to_email: str,
    subject: str,
    body: str,
    delay_minutes: int = 0,
    send_at: str = "",
    attachment_path: str = "",
    user_timezone: str = "Africa/Porto-Novo",
    chat_jid: str = "",
) -> str:
    """Programme l'envoi d'un email à une date ou un délai précis."""
    from core.scheduler import execute_scheduled_email, scheduler

    tz = ZoneInfo(user_timezone)
    now = datetime.now(tz)

    # 1. Calcul du moment d'exécution
    if delay_minutes > 0:
        run_date = now + timedelta(minutes=delay_minutes)
    elif send_at:
        try:
            naive_dt = datetime.strptime(send_at, "%Y-%m-%d %H:%M:%S")
            run_date = naive_dt.replace(tzinfo=tz)
        except ValueError:
            return "❌ Format de date invalide. Utilise 'YYYY-MM-DD HH:MM:SS'."
    else:
        return "❌ Spécifie au moins `delay_minutes` ou `send_at`."

    if run_date <= now:
        return "❌ La date ou l'heure de programmation doit être dans le futur."

    # 2. Persistance de la pièce jointe
    persistent_path = ""
    if attachment_path and os.path.exists(attachment_path):
        os.makedirs(STORAGE_DIR, exist_ok=True)
        ext = os.path.splitext(attachment_path)[1]
        filename = f"{uuid.uuid4().hex}{ext}"
        persistent_path = os.path.join(STORAGE_DIR, filename)
        shutil.copy(attachment_path, persistent_path)

    # 3. Programmation de la tâche (Seuls les paramètres reconnus par execute_scheduled_email)
    job_id = f"email_{uuid.uuid4().hex[:8]}"
    scheduler.add_job(
        execute_scheduled_email,
        trigger="date",
        run_date=run_date,
        kwargs={
            "chat_jid": chat_jid,
            "to_email": to_email,
            "subject": subject,
            "body": body,
            "persistent_attachment_path": persistent_path,
        },
        id=job_id,
        replace_existing=True,
    )

    formatted_date = run_date.strftime("%d/%m/%Y à %H:%M:%S")
    return f"✅ Email pour {to_email} programmé avec succès pour le {formatted_date} !"
