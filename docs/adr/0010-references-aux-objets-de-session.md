# ADR 0010 — Références aux objets de session : identifiants seuls, résolveur plus tard

- **Statut :** Accepté
- **Date :** 2026-12-09
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ aujourd'hui (une seule capacité) ; 🚪➡️ après quelques capacités, car le contrat change (elles enregistrent leurs objets)
- **Backlog :** D15 (revue critique du 2026-12-09, C3)

## Contexte
Le cerveau de Kai ne voit jamais le contenu des mails (dual LLM, règle 2). Il ne peut donc pas **désigner** un mail : « réponds au 2ᵉ », « classe ceux-là », « dis-m'en plus sur celui de Paul » sont impossibles, et avec eux le suivi, l'enchaînement (D14) et l'envoi. Lui donner le contenu casserait la règle 2.

## Options étudiées
Principe commun (patron CaMeL, « variables symboliques ») : le **code** tient une table des objets de la session ; chaque objet affiché reçoit un identifiant court (`m1`, `m2`…) ; le cerveau ne manipule que les identifiants, le code les résout.

### Option A — Identifiants seuls
Le cerveau voit l'identifiant et les faits sûrs calculés par le code.
- \+ Aucune donnée d'attaquant n'atteint le cerveau.
- − Hamza désigne par numéro (« m2 », « les mails à traiter »), pas par « le mail de Paul ».

### Option B — Identifiants + adresse de l'expéditeur
- \+ Naturel.
- − L'adresse est choisie par l'attaquant : du texte, même contraint, entre dans le cerveau.

### Option C — Identifiants + résolveur en quarantaine
Le cerveau transmet les mots d'Hamza à un LLM en quarantaine qui renvoie un identifiant existant, affiché par le code avant toute action.
- \+ Naturel, et le cerveau ne lit toujours rien.
- − Un appel de plus ; le résolveur peut être orienté par un mail piégé (sortie bornée aux identifiants existants, affichée, confirmation pour les écritures).

## Décision
**A maintenant, C ensuite** (quand désigner par numéro deviendra pénible). **B rejetée.**

Choix par défaut validés :
- **Durée de vie** : la session (en mémoire).
- **Format** : séquentiel par type (`m1`, `m2` ; `e1` plus tard pour l'agenda). Un même objet garde son identifiant toute la session (clé : identifiant de la source). Un identifiant inexistant est rejeté ; un mauvais identifiant existant se voit, car le code affiche l'objet résolu.
- **Emplacement** : une table générique dans le **cœur** (`ObjectStore`), qui ne connaît pas les mails : elle stocke un objet opaque et ses faits sûrs (`SafeFacts`, ADR 0005 révision 2).
- **Ce que voit le cerveau** : à chaque message, les identifiants récents et leurs faits sûrs.

Implémentation provisoire : la table est **injectée à la construction** des capacités qui en ont besoin (point d'assemblage `build_kai`), sans changer la signature de `run`. D16 (contrat en deux phases, contexte) décidera si elle passe par un contexte d'exécution.

## Conséquences
- Positives : le cerveau peut répondre sur les faits (« lesquels sont à traiter ? » → « m2 et m5 ») et, demain, passer un identifiant à une capacité ; aucune donnée non fiable nouvelle dans son contexte.
- Négatives / dettes acceptées : aucune capacité ne **consomme** encore d'identifiant : la première (par exemple « montre-moi m2 ») est une 2ᵉ capacité, donc attend **D7** (découpage). Le prompt du cerveau change sans évaluation du cerveau (revue, I8) : à couvrir par l'évaluation du cerveau prévue au lot 3. Les faits « à traiter » et « suspect » viennent du classement du LLM : sûrs (des booléens ne portent pas d'instruction) mais influençables par une injection.
- Ce qui devra être revu, et quand : à la première capacité qui consomme un identifiant ; à l'arrivée de C ; quand la mémoire long terme (D9+) voudra persister les objets.

## À revoir si
- Hamza désigne surtout les mails par leur contenu → construire C.
- Le nombre d'objets d'une session alourdit le contexte du cerveau → ne montrer que les plus récents ou les plus pertinents.
- Une capacité a besoin d'exposer une valeur texte au cerveau → refuser ; trouver un fait sûr ou passer par une référence.

## Historique des révisions

### Révision 1 — 2026-12-09 : option C découpée, C1 adoptée tout de suite
Hamza trouve « m1 » trop restrictif (« le mail de la SNCF »). L'option C est découpée en deux niveaux :
- **C1 — recherche par le code** (adoptée par Hamza) : `mail.show` accepte un identifiant **ou** les mots d'Hamza (`query`), cherchés **par le code** (sans LLM, sans accents ni casse, tous les mots) dans l'expéditeur et l'objet **des mails de la session**. Rien n'est relu dans la boîte. Une recherche de texte ne peut pas être « convaincue » par un mail piégé ; un expéditeur qui usurpe un nom apparaît parmi les candidats affichés. Plusieurs résultats → liste avec identifiants, Hamza choisit.
- **C2 — résolveur LLM en quarantaine** : seulement pour les références par le sens (« le mail qui parle de mon voyage »), si C1 ne suffit pas à l'usage.

Pour que le cerveau sache **quel** mail a été trouvé (base de « réponds-lui » plus tard), les faits sûrs admettent un nouveau type, **`Ref`** : un texte au format strict (`^[a-z]{1,3}[1-9][0-9]{0,5}$`), créé par le code, incapable de porter une instruction. `mail.show` renvoie `{"matches": n, "refs": [...]}`.

Limite assumée : seuls les mails déjà affichés dans la session sont cherchés. Chercher dans toute la boîte serait une autre capacité (`mail.search`).
