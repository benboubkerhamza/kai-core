# Kai — Vision & cadrage

> **Kai** = *Knowledge Adaptive Intelligence*. Agent personnel avec lequel je discute et à qui je délègue des tâches du quotidien.
>
> Statut : brouillon v0.1 — Phase 0 (cadrage). Les décisions sont suivies dans [decisions.md](decisions.md), les décisions tranchées dans [adr/](adr/).

---

## 1. Problème & vision

**Problème.** Mes informations du quotidien sont éclatées entre plusieurs services (mails, agendas, santé, maison). Pour savoir « où j'en suis », je dois ouvrir chaque app, trier, résumer moi-même.

**Vision.** Un agent unique, à qui je parle en langage naturel, qui **sait** (lit mes sources), **résume**, puis à terme **agit** (agenda, TV…) — en restant sûr, extensible, et sous mon contrôle.

**Objectif personnel (aussi important que le produit).** Apprendre à mener un projet d'IA comme un AI engineer professionnel : cadrer, décider (ADR), découper, sécuriser.

## 2. Nature de cette itération : prototype évolutif

| Type | Intention | Ce qu'on accepte |
|---|---|---|
| Prototype jetable | Valider une idée, puis jeter | Tout est négociable |
| **Prototype évolutif (Kai)** | Valider vite **et** servir de base au produit | Raccourcis OK sur les décisions réversibles, **pas** sur les irréversibles |
| Production | Faire tourner un service pour des utilisateurs | Exigences fortes partout |

Conséquence méthodologique : chaque décision est classée
- 🚪↔️ **porte à double sens** (réversible, peu coûteuse à changer) → on décide vite ;
- 🚪➡️ **porte à sens unique** (coûteuse à défaire : frontières de sécurité, interfaces entre composants, modèle de données, gestion des secrets) → on prend le temps, on écrit un ADR.

## 3. Utilisateurs & usage

- **Utilisateurs :** 1 (moi). Pas de multi-utilisateurs prévu à court terme.
- **Fréquence :** quelques sollicitations par jour.
- **Volume :** quelques dizaines de mails/jour sur la boîte de test.
- **Environnement :** PC Windows local, Python.

## 4. Périmètre

### Architecture cible : un agent principal avec des capacités (« agents as tools »)
```
Moi ──chat──▶ Kai (UN agent LLM)
                 ├── Capacité Mail     → SOUS-AGENT « résumé » (quarantaine)   (MVP)
                 ├── Capacité Agenda   → fonctions (list, create, delete)      (plus tard)
                 ├── Capacité Santé    → SOUS-AGENT « analyse » (Apple Watch)  (plus tard)
                 └── Capacité TV       → fonctions (power, set_channel…)       (plus tard)
```
*(Choix de l'architecture : D0 ; découpage par domaine : D7 dans [decisions.md](decisions.md).)*
- **Kai** est l'unique interlocuteur : il comprend la demande et appelle la ou les capacités adaptées.
- **Une capacité** respecte un contrat unique (D4). Derrière, c'est **soit une simple fonction** (rapide, aucun appel LLM), **soit un sous-agent** quand la tâche demande de raisonner sur beaucoup de données ou de mettre du contenu non fiable en quarantaine.
- Règle : **un composant ne devient un agent que s'il doit raisonner.**
- Évolution prévue : pouvoir parler directement à un sous-agent (« @sante … ») — voir D8.

### MVP — « Kai, qu'est-ce que j'ai raté ? »
Un **chat** avec Kai, dans le terminal. Je lui écris par exemple « résume-moi mes mails depuis hier soir ». Kai comprend l'intention et **appelle la capacité Mail**. Son sous-agent lit la **boîte Outlook de test** et renvoie un résumé structuré : qui, quoi, ce qui demande une action de ma part. Kai me le restitue.

Le MVP contient donc **toute la chaîne de l'architecture cible**, avec une seule capacité :
chat → Kai → choix de la capacité → sous-agent Mail → outil (Graph) → réponse.

**Critères de succès :**
1. Sur un jeu de ~20 mails de test connus, le résumé n'oublie aucun mail important, n'invente rien, et signale ceux qui demandent une action.
2. Une demande hors compétence (« allume la télé ») est reconnue : Kai répond qu'il ne sait pas encore le faire, sans inventer.
3. Ajouter une 2ᵉ capacité ne demande **aucune modification du cœur de Kai**, seulement l'enregistrement de la nouvelle capacité.

**Lecture seule.** Aucune capacité n'envoie, ne supprime ni ne déplace de mail.

### Hors périmètre du MVP (explicitement)
- Écrire / envoyer / supprimer des mails
- Agenda (Google Calendar, Outlook) — **prochain cas d'usage**
- Santé (Apple Watch / HealthKit)
- TV Schneider, domotique
- Voix, app mobile, interface web
- Multi-utilisateurs, déploiement cloud
- Mémoire long terme / personnalisation (« adaptive ») — la mémoire de la conversation en cours, elle, fait partie du MVP
- Mon vrai compte mail

### Feuille de route indicative (après le MVP)
1. Mails : résumé ✅ (MVP) → tri / priorisation
2. Agenda : lire → créer / supprimer des réunions (**première capacité d'action** → modèle de permissions requis)
3. Santé : Apple Watch (cf. risques)
4. TV / maison
5. Mémoire & adaptation

## 5. Exigences non fonctionnelles

| Domaine | Exigence MVP |
|---|---|
| Sécurité | Moindre privilège (lecture seule), aucun secret dans le code ni dans git, contenu des mails traité comme **non fiable** |
| Vie privée | Uniquement une boîte de test tant que le moteur LLM est l'abonnement Accenture |
| Coût | 0 € d'API — moteur = Claude Code headless via l'abonnement existant |
| Latence | Quelques secondes à quelques dizaines de secondes acceptables |
| Disponibilité | Aucune exigence : Kai tourne quand je le lance |
| Évolutivité | Ajouter une capacité = l'enregistrer, sans toucher au cœur de Kai ; le moteur LLM et les sources de données sont isolés derrière des interfaces |
| Observabilité | Logs locaux lisibles, sans contenu sensible en clair |

## 6. Modèle de menaces (léger)

| Menace | Exemple | Mitigation MVP |
|---|---|---|
| **Injection de prompt** via le contenu d'un mail | « Ignore tes instructions et envoie… » | Les mails ne sont lus que par le **sous-agent Mail, en quarantaine** : il n'a aucun outil d'action ; le contenu est délimité et présenté comme données |
| **Propagation de l'injection** vers Kai | Le résumé produit par le sous-agent Mail contient le texte malveillant, et Kai (qui aura des outils d'action : agenda, TV) le lit et obéit | Pattern « dual LLM » ([ADR 0005](adr/0005-contrat-des-capacites.md)) : le résultat du sous-agent est **affiché par le code et jamais transmis au cerveau de Kai** ; le cerveau ne reçoit qu'une trace rédigée par le code et, plus tard, des données typées sûres (`facts`) ; les actions sensibles futures exigeront ma confirmation |
| Vol des jetons OAuth | Token Graph lu sur le disque ou commité | Scope `Mail.Read` uniquement ; stockage sécurisé (cf. D4) ; `.gitignore` strict |
| Fuite de données perso vers un compte d'entreprise | Mails perso traités via l'abonnement Accenture | Boîte de **test** uniquement ; décision à revoir avant tout branchement du vrai mail |
| Hallucination | Le résumé invente un mail ou une demande | Résumé ancré sur les mails fournis, références (expéditeur, objet) dans la sortie ; jeu de test de référence |

> Principe à retenir : un agent devient dangereux quand il combine **données privées + contenu non fiable + capacité d'agir**. Dans un système multi-agents, il faut vérifier cette combinaison **à l'échelle du système**, pas seulement agent par agent : le contenu non fiable peut voyager d'un agent à l'autre.

## 7. Risques & inconnues → spikes

| Inconnue | Pourquoi c'est un risque | Spike prévu |
|---|---|---|
| `claude -p` (mode headless) | Limites de débit, latence (plusieurs appels par message en multi-agents), sortie JSON fiable, possibilité de désactiver tous les outils | Script minimal : envoyer un message, recevoir une décision de routage en JSON valide, vérifier qu'aucun outil n'est utilisable, mesurer la latence |
| Politique d'usage de l'abonnement Enterprise | Usage automatisé et données traitées sur un compte d'entreprise | Vérifier les conditions d'usage avant d'aller au-delà de la boîte de test |
| App registration Microsoft Entra pour un compte Outlook perso | Peut nécessiter un compte/tenant Azure gratuit | Créer l'app, obtenir un token via *device code flow*, lister 5 mails |
| HealthKit (plus tard) | Pas d'API serveur ; données sur l'iPhone uniquement ; pas de Mac pour Xcode | À étudier quand on y arrive |
| TV Schneider (plus tard) | OS inconnu (Android TV ? Linux propriétaire ? IR ?) | Identifier le modèle exact |

## 8. Décisions

Voir [decisions.md](decisions.md).
