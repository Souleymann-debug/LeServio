# Multi-restaurants — registre & onboarding d'un nouveau client

Ce document complète le `GUIDE.md`. Il décrit l'architecture multi-tenant
et la procédure pour ajouter un restaurant **sans toucher au code**.

---

## 1. Le Google Sheets « registre » (que TOI seul possèdes)

Crée un classeur dédié (≠ des menus des restaurants), avec un onglet nommé
exactement **`Restaurants`** :

| phone_number_id | nom | sheet_id | whatsapp_token | actif |
|-----------------|-----|----------|----------------|-------|
| 123456789012345 | Le Petit Gourmet | 1AbC...menu1 | *(vide)* | Oui |
| 987654321098765 | Chez Karim | 1XyZ...menu2 | EAAxxx... | Oui |
| 555000111222333 | Pizza Bella | 1MnO...menu3 | *(vide)* | Non |

- **phone_number_id** : l'identifiant Meta du numéro WhatsApp du restaurant.
  C'est la **clé de routage** (Meta l'inclut dans chaque message reçu).
- **nom** : nom affiché du restaurant.
- **sheet_id** : l'ID du Google Sheets (onglets `Menu` + `Infos`) de CE resto.
- **whatsapp_token** : laisse **vide** si tous tes numéros sont sous un même
  compte WhatsApp Business (le token par défaut `WHATSAPP_TOKEN` suffit).
  Remplis-le seulement si ce client a son propre compte/token.
- **actif** : `Oui` = en service, `Non` = **suspendu** (ton levier impayé : le
  bot ignore alors les messages de ce numéro). La suspension prend effet en
  ~2 minutes (durée du cache du registre).

> N'oublie pas de **partager** le registre **et chaque Sheets de menu** avec
> l'adresse e-mail du compte de service (rôle **Lecteur**). Sans ça, le bot
> ne lit rien.

Mets l'ID de ce registre dans la variable `REGISTRY_SHEET_ID`.

---

## 2. Comment ça route (rappel technique)

```
Message client --> Meta --> ton webhook unique
                               │
                               ▼
        metadata.phone_number_id  (numéro du restaurant)
                               │
                  lookup dans le registre
                               │
        ┌──────────────────────┴───────────────────────┐
        │ inconnu / actif=Non  →  ignorer silencieusement│
        │ trouvé & actif=Oui   →  lire SON menu,         │
        │                          répondre avec SON num. │
        └────────────────────────────────────────────────┘
```

Un **seul** serveur, un **seul** webhook, autant de restaurants que tu veux.

---

## 3. Ajouter un nouveau restaurant (procédure répétable)

1. **Créer son menu** : duplique ton modèle de Sheets (onglets `Menu` + `Infos`)
   et remplis-le avec ses plats. Partage-le avec le compte de service (Lecteur).
2. **Connecter son numéro WhatsApp** côté Meta :
   - soit tu ajoutes le numéro du restaurant dans **ton** compte WhatsApp
     Business (le plus simple : un seul token pour tous),
   - soit le client garde son propre compte (tu stockes alors son token dans la
     colonne `whatsapp_token`).
   - Récupère l'**identifiant du numéro** (`phone_number_id`).
3. **S'abonner aux messages** : le webhook est déjà le tien ; vérifie juste que
   le numéro est bien rattaché à l'app et abonné au champ `messages`.
4. **Ajouter une ligne** dans le registre : `phone_number_id`, `nom`,
   `sheet_id`, (`whatsapp_token` si besoin), `actif = Oui`.
5. **Tester** : envoie un message au numéro du restaurant → réponse en ~1 min.

Aucun redéploiement : le serveur relit le registre tout seul.

---

## 4. Notes WhatsApp pour le multi-tenant

- **Le plus simple au début** : regroupe les numéros des restaurants sous **ton**
  compte WhatsApp Business (WABA). Un seul token système (sans expiration)
  pilote tous les numéros → colonne `whatsapp_token` vide partout.
- **À plus grande échelle** (vraie plateforme SaaS) : Meta propose le parcours
  « Tech Provider / Embedded Signup » où chaque client connecte SON compte en
  quelques clics, et tu stockes un token par client. C'est plus lourd à mettre
  en place — à viser quand tu auras plusieurs clients payants, pas pour l'MVP.
- Rappel coût : les réponses à des messages clients (fenêtre de service 24 h)
  restent **gratuites** côté Meta, quel que soit le nombre de restaurants.

---

## 5. Idées de facturation adaptées au multi-tenant

- **Suspension instantanée** via `actif = Non` : pratique pour un client qui ne
  paie pas, sans rien supprimer (tu réactives en un clic quand il régularise).
- **Abonnement mensuel par restaurant** (ex. 29–49 €/mois) + frais de mise en
  place. Ton coût marginal par client reste très faible.
- Garde un **tableau de bord léger** plus tard (nombre de messages par resto)
  pour justifier la valeur et préparer des paliers tarifaires.
