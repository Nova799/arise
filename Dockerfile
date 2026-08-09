FROM python:3.12-slim

# Ingrédients système pour matplotlib, pandas et rendu graphique sans X11
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpango-1.0-0 \
    pango1.0-tools \
    libcairo2 \
    libgdk-pixbuf-2.0-0 \
    shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

# Paquets Python pour l'analyse de données et le calcul
RUN pip install --no-cache-dir \
    numpy \
    pandas \
    matplotlib \
    seaborn \
    scipy \
    requests \
    tabulate \
    markdown \
    weasyprint

# Dossier temporaire pour la sauvegarde des graphiques
RUN mkdir -p /tmp && chmod 777 /tmp

# Utilisateur non-root pour la sécurité
RUN useradd -m -s /bin/bash sandbox
USER sandbox
WORKDIR /home/sandbox