import datetime
import sqlite3
from typing import Optional
from zoneinfo import ZoneInfo
from langchain.tools import tool


@tool
def add_reminder(
    user_key: str,
    chat_jid: str,
    reminder_text: str,
    delay_minutes: Optional[int] = None,
    remind_at: Optional[str] = None,
    user_timezone: str = "Africa/Porto-Novo"
) -> str:
    """
    Programme un rappel pour l'utilisateur.

    Args:
        user_key: Identifiant unique.
        chat_jid: JID WhatsApp.
        reminder_text: Le contenu du rappel.
        delay_minutes: (Optionnel) Nombre de minutes à attendre (ex: 3 pour "dans 3 minutes").
        remind_at: (Optionnel) Date/heure exacte 'YYYY-MM-DD HH:MM:SS'.
        user_timezone: Fuseau horaire de l'utilisateur.
    """
    from core.variables import DATABASE_PATH

    tz = ZoneInfo(user_timezone)
    now = datetime.datetime.now(tz)

    target_dt = None

    # 1. Calcul automatique du délai si delay_minutes est fourni
    if delay_minutes is not None:
        target_dt = now + datetime.timedelta(minutes=delay_minutes)
    # 2. Parsing de la date absolue si remind_at est fourni
    elif remind_at:
        try:
            target_dt = datetime.datetime.strptime(
                remind_at, "%Y-%m-%d %H:%M:%S").replace(tzinfo=tz)
        except ValueError:
            return "Format de date invalide. Utilisez 'YYYY-MM-DD HH:MM:SS'."
    else:
        return "Erreur : spécifiez un délai en minutes (delay_minutes) ou une date (remind_at)."

    # Formatage ISO sans timezone pour stockage SQLite
    final_remind_at_str = target_dt.strftime("%Y-%m-%d %H:%M:%S")

    try:
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO reminders (user_key, chat_jid, reminder_text, remind_at)
                VALUES (?, ?, ?, ?)
                """,
                (user_key, chat_jid, reminder_text, final_remind_at_str),
            )
            conn.commit()
        return f"Rappel enregistré pour le {target_dt.strftime('%d/%m/%Y à %H:%M:%S')}."
    except Exception as e:
        return f"Erreur enregistrement : {e}"


@tool
def list_reminders(user_key: str) -> str:
    """Liste tous les rappels à venir enregistrés pour l'utilisateur."""
    from core.variables import DATABASE_PATH
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT reminder_text, remind_at 
        FROM reminders 
        WHERE user_key = ? AND is_sent = 0 
        ORDER BY remind_at ASC
    """,
        (user_key,),
    )
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        return "Aucun rappel à venir."

    res = "📋 *Vos rappels à venir :*\n"
    for text, date_str in rows:
        res += f"- [{date_str}] {text}\n"
    return res
