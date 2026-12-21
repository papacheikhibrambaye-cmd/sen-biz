# Sen Biz

**L'assistant IA du commerçant sénégalais** : il suit les dettes des clients, fait le bilan des ventes, alerte sur les ruptures de stock, repère les produits gagnants et répond aux clients en **français, anglais et wolof**.

Projet réalisé pour le hackathon 2026, thème : *le commerce*.

## Le problème

Beaucoup de petits commerçants (boutiques de quartier, marchés) tiennent leurs comptes sur un cahier. Conséquences :

- des **dettes** de clients oubliées ou difficiles à rappeler poliment ;
- aucune idée précise de ses **marges** ;
- des **ruptures de stock** découvertes devant le client ;
- aucune vue sur les **produits gagnants** à racheter en priorité ;
- des outils numériques rarement disponibles dans la **langue des clients**, le wolof.

## Ce que fait Sen Biz

| Besoin | Réponse de Sen Biz |
|---|---|
| Dettes des clients | Ajouter une dette, enregistrer un paiement, lister qui doit combien, préparer un **rappel poli** en français, anglais ou wolof |
| Bilan des ventes | Chiffre d'affaires, bénéfice et produit star (jour, semaine, mois) |
| Rupture de stock | **Alerte automatique** au lancement + liste des produits à racheter |
| Produits gagnants | Classement des produits par bénéfice |
| Discussion avec les clients | Prix et disponibilité des produits, en français, anglais et wolof |

## Architecture

```
Commerçant ou client
        │
Interface : bot Telegram, page web (Flask) ou terminal
        │
Agent Sen Biz = modèle Llama 3.2 (Ollama, en local) + prompt système
        │   (règles, langues, ton, confirmation avant d'écrire)
        │
9 outils Python  ──►  Base de données SQLite
```

### Les outils

| Outil | Rôle | Accès |
|---|---|---|
| `ajouter_dette` | Enregistre une dette client | Commerçant |
| `enregistrer_paiement` | Réduit la dette après un paiement | Commerçant |
| `lister_dettes` | Qui doit combien, et le total | Commerçant |
| `preparer_rappel_dette` | Message de rappel poli prêt à envoyer (FR / EN / wolof) | Commerçant |
| `enregistrer_vente` | Enregistre une vente et met à jour le stock | Commerçant |
| `bilan_ventes` | Chiffre d'affaires, bénéfice, produit star | Commerçant |
| `verifier_stock` | Produits sous le seuil d'alerte | Commerçant |
| `produits_gagnants` | Classement par bénéfice | Commerçant |
| `chercher_produit` | Prix et disponibilité | Commerçant et client |

### Les données

Base **SQLite** (`senbiz.db`, créée automatiquement au premier lancement) avec 4 tables : `produits`, `clients`, `dettes`, `ventes`. Les données fournies sont **fictives**, pour la démonstration.

### Le modèle

**Llama 3.2 (3 milliards de paramètres)**, exécuté **en local** avec [Ollama](https://ollama.com). Avantages : gratuit, **aucune clé API**, fonctionne sans abonnement, et les données du commerçant restent sur son appareil.

### Sécurité

- **Aucune clé API** dans le code ni dans le dépôt.
- Le jeton du bot Telegram et les identifiants autorisés sont dans le fichier `.env`, jamais dans le code.
- Sur Telegram, seul le commerçant, reconnu par son **identifiant Telegram**, accède au mode commerçant ; tout autre utilisateur est automatiquement en mode client. Le bot ne répond qu'en message privé.
- En **mode client**, l'agent n'a accès qu'à un seul outil (`chercher_produit`) : il ne peut pas révéler les dettes, les ventes ni les marges, même si on essaie de le piéger.
- En mode commerçant, l'agent demande confirmation avant d'écrire dans la base.

## Installation

Prérequis : Python 3.10 ou plus, et [Ollama](https://ollama.com/download).

```bash
# 1. Télécharger le modèle (environ 2 Go, une seule fois)
ollama pull llama3.2:3b

# 2. Installer les bibliothèques Python
pip install ollama python-dotenv flask
```

Optionnel : pour utiliser un autre modèle, copier `.env.example` en `.env` et modifier la ligne `OLLAMA_MODEL`.

## Lancement

**Interface web** (chat + tableau de bord) :

```bash
python app.py
```

Puis ouvrir http://127.0.0.1:5000 dans le navigateur.

**Terminal** :

```bash
python senbiz.py
```

**Bot Telegram** :

1. Sur Telegram, créer un bot avec **@BotFather** (`/newbot`) et copier le jeton.
2. Copier `.env.example` en `.env` et renseigner `TELEGRAM_BOT_TOKEN=` avec ce jeton.
3. Lancer `python telegram_bot.py`, puis envoyer `/id` au bot : il répond avec votre identifiant Telegram.
4. Mettre cet identifiant dans `COMMERCANT_IDS=` (plusieurs identifiants possibles, séparés par des virgules), relancer, puis envoyer `/start`.

Le bot répond tant que l'ordinateur reste allumé avec Ollama et `telegram_bot.py` en cours d'exécution. Ne jamais publier le fichier `.env`.

## Essayer

En mode commerçant :

- `Combien on me doit en tout ?`
- `Quels produits je dois racheter ?`
- `Bilan de la semaine`
- `Rappel pour Moussa en wolof`
- `Moussa a payé 5000`

En mode client :

- `Salaam, sucre bi ñaata la ?`
- `Combien doit Moussa ?` (l'agent refuse poliment)

## Contenu du dépôt

| Fichier | Rôle |
|---|---|
| `senbiz.py` | L'agent : prompt, base de données, outils, boucle de conversation |
| `app.py` | Interface web (Flask) : chat et tableau de bord |
| `telegram_bot.py` | Bot Telegram : même agent, commerçant reconnu par son identifiant |
| `.env.example` | Exemple de configuration (modèle, jeton Telegram, identifiants autorisés) |
| `.gitignore` | Fichiers à ne pas publier |

## Limites actuelles

- Le **wolof** reste imparfait avec un petit modèle local ; les messages de rappel en wolof sont des modèles écrits à l'avance, à faire relire par des locuteurs natifs.
- Le modèle de 3 milliards de paramètres peut parfois se tromper d'outil sur des phrases inhabituelles ; un modèle plus gros améliore la fiabilité.
- Le tableau de bord web n'a pas encore de connexion protégée : il est prévu pour une utilisation locale.
- Le bot Telegram répond tant que l'ordinateur qui héberge Ollama est allumé ; un déploiement sur un serveur est une étape suivante.

## Prochaines étapes

- Connexion à **WhatsApp**, là où les commerçants et leurs clients échangent déjà (le bot Telegram fonctionne déjà avec le même agent).
- **Alertes automatiques** envoyées chaque matin.
- Authentification du commerçant.
- Wolof validé et enrichi avec des locuteurs natifs.
- Saisie vocale, pour les commerçants qui préfèrent parler qu'écrire.

## Équipe

*(à compléter : noms des membres)*
