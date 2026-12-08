# ADR 0002 — Moteur LLM : Claude Code en mode headless (`claude -p`)

- **Statut :** Accepté
- **Date :** 2026-12-08
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ double sens (à condition d'isoler le moteur)
- **Backlog :** D1

## Contexte
Pas de clé API, et pas de budget API pour l'instant. L'abonnement Claude Enterprise disponible est **celui d'Accenture** : il ne doit traiter **aucune donnée personnelle réelle** (d'où la boîte mail de test, ADR 0003).

## Options étudiées
- **`claude -p` via l'abonnement** : 0 €, modèle de pointe ; mais ≈ 8 s par appel, dont ≈ 4 s de démarrage du CLI ([spike](../../spikes/claude_headless/README.md)).
- Clé API Anthropic : stable, streaming, rapide ; mais coûteuse.
- Modèle local (Ollama) : gratuit, 100 % local ; qualité inférieure, besoin de matériel.

## Décision
`claude -p`, appelé avec les réglages validés par le spike : `--tools ""`, `--strict-mcp-config`, `--no-session-persistence`, `--disable-slash-commands`, `--system-prompt`, `--output-format json`, `--json-schema`, exécution dans un **dossier vide**.

**Condition de réversibilité :** aucun code n'appelle `claude` directement. Tout passe par une interface `LLMClient`. Changer de moteur = écrire une nouvelle implémentation de cette interface.

## Conséquences
- ✅ 0 € ; résultats de qualité dès le MVP.
- ⚠️ Latence ≈ 8 s par appel : le nombre d'appels par message devient une contrainte de conception.
- ⚠️ Dépendance à un CLI dont les options peuvent évoluer → les appels sont centralisés dans une seule implémentation.
- ⚠️ Conformité : **données de test uniquement** tant que le moteur passe par l'abonnement Accenture.
- 🔁 À revoir si : branchement de données réelles (conformité), besoin de réactivité (voix, < 2 s), ou limites de débit de l'abonnement atteintes.
