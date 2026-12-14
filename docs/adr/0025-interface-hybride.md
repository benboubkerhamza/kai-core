# ADR 0025 — Interface « Jarvis » : une fenêtre native qui affiche du HTML, des vues construites par le code

- **Statut :** Accepté ; à construire
- **Date :** 2026-12-14
- **Décideur :** Hamza
- **Type de porte :** 🚪➡️ pour le contrat d'affichage (vues typées) ; 🚪↔️ pour la technique de la fenêtre
- **Backlog :** D37 · **Spike :** [spikes/desktop_ui](../../spikes/desktop_ui/README.md)

## Contexte
Hamza veut un Kai « comme Jarvis » : ses mails, son agenda s'ouvrent dans de vraies vues, il les ferme, et plus tard il parle à Kai (D38) et lui demande plusieurs choses à la fois (D39). Aujourd'hui, Kai est un chat dans le terminal, et ce que le code affiche (`display`) est du texte.

C'est un outil **personnel** (un seul utilisateur, sa machine) : pas un produit hébergé.

## Options étudiées
- **Q1, la forme** : page web locale (un onglet ; un serveur local à protéger) ; application classique (Electron : Node et Chromium embarqué ; Tauri : Rust ; Qt : plus rigide) ; **hybride** : une fenêtre native (`pywebview`, moteur WebView2 de Windows) qui affiche du HTML, Python et la page se parlant directement.
- **Q2, la technique de la page** : sans outillage (HTML, CSS, un peu de JavaScript) ou un framework (Svelte, React : chaîne d'outils Node).
- **Q3, le contrat d'affichage** : garder le texte, ou des vues typées construites par le code.

Spike (2026-12-14) : installation sous Python 3.14 et WebView2 réussies ; fenêtre prête en 1,4 à 1,7 s ; appels page → Python en 6 à 14 ms **sans serveur réseau** ; un mail piégé affiché par `textContent` reste inerte (script non exécuté, aucune image) ; micro accessible si la page est chargée depuis un fichier — et **accordé sans demande**.

## Décision
**Q1 : l'hybride. Q2 : sans outillage. Q3 : des vues typées.**

1. **Une fenêtre native** (`pywebview`), lancée par `uv run kai-app` ; le terminal (`uv run kai`) reste, pour le développement. Le cœur ne change pas : la fenêtre est une **interface** de plus (`src/kai/interfaces/`), autour de `Kai.handle(message) → Reply`.
2. **La page** : HTML, CSS et un peu de JavaScript, sans framework ni Node ; chargée **depuis un fichier** du paquet.
3. **Vues typées (porte à sens unique)** : une capacité renvoie, en plus du texte, une **vue construite par le code** (modèles Pydantic) : liste de mails, mail complet, brouillon, semaine d'agenda, créneau. La page sait dessiner chaque type ; le terminal garde le texte. Le cerveau ne voit toujours aucune vue (règle 2).
4. **Sécurité de l'affichage (non négociable)** :
   - jamais le HTML d'un mail : le contenu non fiable passe par `textContent`, jamais par `innerHTML` ;
   - une politique de sécurité de contenu stricte (aucun script ni image venus d'ailleurs ; `img-src 'none'` : pas de pixel espion) ;
   - **aucun serveur réseau** : la page parle à Python par le pont direct ;
   - le micro étant accordé sans demande, ces règles sont **vitales** (un script injecté pourrait écouter) ; la voix (D38) devra n'activer le micro que pendant l'écoute, visiblement, ou le lire côté Python ;
   - les confirmations restent lues par le code ; un bouton pour « oui » est permis, un envoi exige toujours de recopier le code.
5. **Premier jet** : la conversation à gauche ; à droite, un espace de **cartes** que Kai ouvre (mails, mail complet, brouillon avec « annule », semaine, créneau), qu'on ferme d'un clic ; une indication de ce que fait Kai (« l'agent mail lit tes mails… »). Puis : raccourci clavier global pour appeler Kai, icône près de l'horloge.

## Conséquences
- Positives : l'effet « Jarvis » (fenêtre à part, cartes, animations) ; aucune surface réseau ; HTML réutilisable le jour d'un serveur personnel (téléphone).
- Négatives / dettes acceptées : une bibliothèque moins répandue qu'Electron ; la page sans framework sera moins confortable si l'interface devient très riche ; chaque capacité doit produire sa vue.
- **« Mettre en prod »** pour cet outil personnel = l'installer proprement sur la machine d'Hamza (commande, raccourci, démarrage avec Windows). Un accès depuis le téléphone ou d'autres utilisateurs serait une autre architecture (une API Kai hébergée, authentifiée) : décision à part, que le cœur indépendant de l'interface rend possible sans réécriture.

## À revoir si
- L'interface devient trop riche pour une page sans framework : passer à Svelte ou React.
- `pywebview` ou WebView2 posent problème (mise à jour, politique d'entreprise).
- Hamza veut Kai sur son téléphone : décider d'un serveur personnel.
