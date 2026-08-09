import sqlite3
from typing import Optional, Tuple
from langchain.tools import tool


@tool
def get_user_credentials(user_id: str) -> Optional[Tuple[str, str]]:
    """
    Récupère le tuple (user_key, chat_jid) depuis la table conversations
    pour un user_id donné.

    Returns:
        Tuple[str, str] (user_key, chat_jid) ou None si non trouvé.
    """
    from core.variables import DATABASE_PATH as DB_PATH
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT user_key, chat_jid 
            FROM conversations 
            WHERE user_id = ? 
            ORDER BY id DESC 
            LIMIT 1
            """,
            (user_id,)
        )
        row = cursor.fetchone()

        if row:
            return row[0], row[1]  # Retourne le tuple (user_key, chat_jid)
        return None
