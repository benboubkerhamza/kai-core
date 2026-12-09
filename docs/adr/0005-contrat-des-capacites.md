# ADR 0005 — Contrat d'une capacité et circulation des résultats

- **Statut :** Accepté
- **Date :** 2026-12-08
- **Décideur :** Hamza
- **Type de porte :** 🚪➡️ sens unique
- **Backlog :** D4

## Contexte
Kai est un agent unique qui appelle des capacités (ADR 0001). Le LLM décide, le code valide et exécute (ADR 0004). Il faut maintenant fixer **ce qu'est une capacité** : toutes les futures capacités (Mail, Agenda, Santé, TV…) devront respecter ce contrat, ce qui en fait l'interface la plus importante du projet.

Il faut aussi décider **où va le résultat** d'une capacité. Le résultat d'un sous-agent qui a lu des mails est **contaminé** par du contenu non fiable.

Vocabulaire : « Kai » désigne deux choses distinctes.
- Le **programme** : le code Python (boucle, validation, affichage).
- Le **cerveau** : l'appel LLM qui prend les décisions.

## Options étudiées

**Typage des champs**
- Tout en `str` : simple, mais fautes de frappe silencieuses.
- Tout en enums, noms de capacités compris : ajouter une capacité obligerait à modifier un fichier du cœur (casse le critère de succès n°3).
- **Typage sélectif** : enums pour les ensembles stables ou sensibles, `str` validé pour ce qui grandit librement.

**Destination du résultat d'une capacité**
- Le cerveau lit le résultat et le reformule : naturel, mais le cerveau (qui aura des outils d'action) lit du contenu contaminé, et c'est un appel LLM de plus (≈ 8 s).
- **Le code affiche le résultat directement** ; le cerveau ne reçoit qu'une trace rédigée par le code, et éventuellement des données typées sûres (pattern « dual LLM »).

**Interprétation des dates**
- Le code traduit le langage naturel : fragile, trop de formulations possibles.
- **Le LLM convertit en ISO 8601**, le code normalise, borne et affiche la période comprise.

**Erreurs**
- Exceptions propagées jusqu'au cerveau : un message d'erreur externe peut lui aussi être piégé.
- **Codes d'erreur typés** dans le résultat.

## Décision

### Le contrat
```python
class Nature(StrEnum):            # stable : 2 valeurs pour toujours
    FUNCTION = "function"
    SUBAGENT = "subagent"

class Permission(StrEnum):        # sensible : ajouter une permission = revue de sécurité
    MAIL_READ = "mail:read"

class ErrorCode(StrEnum):
    AUTH_EXPIRED = "auth_expired"
    SOURCE_UNAVAILABLE = "source_unavailable"
    INVALID_PARAMS = "invalid_params"
    LLM_UNAVAILABLE = "llm_unavailable"   # ajouté à l'implémentation (révision 1)
    INTERNAL_ERROR = "internal_error"     # ajouté à l'implémentation (révision 1)

class CapabilityResult(BaseModel):
    display: str                    # pour l'humain UNIQUEMENT, jamais transmis au cerveau
    facts: BaseModel | None = None  # types sûrs uniquement, lisibles par le cerveau
    error: ErrorCode | None = None

class Capability[InT: BaseModel](ABC):           # générique (révision 1)
    name: ClassVar[str]                          # "domaine.action", unique, validé à l'enregistrement
    description: ClassVar[str]                   # lue par le cerveau pour choisir : c'est du prompt
    nature: ClassVar[Nature]
    permissions: ClassVar[frozenset[Permission]] # ensemble figé : non modifiable à l'exécution
    input_model: type[InT]                       # valide les paramètres ET génère le schéma JSON du LLM

    @abstractmethod
    def run(self, params: InT) -> CapabilityResult: ...
```
Implémentation : [src/kai/core/contract.py](../../src/kai/core/contract.py).

Règle de typage : **on type fortement ce qui est stable ou sensible, on laisse ouvert (mais validé) ce qui grandit.**

### La circulation d'une demande
```
1. Moi        → « fais-moi un résumé de mes mails »
2. Code       → envoie le message au CERVEAU (claude -p, sans outils)
3. Cerveau    → décision JSON : call_capability mail.summarize, since=…
4. Code       → valide la décision (schéma + sens), puis appelle la capacité
5. Capacité   → renvoie un CapabilityResult AU CODE
6. Code       → m'affiche `display` directement
7. Code       → ajoute à l'historique du cerveau une trace qu'IL rédige :
                « [mail.summarize : succès, période 08/12 00:00 → maintenant] »
   Fin : aucun nouvel appel au cerveau.
```

### Ce que le cerveau reçoit
| Cas | Le cerveau reçoit |
|---|---|
| Succès | Nom de la capacité, statut, paramètres validés (ex. la période) |
| Échec | Nom de la capacité + `ErrorCode` |
| `facts` présent (après le MVP) | Les données typées : `int`, `bool`, enums, adresses e-mail validées |
| **Jamais** | `display`, contenu des sources, messages d'erreur externes, tout texte libre dérivé d'une source non fiable |

### Les dates
Le LLM convertit en ISO 8601 (il reçoit la date, l'heure et le fuseau actuels). Le code :
1. ajoute le fuseau local si absent ;
2. rejette les dates futures et celles de plus de 30 jours ;
3. **affiche la période comprise** (« Mails depuis aujourd'hui 00:00 »), pour qu'une mauvaise interprétation soit visible.

### Les erreurs
Une capacité **ne laisse jamais remonter d'exception** : elle les intercepte, les journalise et renvoie un `ErrorCode`.

## Conséquences
- ✅ **Sécurité** : le cerveau ne lit jamais de contenu non fiable. Une injection dans un mail ne peut pas atteindre celui qui, demain, aura des outils d'action. Le filtre est garanti **par les types**, pas par une consigne donnée au LLM.
- ✅ **Vitesse** : pas de reformulation finale, soit ≈ 8 s de gagnées par demande.
- ✅ **Extensibilité** : une capacité = une classe enregistrée ; le cœur ne change pas. La liste fermée des capacités et les schémas JSON transmis au LLM sont générés automatiquement.
- ✅ **Une seule déclaration, trois usages** : le modèle `Input` valide, génère le schéma JSON et documente.
- ⚠️ **Limite fonctionnelle** : sans `facts`, le cerveau ne peut pas enchaîner deux capacités à partir d'un contenu (« résume mes mails et cale une réunion avec ceux qui l'ont demandé »). Réponse prévue : le canal `facts` ; et pour les questions de suivi sur un mail précis, le handoff direct vers le sous-agent (D8).
- ⚠️ **Risque résiduel accepté** : certaines valeurs de `facts` sont choisies par un tiers (ex. l'adresse d'un expéditeur, comme `ignore-tes-instructions@evil.com`). Risque faible : format contraint et court, et ces valeurs ne servent que de **paramètres**, jamais de consignes. À réévaluer quand `facts` sera utilisé.
- 🔁 À revoir si : une capacité a besoin d'un appel asynchrone ou d'un flux en continu (streaming) ; on expose les capacités en MCP (adaptateur au-dessus de ce contrat) ; le canal `facts` doit transporter un nouveau type de valeur.

## Historique des révisions

### Révision 1 — 2026-12-08, à l'implémentation du squelette
Ajustements apportés par le code, sans changer l'esprit de la décision :
- `Input` → **`input_model`** : convention de nommage Python (un attribut n'est pas une classe).
- `Capability` devient **générique** (`Capability[InT]`) : `run` reçoit le type exact de ses paramètres, et `mypy` le vérifie. Avec `run(self, params: BaseModel)`, chaque capacité aurait dû faire des conversions de type non vérifiées.
- Deux codes d'erreur ajoutés : **`LLM_UNAVAILABLE`** (le moteur ne répond pas) et **`INTERNAL_ERROR`** (bug, ou exception interceptée par le filet de sécurité). Le contrat d'origine ne couvrait que les erreurs de la source.
- Précision de principe, issue du test réel : **les chiffres affichés à Hamza sont calculés par le code**, jamais écrits par le LLM (le premier essai annonçait « trois mails à traiter » alors que la liste en contenait quatre). Même logique que « le code garantit qu'aucun mail n'est oublié ni inventé ».

### Révision 2 — 2026-12-09, après la revue critique (lot 1)
La revue a montré que plusieurs garanties de cet ADR n'étaient tenues que par convention. Elles sont désormais imposées par le code :
- **`facts` est de type `SafeFacts`** : une classe qui refuse, dès sa définition, tout champ pouvant porter du texte libre (`str`, `bytes`, `dict`…). Seuls `bool`, `int`, `float`, `date`, `datetime`, enums, `Literal`, `None` et leurs conteneurs passent. La phrase « garanti par les types » devient vraie.
- **Le cœur nettoie tout `display`** (caractères de contrôle de terminal, contrôles bidirectionnels) avant affichage, quelle que soit la capacité.
- **Les exceptions sont journalisées sans leur message** (type et emplacement seulement), dans le cœur comme dans la capacité Mail.

Restent à traiter (lot 2) : `permissions` et `nature` ne sont toujours appliquées par rien (D17), et le contrat n'a ni contexte ni phase de proposition (D16).
