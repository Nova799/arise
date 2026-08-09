import os
import uuid
import yt_dlp
from langchain_core.tools import tool


@tool
def download_youtube_media(url: str, media_type: str = "audio") -> str:
    """
    Télécharge une vidéo ou extrait l'audio d'un lien YouTube.

    Args:
        url (str): L'URL complète de la vidéo YouTube.
        media_type (str): Le type de média souhaité : 'audio' (pour un MP3) ou 'video' (pour un MP4 en 720p max).

    Returns:
        str: Le marqueur de fichier correspondant ou un message d'erreur.
    """
    download_id = uuid.uuid4().hex[:8]
    output_template = f"/tmp/yt_{download_id}.%(ext)s"

    if media_type == "audio":
        ydl_opts = {
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'outtmpl': output_template,
            'max_filesize': 50 * 1024 * 1024,  # Limite à 50 Mo
            'quiet': True,
        }
        expected_ext = "mp3"
    else:
        ydl_opts = {
            'format': 'bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]/best',
            'outtmpl': output_template,
            'max_filesize': 50 * 1024 * 1024,  # Limite à 50 Mo
            'quiet': True,
        }
        expected_ext = "mp4"

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            title = info.get('title', 'Vidéo YouTube')

        final_file_path = f"/tmp/yt_{download_id}.{expected_ext}"

        if os.path.exists(final_file_path):
            if media_type == "audio":
                return f"✅ Audio téléchargé avec succès : '{title}'\n[SEND_AUDIO:{final_file_path}]"
            else:
                return f"✅ Vidéo téléchargée avec succès : '{title}'\n[SEND_VIDEO:{final_file_path}]"
        else:
            return "❌ Échec : Le fichier n'a pas pu être généré."

    except yt_dlp.utils.MaxDownloadsReached:
        return "❌ Échec : Le fichier dépasse la limite de taille maximale (50 Mo)."
    except Exception as e:
        return f"❌ Erreur lors du téléchargement YouTube : {str(e)}"
