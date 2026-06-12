# Guide complet — Chatbot WhatsApp pour restaurateur

Ce guide t'accompagne de zéro jusqu'à la mise en ligne et la démo client.
Suis les sections dans l'ordre. Compte ~2 à 3 heures la première fois
(la validation du numéro WhatsApp côté Meta est l'étape la plus lente).

---

## 0. Vue d'ensemble (comment ça marche)

```
   Client WhatsApp
        │  (1) envoie "Vous avez du poisson ?"
        ▼
   API WhatsApp Cloud (Meta)
        │  (2) appelle ton webhook
        ▼
   Ton serveur Flask  (app.py)
        │  (3) lit le Google Sheets du restaurant
        │  (4) demande une réponse à OpenAI (dans la langue du client)
        │  (5) renvoie la réponse à Meta
        ▼
   API WhatsApp Cloud (Meta)
        │  (6) livre la réponse au client
        ▼
   Client WhatsApp
```

**Le restaurateur**, lui, ne touche qu'au **Google Sheets** depuis son téléphone.
Dès qu'il modifie un prix ou retire un plat, le bot en tient compte en moins
d'une minute (grâce au cache).

### Réalités de coût en 2026 (important pour ton modèle économique)
- **WhatsApp** : les conversations *initiées par le client* (« service ») sont
  **gratuites et illimitées** depuis novembre 2024. Ton bot répond toujours
  *dans* la fenêtre de 24 h qui suit le message du client, en texte libre →
  **0 € côté Meta** pour ce cas d'usage. (Les frais ne concernent que les
  messages *que toi* tu initierais via des « templates » marketing.)
- **OpenAI** : avec `gpt-4o-mini`, chaque réponse coûte une fraction de centime.
  Tes 5 $ de crédit couvrent des dizaines de milliers de messages.
- **Hébergement** : Render gratuit (750 h/mois). Suffisant pour un restaurant.

> ⚠️ Évite GPT-3.5-turbo (déprécié, plus cher et moins bon). Garde
> `gpt-4o-mini` ; si tu veux baisser encore le coût, `gpt-4.1-nano`.

---

## 1. Créer toutes les clés API

### 1.A — Clé OpenAI

1. Va sur **https://platform.openai.com/** et connecte-toi (ou crée un compte).
2. Menu **Settings → Billing** → ajoute **5 $** de crédit (carte requise).
   Mets une **limite mensuelle** (« Usage limits ») à 5 $ pour ne jamais
   être surpris.
3. Menu **API keys → Create new secret key**.
4. Copie la clé (commence par `sk-...`). **Tu ne pourras plus la revoir** →
   colle-la tout de suite dans ton fichier `.env` (variable `OPENAI_API_KEY`).

### 1.B — Google Sheets API (compte de service)

L'idée : créer un « robot Google » (compte de service) qui a le droit de
**lire** le classeur du restaurant.

1. Va sur **https://console.cloud.google.com/** et crée un **nouveau projet**
   (ex. « ChatbotResto »).
2. Dans la barre de recherche, cherche et **active** ces deux API :
   - **Google Sheets API**
   - **Google Drive API**
3. Menu **IAM et administration → Comptes de service → Créer un compte de
   service**. Donne-lui un nom (ex. « bot-resto »), puis **Terminer**.
4. Ouvre ce compte de service → onglet **Clés → Ajouter une clé → Créer une
   clé → JSON**. Un fichier `.json` se télécharge : **c'est ton secret**.
5. Ouvre ce fichier : tu y verras un champ `"client_email"` du type
   `bot-resto@chatbotresto.iam.gserviceaccount.com`. **Copie cette adresse.**
6. Ouvre le Google Sheets du restaurant → bouton **Partager** → colle cette
   adresse e-mail → donne le rôle **Lecteur** → **Envoyer**.
   *(Sans ce partage, le bot ne pourra pas lire le classeur.)*

Pour le code, tu as deux façons de fournir ce JSON :
- **En local (le plus simple)** : garde le fichier à côté de `app.py` sous le
  nom `credentials.json`, et remplace dans `app.py` la fonction de connexion
  par la variante « fichier » donnée en **Annexe A** ci-dessous.
- **En production (Render)** : copie tout le contenu du JSON dans la variable
  d'environnement `GOOGLE_CREDENTIALS_JSON` (sur une seule ligne).

### 1.C — WhatsApp Cloud API (Meta)

1. Va sur **https://developers.facebook.com/** → connecte-toi avec un compte
   Facebook → **Mes applications → Créer une application**.
2. Choisis le type **« Entreprise »**, puis ajoute le produit **WhatsApp**.
3. Dans **WhatsApp → Configuration de l'API**, Meta te fournit gratuitement :
   - un **numéro de test** (pour développer),
   - un **token temporaire** (24 h) → variable `WHATSAPP_TOKEN`,
   - un **Identifiant du numéro de téléphone** → variable
     `WHATSAPP_PHONE_NUMBER_ID`.
4. Toujours sur cette page, **ajoute ton propre numéro** comme destinataire de
   test, puis envoie-toi le message « Hello World » de démonstration pour
   vérifier que l'envoi fonctionne.
5. **Token permanent** (pour ne pas devoir le régénérer toutes les 24 h) :
   - Crée un **Utilisateur système** dans **Paramètres de l'entreprise →
     Utilisateurs → Utilisateurs système** (sur business.facebook.com),
   - attribue-lui l'application et les permissions `whatsapp_business_messaging`
     et `whatsapp_business_management`,
   - génère un **token sans expiration**. C'est lui que tu mettras dans
     `WHATSAPP_TOKEN` en production.
6. Le **VERIFY_TOKEN**, c'est toi qui l'inventes (n'importe quel mot de passe).
   Tu le mettras à l'identique dans `.env` **et** dans l'interface Meta au
   moment de brancher le webhook (section 4).

> **Passer en production avec le vrai numéro du restaurant** : il faut un
> compte **Meta Business** vérifié et ajouter/valider le numéro du restaurant
> (un numéro qui n'est PAS déjà utilisé sur l'app WhatsApp classique). Pour la
> phase de dev et la démo, le **numéro de test gratuit** de Meta suffit.

---

## 2. Le modèle de Google Sheets (prêt à l'emploi)

Crée un classeur avec **deux onglets** nommés exactement **`Menu`** et **`Infos`**.

### Onglet `Menu` (ligne 1 = en-têtes, à ne pas modifier)

| Plat | Catégorie | Description | Prix | Disponible | Allergènes |
|------|-----------|-------------|------|------------|------------|
| Poulet rôti | Plat | Poulet fermier, pommes de terre | 12 € | Oui | — |
| Tajine de poisson | Plat | Poisson du jour, légumes, citron confit | 14 € | Oui | poisson |
| Salade César | Entrée | Laitue, poulet, parmesan | 7 € | Oui | gluten, lait |
| Tiramisu | Dessert | Maison | 5 € | Non | œuf, lait, gluten |
| Thé à la menthe | Boisson | | 2 € | Oui | — |

Règles simples pour le restaurateur :
- **Ne pas renommer ni supprimer la ligne d'en-têtes** (ligne 1).
- Pour retirer temporairement un plat : mettre **`Non`** dans *Disponible*
  (plus sûr que de supprimer la ligne).
- *Catégorie*, *Description*, *Allergènes* peuvent rester vides.

### Onglet `Infos` (tableau clé/valeur)

| Champ | Valeur |
|-------|--------|
| Nom | Le Petit Gourmet |
| Adresse | 12 rue des Oliviers, Yanbu |
| Horaires | Tous les jours 12h–15h et 19h–23h |
| Téléphone | +966 5x xxx xxxx |
| Livraison | Oui, dans un rayon de 5 km |
| Langues parlées | Arabe, français, anglais |

Tu peux ajouter/retirer des lignes librement dans `Infos` : le bot lira tout.

---

## 3. Le code

Trois fichiers (fournis avec ce guide) :
- **`app.py`** — tout le programme, commenté en français.
- **`requirements.txt`** — les dépendances.
- **`.env.example`** — modèle des variables secrètes (à copier en `.env`).

Le code est volontairement en **un seul fichier** comme demandé. Il :
1. lit les onglets `Menu` + `Infos` (avec un cache de 60 s),
2. envoie ces données + le message du client à OpenAI,
3. impose au modèle de répondre **dans la langue du client** et **uniquement**
   à partir des données (pas d'invention de prix/plats),
4. renvoie la réponse via l'API WhatsApp,
5. évite les doublons et répond toujours `200` à Meta (sinon Meta réessaie).

---

## 4. Tester en local avec ngrok

ngrok crée une **URL publique temporaire** qui pointe vers ton PC, pour que
Meta puisse joindre ton serveur pendant le développement.

1. Installe Python 3.10+ puis, dans le dossier du projet :
   ```bash
   python -m venv venv
   source venv/bin/activate        # Windows : venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. Copie `.env.example` en `.env` et remplis toutes les valeurs.
   *(Si tu utilises la variante « fichier » pour Google, place aussi
   `credentials.json` dans le dossier — voir Annexe A.)*
3. Lance le serveur :
   ```bash
   python app.py
   ```
   Il tourne sur `http://localhost:5000`.
4. Dans un **second terminal**, installe puis lance ngrok
   (compte gratuit sur https://ngrok.com, puis `ngrok config add-authtoken …`) :
   ```bash
   ngrok http 5000
   ```
   ngrok affiche une URL du type `https://abcd-1234.ngrok-free.app`.
5. **Branche le webhook côté Meta** : dans **WhatsApp → Configuration →
   Webhooks → Modifier** :
   - **URL de rappel** : `https://abcd-1234.ngrok-free.app/webhook`
   - **Token de vérification** : la valeur exacte de ton `VERIFY_TOKEN`
   - Clique **Vérifier et enregistrer** (Meta appelle ton `/webhook` en GET ;
     si tout est bon, c'est validé instantanément).
   - Puis dans **Champs du webhook**, **abonne-toi à `messages`**.
6. Depuis ton téléphone, envoie un message WhatsApp au **numéro de test** :
   tu dois recevoir une réponse du bot. 🎉

**Dépannage rapide**
- *« Vérification échouée »* → `VERIFY_TOKEN` différent entre `.env` et Meta,
  ou serveur Flask non démarré, ou URL ngrok périmée.
- *Pas de réponse* → regarde les logs dans le terminal Flask (ils affichent le
  message reçu et la réponse de Meta). Vérifie aussi que `messages` est bien
  coché dans les champs du webhook.
- *Erreur Google* → le compte de service n'a pas été **partagé** sur le Sheets,
  ou les onglets ne s'appellent pas exactement `Menu` / `Infos`.

---

## 5. Mettre en ligne gratuitement (Render)

À chaque redémarrage de PC, l'URL ngrok change. Pour une vraie mise en ligne :

1. Mets le projet sur **GitHub** (un dépôt **privé**). Vérifie que `.env` et
   `credentials.json` sont dans un fichier **`.gitignore`** (ne JAMAIS publier
   les secrets).
2. Va sur **https://render.com/** → **New → Web Service** → connecte ton dépôt.
3. Réglages :
   - **Runtime** : Python
   - **Build Command** : `pip install -r requirements.txt`
   - **Start Command** : `gunicorn app:app`
   - **Instance Type** : **Free**
4. Onglet **Environment** → ajoute toutes les variables de ton `.env` :
   `OPENAI_API_KEY`, `OPENAI_MODEL`, `WHATSAPP_TOKEN`,
   `WHATSAPP_PHONE_NUMBER_ID`, `VERIFY_TOKEN`, `GOOGLE_SHEET_ID`,
   et `GOOGLE_CREDENTIALS_JSON` (colle tout le JSON sur **une seule ligne**).
5. Déploie. Render te donne une URL stable type
   `https://chatbot-resto.onrender.com`.
6. Retourne dans Meta et remplace l'URL du webhook par
   `https://chatbot-resto.onrender.com/webhook` (même `VERIFY_TOKEN`).

### Le piège « mise en veille » (et son contournement)
Sur l'offre gratuite, le service **s'endort après ~15 min d'inactivité** ; le
premier message le réveille en ~1 minute (le client peut donc attendre un peu).
Contournement gratuit : crée un **ping automatique** toutes les 10 min vers
l'URL racine `/` via **https://cron-job.org** (gratuit). Le service reste
éveillé aux heures d'ouverture du restaurant.
Pour supprimer totalement la veille : passer Render en payant (~7 $/mois) — un
coût que tu factureras au restaurateur.

---

## 6. Plan de démonstration au restaurateur

Objectif : qu'il **voie la magie en 5 minutes** et comprenne qu'il garde le
contrôle.

**Avant le rendez-vous**
- Pré-remplis le Sheets avec SON vrai menu (effet « waouh » immédiat).
- Mets le bot en ligne (Render) et garde-le éveillé (cron-job).
- Prépare 4 questions de test dans 2 langues différentes.

**Déroulé (script)**
1. *« Posez n'importe quelle question, comme un de vos clients. »* — fais-le
   essayer depuis SON téléphone : prix d'un plat, horaires, « avez-vous du
   poisson ? ».
2. Montre la **réponse multilingue** : envoie une question en anglais/arabe →
   le bot répond dans la même langue.
3. **Le moment clé (autonomie)** : ouvre le Google Sheets devant lui, mets un
   plat en *Disponible = Non*, attends 1 min, re-pose la question → le bot dit
   que le plat n'est plus dispo. Il comprend qu'il pilote **tout seul**, depuis
   son téléphone, sans toi.
4. Montre que le bot **n'invente rien** : pose une question hors menu → il
   invite poliment à appeler. (Argument de confiance.)

**Messages à faire passer**
- « Vous modifiez vos plats/prix quand vous voulez, depuis votre téléphone. »
- « Ça répond à vos clients 24/7, même la nuit, dans leur langue. »
- « Aucune installation pour vos clients : ils écrivent juste sur WhatsApp. »

**Règles pour qu'il ne casse rien** (à lui remettre par écrit)
- Ne pas renommer les onglets `Menu` et `Infos`.
- Ne pas toucher à la 1re ligne (les en-têtes).
- Pour cacher un plat : écrire `Non` dans *Disponible* (ne pas supprimer).

---

## 7. En faire un service à facturer (multi-restaurants)

Quelques pistes une fois le premier client validé :
- **Un Sheets par restaurant** + une variable `GOOGLE_SHEET_ID` par instance,
  ou (mieux) une table de correspondance « numéro WhatsApp → ID du Sheets »
  pour gérer plusieurs restaurants avec **un seul** serveur.
- **Tarification type** : frais d'installation unique + abonnement mensuel
  (ex. 29–49 €/mois). Tes coûts réels restent faibles (OpenAI quelques €,
  Render 0 ou 7 $). Ta marge vient du service et du temps gagné pour le resto.
- **Arguments de vente** : disponible 24/7, multilingue, zéro app à installer
  côté client, le restaurateur reste autonome sur ses données.
- **Évolutions vendables** : prise de réservation, menu PDF/photo, lien de
  commande/livraison, statistiques des questions fréquentes.

---

## Annexe A — Variante « fichier » pour Google (pratique en local)

Si tu préfères un fichier `credentials.json` plutôt qu'une variable
d'environnement, remplace dans `app.py` la fonction `_connexion_google_sheets`
par ceci :

```python
def _connexion_google_sheets():
    perimetre = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
    identifiants = Credentials.from_service_account_file(
        "credentials.json", scopes=perimetre
    )
    gc = gspread.authorize(identifiants)
    return gc.open_by_key(GOOGLE_SHEET_ID)
```

En production sur Render, garde la version originale (variable
`GOOGLE_CREDENTIALS_JSON`) : on n'envoie pas de fichier secret sur le dépôt.

---

## Annexe B — `.gitignore` minimal

```
venv/
.env
credentials.json
__pycache__/
```
