# ADR 0009 — Configuration dans un `.env`, jeton chiffré par Windows hors du dépôt

- **Statut :** Accepté
- **Date :** 2026-12-09
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ double sens techniquement (le stockage est derrière MSAL), 🚪➡️ comme habitude : un secret mal rangé « qui marche » n'est jamais migré
- **Backlog :** D5

## Contexte
Le spike Graph ([spikes/graph_auth](../../spikes/graph_auth/README.md)) a montré ce que Kai doit conserver entre deux lancements :
- **l'ID d'application** : un identifiant **public**, sans valeur pour un attaquant ;
- **le cache de jetons MSAL**, qui contient un **jeton de rafraîchissement** valable plusieurs semaines. **C'est un vrai secret** : qui le vole lit la boîte. MSAL **réécrit** ce cache à chaque rafraîchissement, car Microsoft renouvelle le jeton de rafraîchissement à chaque usage.

Il n'y a ni clé API (moteur = abonnement, ADR 0002) ni mot de passe (OAuth obligatoire sur Outlook.com).

Contraintes particulières : PC Accenture (le dossier `Documents` peut être synchronisé par OneDrive) ; un agent de code (Claude Code) lit les fichiers du dépôt, donc un secret dans le dépôt peut finir dans le contexte d'un LLM.

## Options étudiées
### Option A — Tout dans un `.env` (proposée par Hamza)
- \+ Simple, standard.
- − Le cache MSAL n'est pas une valeur fixe mais un blob que MSAL réécrit : dans un `.env`, cela revient à un fichier de jetons **en clair**.
- − `.gitignore` ne protège que de git, pas de la synchronisation OneDrive ni de la lecture par un agent de code.
- − Habitude qui resterait le jour où Kai lira la vraie boîte.

### Option B — Ne rien stocker (code à saisir à chaque lancement)
- \+ Rien à voler.
- − Pénible au quotidien.

### Option C — Cache MSAL chiffré par Windows (DPAPI, `msal-extensions`), hors du dépôt
- \+ Bibliothèque officielle de Microsoft ; fichier illisible hors de la session Windows d'Hamza ; hors du dépôt, donc jamais dans git ni lu par l'agent de code.
- − Un logiciel malveillant tournant sous la session d'Hamza pourrait le déchiffrer (faiblesse commune à toutes les options sauf B).

### Option D — Gestionnaire d'identification Windows (`keyring`)
- \+ Natif.
- − Taille limitée, que le cache MSAL peut dépasser ; déconseillé par Microsoft pour cet usage.

## Décision
**Séparer la configuration des secrets** (contre-proposition acceptée par Hamza) :
- **`.env`** à la racine, ignoré par git, pour la **configuration non secrète** : `KAI_GRAPH_CLIENT_ID`, `KAI_MAIL_SOURCE`, `KAI_MODEL`. Un `.env.example` versionné documente les variables. **Règle : jamais de secret dans `.env`.**
- **Cache MSAL chiffré par DPAPI** (option C) dans `%LOCALAPPDATA%\kai\msal_cache.bin`, **hors du dépôt**, pour le seul secret.
- La connexion (device code flow) est une **commande séparée** (`uv run kai-login`) ; la capacité Mail ne fait que des acquisitions **silencieuses** et renvoie `AUTH_EXPIRED` si le cache est vide ou expiré. Une capacité ne mène pas d'interaction de connexion au milieu d'une conversation.

## Conséquences
- Positives : aucun secret dans le dépôt ni en clair sur le disque ; Hamza ne manipule jamais de jeton ; le jeton est révocable depuis le compte Microsoft (« Applications ayant accès à votre compte »).
- Négatives / dettes acceptées : solution liée à Windows (DPAPI) ; `msal-extensions` choisit le chiffrement adapté à l'OS si Kai change de machine, mais il faudra le vérifier.
- Ce qui devra être revu, et quand (déclencheur) : au déploiement hors du PC (serveur, cloud : coffre de secrets géré) ; avant tout branchement de la vraie boîte d'Hamza (revoir aussi la durée de vie du jeton et la révocation).

## À revoir si
- Kai quitte le PC Windows d'Hamza.
- Un deuxième secret apparaît (clé API, autre service) : il va dans le même coffre, jamais dans `.env`.
- Kai doit tourner sans session Windows ouverte (tâche planifiée, service) : DPAPI utilisateur ne conviendrait plus.
