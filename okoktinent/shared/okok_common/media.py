"""Stockage des images (photos de produits, photos de profil).

Choix pour la preuve de concept (10 000 utilisateurs) : chaque service ecrit dans son propre volume
Docker, et Nginx sert les fichiers directement sous /media/... (sans passer par Django, sans cle
d'application, car une balise <img> ne peut pas envoyer d'en-tete). Le code passe par l'API de
stockage de Django : passer plus tard a S3 ne demandera qu'un changement de configuration.

Securite : le type est deduit du contenu du fichier (signature binaire), jamais du nom ni du
Content-Type envoye par le navigateur ; le nom est aleatoire ; la taille est bornee.
"""
from __future__ import annotations

import uuid

from django.core.files.storage import default_storage

from .exceptions import UnprocessableProblem

MAX_IMAGE_BYTES = 4 * 1024 * 1024

# Signatures binaires (« magic numbers ») des formats acceptes.
_SIGNATURES = (
    (b"\xff\xd8\xff", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", ".png"),
)


def detect_image_extension(head: bytes) -> str | None:
    """Renvoie l'extension (.jpg, .png, .webp) d'apres les premiers octets, ou None si ce n'est pas une image acceptee."""
    for signature, ext in _SIGNATURES:
        if head.startswith(signature):
            return ext
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    return None


def store_image(uploaded, *, url_prefix: str) -> str:
    """Valide et enregistre une image envoyee en multipart. Renvoie son URL publique (ex. /media/produits/<nom>.jpg)."""
    if uploaded is None:
        raise UnprocessableProblem("Ajoutez un fichier image (champ « file »).")
    if uploaded.size > MAX_IMAGE_BYTES:
        raise UnprocessableProblem("L'image doit peser 4 Mo au plus.")
    head = uploaded.read(12)
    uploaded.seek(0)
    ext = detect_image_extension(head)
    if not ext:
        raise UnprocessableProblem("Formats acceptés : JPEG, PNG ou WebP.")
    name = default_storage.save(f"{uuid.uuid4().hex}{ext}", uploaded)
    return f"{url_prefix.rstrip('/')}/{name}"


def delete_image(url: str | None, *, url_prefix: str) -> None:
    """Supprime une image precedemment enregistree par ce service (ignore toute autre URL)."""
    prefix = url_prefix.rstrip("/") + "/"
    if not url or not url.startswith(prefix):
        return
    name = url[len(prefix):]
    if "/" in name or not name:
        return
    if default_storage.exists(name):
        default_storage.delete(name)
