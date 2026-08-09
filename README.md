# 🤖 ARISE — Assistant Personnel Virtuel Intelligent pour WhatsApp

**ARISE** est un assistant virtuel de nouvelle génération connecté à WhatsApp via **Neonize**. S'appuyant sur une architecture agentique **ReAct** avec **LangGraph**, ARISE combine une infrastructure LLM hybride tolérante aux pannes (serveur Kaggle GPU distant + Ollama local) avec un conteneur **Docker** isolé pour l'exécution de code Python, la génération de PDF, le traitement d'images, l'envoi/programmation d'e-mails et le téléchargement multimédia YouTube.

---

## 🏗️ Architecture & Stratégie LLM Hybride (Haute Disponibilité)

ARISE s'appuie sur une stratégie de basculement dynamique pour garantir la continuité de service en cas de coupure du serveur distant :

* **Modèle Principal (Raisonnement & ReAct)** : `gemma4:latest` hébergé sur **Kaggle** (2× NVIDIA Tesla T4 GPU) et exposé via **Ngrok**.
* **Modèle de Secours & Mémoire (`RESCUE_MODEL_NAME`)** : `gemma3:1b` exécuté sur **Ollama Localhost**. Il assure le résumé automatique de la mémoire conversationnelle (fenêtre glissante) **ET** prend le relais comme modèle de secours si le serveur Ollama distant est hors-ligne (*remote off*).
* **Modèle Vision (`VISION_MODEL_NAME`)** : `llava:latest` exécuté prioritairement sur le **serveur distant**, avec bascule automatique sur l'instance **Ollama local** selon la disponibilité.

---

## ✨ Fonctionnalités Clés

* 💬 **Client WhatsApp Native (Neonize)** : Prise en charge des messages textes, images, vidéos, audios, documents et gestion des présences (*composing/paused*).
* 🔒 **Activation par Mot Clé** : Filtrage optionnel par le préfixe `#arise`.
* 🐳 **Bac à Sable Python Sécurisé (`arise-python-sandbox`)** :
  * Conteneur Docker isolé sans privilèges hôte.
  * Calculs scientifiques et manipulation Pandas.
  * Génération de graphiques exportés en PNG.
  * Création de rapports et documents **PDF** professionnels structurés en Markdown via **WeasyPrint**.
* 📧 **Messagerie & Scheduling d'E-mails (SMTP & APScheduler)** :
  * Envoi d'e-mails instantanés avec pièces jointes.
  * **Mail Scheduler** : Programmation d'e-mails différés avec conservation sécurisée des pièces jointes sous `storage/scheduled_emails/`.
* 🎥 **Téléchargement Multimédia YouTube (`yt-dlp` & `ffmpeg`)** :
  * Extraction et conversion audio **MP3** (192 kbps).
  * Téléchargement vidéo **MP4** (720p max, limite de 50 Mo).
* 👁️ **Vision & Analyse d'Images** : OCR, résolution d'équations et description visuelle via `llava:latest` (distant / local).
* ☁️ **Gestion Média Cloudinary** : Stockage et optimisation d'images dans le cloud.
* 🌐 **Recherche Google en Temps Réel** : Recherche web ultra-rapide via **Serper API** et exploration d'URL.
* ⏰ **Rappels Interactifs** : Gestion des rappels relatifs ("dans 15 min") ou absolus par date ISO.
* 🔐 **Chiffrement des Données** : Sécurisation des accès et identifiants en base via la clé **Fernet** (`cryptography`).

---

## 📌 Versions des Dépendances & Environnement

### Machine Hôte

* **OS** : Debian GNU/Linux 13 (Trixie)
* **Python** : `3.12.13`
* **Docker Engine** : `26.1.5`
* **FFmpeg** : `8.1.2`
* **Git** : `2.47.3`

### Packages Python Hôte (Virtualenv - `pip list`)

| Package                   | Version       | Package             | Version  |
|:------------------------- |:------------- |:------------------- |:-------- |
| `annotated-types`         | `0.8.0`       | `orjson`            | `3.11.9` |
| `anyio`                   | `4.14.2`      | `ormsgpack`         | `1.12.2` |
| `APScheduler`             | `3.11.3`      | `packaging`         | `26.2`   |
| `asttokens`               | `3.0.2`       | `parso`             | `0.8.7`  |
| `beautifulsoup4`          | `4.15.0`      | `pexpect`           | `4.9.0`  |
| `certifi`                 | `2026.7.22`   | `phonenumbers`      | `9.0.36` |
| `cffi`                    | `2.1.1`       | `pillow`            | `12.3.0` |
| `charset-normalizer`      | `3.4.9`       | `pip`               | `26.2`   |
| `cloudinary`              | `1.45.0`      | `prompt_toolkit`    | `3.0.53` |
| `cryptography`            | `50.0.0`      | `protobuf`          | `7.35.1` |
| `distro`                  | `1.9.0`       | `psutil`            | `7.2.2`  |
| `docker`                  | `7.2.0`       | `ptyprocess`        | `0.7.0`  |
| `duckdb`                  | `1.5.5`       | `pure_eval`         | `0.2.3`  |
| `executing`               | `2.2.1`       | `pycparser`         | `3.0`    |
| `h11`                     | `0.16.0`      | `pydantic`          | `2.13.4` |
| `httpcore`                | `1.0.9`       | `pydantic_core`     | `2.46.4` |
| `httpcore2`               | `2.10.0`      | `Pygments`          | `2.20.0` |
| `httpx`                   | `0.28.1`      | `python-dotenv`     | `1.2.2`  |
| `httpx2`                  | `2.10.0`      | `python-magic`      | `0.4.27` |
| `idna`                    | `3.18`        | `PyYAML`            | `6.0.3`  |
| `ipython`                 | `9.16.0`      | `requests`          | `2.34.2` |
| `ipython_pygments_lexers` | `1.1.1`       | `requests-toolbelt` | `1.0.0`  |
| `jedi`                    | `0.20.0`      | `resend`            | `2.35.0` |
| `jsonpatch`               | `1.33`        | `segno`             | `1.6.6`  |
| `jsonpointer`             | `3.1.1`       | `six`               | `1.17.0` |
| `langchain`               | `1.3.14`      | `sniffio`           | `1.3.1`  |
| `langchain-core`          | `1.5.3`       | `soupsieve`         | `2.9.1`  |
| `langchain-ollama`        | `1.1.0`       | `stack-data`        | `0.6.3`  |
| `langchain-protocol`      | `0.0.18`      | `tenacity`          | `9.1.4`  |
| `langgraph`               | `1.2.10`      | `tqdm`              | `4.70.0` |
| `langgraph-checkpoint`    | `4.1.1`       | `traitlets`         | `5.16.0` |
| `langgraph-prebuilt`      | `1.1.0`       | `truststore`        | `0.10.4` |
| `langgraph-sdk`           | `0.4.2`       | `typing_extensions` | `4.16.0` |
| `langsmith`               | `0.10.15`     | `typing-inspection` | `0.4.2`  |
| `linkpreview`             | `0.12.1`      | `tzlocal`           | `5.4.4`  |
| `matplotlib-inline`       | `0.2.2`       | `urllib3`           | `2.7.0`  |
| `neonize`                 | `0.4.3.post0` | `uuid_utils`        | `0.17.0` |
| `ollama`                  | `0.6.2`       | `wcwidth`           | `0.8.2`  |
| `websockets`              | `15.0.1`      | `xxhash`            | `3.8.1`  |
| `yt-dlp`                  | `2026.7.4`    | `zstandard`         | `0.25.0` |

### Image Docker (`arise-python-sandbox`)

| Bibliothèque | Version  |
|:------------ |:-------- |
| `pandas`     | `3.0.5`  |
| `matplotlib` | `3.11.1` |
| `weasyprint` | `69.0`   |
| `markdown`   | `3.10.3` |

---

## 🔑 Guide des Clés d'API & Services

Voici les procédures et documentations pour obtenir chaque clé configurée dans le fichier `.env` :

### 1. `ENCRYPTION_KEY` (Chiffrement Fernet)

Générée localement via le module `cryptography` pour sécuriser les données sensibles en BDD.

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

* 📄 **Doc** : https://cryptography.io/en/latest/fernet/

---

### 2. `CLOUDINARY_*` (Hébergement Média Cloud)

* **Création de compte** : [Console Cloudinary](https://console.cloudinary.com/)
* **Obtention des clés** : Récupérez vos identifiants (`Cloud Name`, `API Key`, `API Secret`, `CLOUDINARY_URL`) sur le tableau de bord principal dans la section *Account Details*.
* 📄 **Doc SDK Python** : [Cloudinary Python SDK Docs](https://www.google.com/search?q=https://cloudinary.com/documentation/python_integration)

---

### 3. `SERPER_API_KEY` (Recherche Google API)

* **Création de compte** : [Serper.dev Dashboard](https://serper.dev/) *(2 500 recherches gratuites à l'inscription)*
* **Obtention de la clé** : Rendez-vous dans la section [Serper API Keys](https://www.google.com/search?q=https://serper.dev/api-key) pour copier votre clé.
* 📄 **Doc API** : [Serper API Documentation](https://serper.dev/playground)

---

### 4. `SMTP_*` (Gmail SMTP)

* **Création du mot de passe d'application** : [Google Account App Passwords](https://myaccount.google.com/apppasswords) *(Nécessite la validation en deux étapes)*.
* Générez un mot de passe d'application nommé **"ARISE Assistant"** et recopiez la clé de 16 caractères dans `SMTP_PASSWORD`.
* 📄 **Doc** : [Support Google SMTP](https://support.google.com/mail/answer/185833)

---

## 📁 Arborescence du Projet

```text
arise/
├── core/                   # Cœur de l'application (context_manager, scheduler, functions)
├── data/                   # Stockage SQLite (neonize.db)
├── storage/                # Stockage persistant des pièces jointes programmées
├── tools/                  # Outils agentiques (Python Docker, Email, YT Downloader, Web, Cloud)
├── main.py                 # Point d'entrée principal (Client Neonize & boucle d'événements)
├── Dockerfile              # Fichier de construction du Sandbox Python
└── .env                    # Variables d'environnement & clés d'API
```

---

## ⚙️ Installation & Lancement

### 1. Prérequis Système

Installer `ffmpeg` sur la machine hôte Debian :

```bash
sudo apt update && sudo apt install -y ffmpeg
```

### 2. Cloner le Projet & Activer l'Environnement

```bash
git clone [https://github.com/votre-compte/arise.git](https://github.com/votre-compte/arise.git)
cd arise

python3 -m venv .venv
source .venv/bin/activate.fish  # Ou .venv/bin/activate
pip install -r requirements.txt
```

### 3. Build de l'Image Docker Sandbox

```bash
docker build -t arise-python-sandbox .
```

### 4. Configuration des Variables d'Environnement (`.env`)

Crée un fichier `.env` complet à la racine du projet :

```env
# Mot clé d'activation WhatsApp
MAGIC_WORD="#arise"

# Chemins BDD
DATABASE_PATH="data/neonize.db"

# Clé de chiffrement interne
ENCRYPTION_KEY="votre_cle_fernet_generee"

# LLM Configuration (Hybride)
MODEL_NAME="gemma4:latest"
RESCUE_MODEL_NAME="gemma3:1b"
VISION_MODEL_NAME="llava:latest"
MODEL_BASE_URL="votre_tunnel_distant"

# Configuration Cloudinary
CLOUDINARY_CLOUD_NAME="votre_cloud_name"
CLOUDINARY_API_KEY="votre_api_key"
CLOUDINARY_API_SECRET="votre_api_secret"
CLOUDINARY_URL="cloudinary://votre_api_key:votre_api_secret@votre_cloud_name"

# Configuration Serper Dev
SERPER_API_KEY="votre_serper_api_key"

# Configuration SMTP Gmail
SMTP_SERVER="smtp.gmail.com"
SMTP_PORT=587
SMTP_USER="votre_email@gmail.com"
SMTP_PASSWORD="xxxx xxxx xxxx xxxx"
SMTP_SENDER="ARISE Assistant <votre_email@gmail.com>"
```

### 5. Lancement de l'Application

```bash
python main.py
```

Scanne le **QR Code** affiché dans le terminal avec ton application WhatsApp (Appareils connectés) lors du premier démarrage.

---

## 🛠️ Marqueurs d'Éléments Multimédias

Les outils de l'agent injectent des marqueurs internes qui sont capturés et nettoyés par `main.py` avant l'envoi des fichiers sur WhatsApp :

* `[SEND_IMAGE:/tmp/image.png]` : Expédition d'un graphique local.
* `[SEND_DOCUMENT:/tmp/rapport.pdf]` : Expédition d'un document PDF.
* `[SEND_AUDIO:/tmp/audio.mp3]` : Expédition d'un fichier audio (YouTube MP3).
* `[SEND_VIDEO:/tmp/video.mp4]` : Expédition d'un fichier vidéo (YouTube MP4).

---

## 📄 Licence & Crédits

Développé par **KOUAKANOU Casanova** 
