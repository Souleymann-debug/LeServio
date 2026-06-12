# -*- coding: utf-8 -*-
"""
=====================================================================
 CHATBOT WHATSAPP MULTI-RESTAURANTS  -  app.py
=====================================================================
UN SEUL serveur sert PLUSIEURS restaurants.

Routage : chaque message Meta contient le `phone_number_id` du numéro
qui l'a reçu. On s'en sert pour retrouver le restaurant dans Supabase
et charger SON menu.

Variables d'environnement (voir env.example) :
  OPENAI_API_KEY       : clé API OpenAI
  OPENAI_MODEL         : (optionnel) défaut "gpt-4o-mini"
  VERIFY_TOKEN         : mot de passe que tu choisis (vérif. webhook Meta)
  WHATSAPP_TOKEN       : token Meta (unique pour tous les numéros)
  SUPABASE_URL         : URL du projet Supabase
  SUPABASE_SERVICE_KEY : clé service_role Supabase (jamais côté client)
=====================================================================
"""

import os
import time
import json

import requests
from flask import Flask, request
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# =====================================================================
# 1. CONFIGURATION GLOBALE
# =====================================================================

OPENAI_API_KEY   = os.environ.get("OPENAI_API_KEY")
OPENAI_MODEL     = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
VERIFY_TOKEN     = os.environ.get("VERIFY_TOKEN")
WHATSAPP_TOKEN   = os.environ.get("WHATSAPP_TOKEN")
SUPABASE_URL     = os.environ.get("SUPABASE_URL")
SUPABASE_KEY     = os.environ.get("SUPABASE_SERVICE_KEY")

GRAPH_API_VERSION = "v21.0"

client_openai = OpenAI(api_key=OPENAI_API_KEY)
app = Flask(__name__)


# =====================================================================
# 2. APPELS SUPABASE (REST direct, sans SDK supplémentaire)
# =====================================================================

def _supabase_get(table, params):
    """Requête GET sur l'API REST Supabase. Renvoie la liste de lignes."""
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
    }
    r = requests.get(url, headers=headers, params=params, timeout=10)
    r.raise_for_status()
    return r.json()


# =====================================================================
# 3. REGISTRE DES RESTAURANTS (cache 120 s)
# =====================================================================
# Schéma Supabase utilisé :
#   restaurants(id, nom, devise, actif, phone_number_id)

_cache_registre = {"data": None, "ts": 0}
TTL_REGISTRE = 120  # secondes


def charger_registre():
    """Renvoie { phone_number_id: {id, nom, devise} } pour les restaurants actifs."""
    maintenant = time.time()
    if _cache_registre["data"] and (maintenant - _cache_registre["ts"] < TTL_REGISTRE):
        return _cache_registre["data"]

    lignes = _supabase_get("restaurants", {
        "select": "id,nom,devise,phone_number_id",
        "actif":  "eq.true",
    })

    registre = {}
    for r in lignes:
        pid = (r.get("phone_number_id") or "").strip()
        if pid:
            registre[pid] = {
                "id":    r["id"],
                "nom":   r.get("nom", ""),
                "devise": r.get("devise", ""),
            }

    _cache_registre["data"] = registre
    _cache_registre["ts"]   = maintenant
    return registre


# =====================================================================
# 4. MENU D'UN RESTAURANT (cache 60 s par restaurant_id)
# =====================================================================
# Schéma Supabase utilisé :
#   plats(id, restaurant_id, nom, categorie, description, prix,
#         disponible, allergenes)

_cache_menus = {}  # { restaurant_id: {"texte": ..., "ts": ...} }
TTL_MENU = 60  # secondes


def lire_menu(restaurant_id, devise=""):
    """Construit le texte du menu depuis Supabase, avec cache."""
    maintenant = time.time()
    entree = _cache_menus.get(restaurant_id)
    if entree and (maintenant - entree["ts"] < TTL_MENU):
        return entree["texte"]

    plats = _supabase_get("plats", {
        "select":        "nom,categorie,description,prix,allergenes",
        "restaurant_id": f"eq.{restaurant_id}",
        "disponible":    "eq.true",
        "order":         "categorie,ordre,nom",
    })

    if not plats:
        texte = "(Aucun plat disponible pour l'instant.)"
    else:
        lignes = ["=== MENU DU RESTAURANT ==="]
        for p in plats:
            nom       = (p.get("nom") or "").strip()
            if not nom:
                continue
            categorie = (p.get("categorie") or "").strip()
            desc      = (p.get("description") or "").strip()
            prix      = p.get("prix")
            allergenes = p.get("allergenes") or []

            partie = [f"- {nom}"]
            if categorie:
                partie.append(f"(catégorie : {categorie})")
            if prix is not None:
                symbole = f" {devise}".rstrip()
                partie.append(f"— prix : {prix}{symbole}")
            if desc:
                partie.append(f"— {desc}")
            if allergenes:
                al = allergenes if isinstance(allergenes, str) else ", ".join(allergenes)
                if al:
                    partie.append(f"— allergènes : {al}")
            lignes.append(" ".join(partie))
        texte = "\n".join(lignes)

    _cache_menus[restaurant_id] = {"texte": texte, "ts": maintenant}
    return texte


# =====================================================================
# 5. GÉNÉRATION DE LA RÉPONSE (OpenAI)
# =====================================================================

def generer_reponse(message_client, menu_texte, nom_restaurant=""):
    """Réponse basée UNIQUEMENT sur les données du restaurant."""
    intro = f" du restaurant « {nom_restaurant} »" if nom_restaurant else ""
    system = (
        f"Tu es l'assistant WhatsApp{intro}. "
        "Tu réponds aux clients de façon courte, chaleureuse et polie. "
        "RÈGLES :\n"
        "1. Réponds TOUJOURS dans la même langue que le message du client.\n"
        "2. Utilise UNIQUEMENT les informations ci-dessous. "
        "N'invente jamais un plat, un prix ou un horaire.\n"
        "3. Si l'information est absente, dis poliment que tu ne disposes pas "
        "de cette information et invite à appeler le restaurant.\n"
        "4. Reste concis : 1 à 4 phrases, style WhatsApp.\n\n"
        f"DONNÉES DU RESTAURANT :\n{menu_texte}"
    )
    rep = client_openai.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system",  "content": system},
            {"role": "user",    "content": message_client},
        ],
        temperature=0.3,
        max_tokens=300,
    )
    return rep.choices[0].message.content.strip()


# =====================================================================
# 6. ENVOI WHATSAPP
# =====================================================================

def envoyer_message_whatsapp(phone_number_id, destinataire, texte):
    """Envoie un message via le numéro WhatsApp du restaurant."""
    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type":  "application/json",
    }
    corps = {
        "messaging_product": "whatsapp",
        "to":   destinataire,
        "type": "text",
        "text": {"body": texte},
    }
    r = requests.post(url, headers=headers, json=corps, timeout=20)
    print("WhatsApp API:", r.status_code, r.text)


# =====================================================================
# 7. ROUTES FLASK
# =====================================================================

_messages_traites = set()  # anti-doublon en mémoire


@app.route("/webhook", methods=["GET"])
def verification_webhook():
    mode      = request.args.get("hub.mode")
    token     = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")
    if mode == "subscribe" and token == VERIFY_TOKEN:
        print("Webhook vérifié.")
        return challenge, 200
    return "Échec de la vérification", 403


@app.route("/webhook", methods=["POST"])
def reception_message():
    data = request.get_json(silent=True) or {}
    try:
        valeur = data["entry"][0]["changes"][0]["value"]
        if "messages" not in valeur:
            return "OK", 200

        phone_number_id = str(valeur["metadata"]["phone_number_id"])

        registre = charger_registre()
        resto = registre.get(phone_number_id)

        if not resto:
            print(f"Numéro non géré ou inactif : {phone_number_id}")
            return "OK", 200

        message    = valeur["messages"][0]
        message_id = message.get("id")
        if message_id in _messages_traites:
            return "OK", 200
        _messages_traites.add(message_id)

        numero_client = message["from"]

        if message.get("type") != "text":
            envoyer_message_whatsapp(
                phone_number_id, numero_client,
                "Bonjour ! Merci de m'écrire votre question par texte. 🙂",
            )
            return "OK", 200

        texte_client = message["text"]["body"]
        print(f"[{resto['nom']}] {numero_client} : {texte_client}")

        menu   = lire_menu(resto["id"], resto["devise"])
        reponse = generer_reponse(texte_client, menu, resto["nom"])
        envoyer_message_whatsapp(phone_number_id, numero_client, reponse)

    except Exception as e:
        print("Erreur traitement message :", e)

    return "OK", 200


@app.route("/", methods=["GET"])
def accueil():
    return "Chatbot multi-restaurants en ligne ✅", 200


# =====================================================================
# 8. DÉMARRAGE LOCAL
# =====================================================================
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)