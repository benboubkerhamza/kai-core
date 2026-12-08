# ADR 0003 — Boîte mail de test Outlook, lue via Microsoft Graph

- **Statut :** Accepté (choix de la boîte) · modalités d'authentification à confirmer par le spike Entra
- **Date :** 2026-12-08
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ double sens
- **Backlog :** D2

## Contexte
Le MVP doit résumer des mails. Le moteur LLM passe par l'abonnement Accenture (ADR 0002) → aucune donnée personnelle réelle ne doit y transiter. Comptes disponibles : Gmail, Outlook perso.

## Options étudiées
- **Nouvelle adresse Outlook de test** via Microsoft Graph.
- Nouvelle adresse Gmail de test via Gmail API.
- Vraie boîte mail : ❌ exclue (conformité, vie privée).

## Décision
Une **adresse Outlook dédiée aux tests**, créée par Hamza, alimentée avec des mails de test connus.
- Accès via **Microsoft Graph API**, scope **`Mail.Read` uniquement** (moindre privilège : pas d'envoi, pas de modification).
- Authentification **MSAL en *device code flow*** : client public, **aucun secret d'application** à stocker ; le jeton de rafraîchissement est stocké selon D5.

## Conséquences
- ✅ Aucune donnée réelle exposée ; jeu de test maîtrisé, donc résumés vérifiables.
- ✅ Graph couvre aussi l'agenda Outlook : réutilisable pour la future capacité Agenda.
- ⚠️ Prérequis : une *app registration* Microsoft Entra qui accepte les comptes Microsoft personnels (peut nécessiter un compte Azure gratuit) → spike à faire.
- 🔁 À revoir avant de brancher la vraie boîte (revoir aussi ADR 0002) ou d'ajouter Gmail (nouvelle source de la capacité Mail, cf. D7).
