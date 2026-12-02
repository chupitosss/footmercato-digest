# ⚽ FootMercato Digest

Chaque nouvelle vidéo **longue** de la chaîne YouTube [Foot Mercato](https://www.youtube.com/channel/UCrzDtXyuSBch2u_31JJj-Dw) est résumée en quelques puces et envoyée sur Telegram. 100 % gratuit, sans serveur.

```
⚽ Le PSG relance le dossier Nico Williams

• Le PSG rouvre la piste Nico Williams, l'Athletic ne ferme plus la porte
• Liverpool s'inquiète du rendement de Barcola en Premier League
• Pochettino veut recruter deux joueurs du Barça

▶️ Rebondissement pour Nico Williams au PSG… | JT Foot Mercato
```

## Architecture

```
GitHub Actions (cron 15 min)
  └─ python -m footmercato_digest
       1. feed.py        flux RSS YouTube, playlist UULF (vidéos longues uniquement)
       2. filters.py     nouvelles vidéos, < 48 h, hors Shorts
       3. summarizer/    Gemini analyse la vidéo directement depuis son URL
       4. notifier/      bot Telegram (HTML)
       5. state.py       state/state.json, commité par le workflow
```

| Choix | Pourquoi |
|---|---|
| **Flux RSS `UULF`** | Public, sans clé ni quota. La playlist « long form » exclut déjà Shorts et lives. |
| **Gemini via URL YouTube** | Pas de transcript à récupérer : YouTube bloque les IP de GitHub Actions, Google non. Free tier : 8 h de vidéo/jour. |
| **GitHub Actions + repo public** | Minutes illimitées sur repo public, secrets chiffrés. |
| **État dans le repo** | Pas de base de données. Les commits gardent aussi le repo « actif » (GitHub coupe les crons après 60 jours d'inactivité). |

### Fiabilité
- **Idempotent** : une vidéo n'est marquée « envoyée » qu'après l'envoi Telegram réussi. L'état est sauvegardé après chaque vidéo.
- **Retries** : réseau, 429 et 5xx avec backoff exponentiel. Une vidéo en échec est retentée aux passages suivants. Au bout de 3 échecs, on abandonne et tu reçois une alerte Telegram.
- **Premier lancement** : l'historique du flux est ignoré. Seule la vidéo la plus récente est résumée, comme test de bout en bout.
- **Alertes** : si le workflow plante, un message Telegram t'envoie le lien vers les logs.
- **Secrets** : jamais logués. Le token Telegram, présent dans l'URL, est filtré des logs et des erreurs.
- **Interfaces** `Summarizer` / `Notifier` : on peut ajouter un autre LLM ou un autre canal sans toucher au reste.

## Mise en place (≈ 15 min)

### 1. Créer le bot Telegram
1. Dans Telegram, ouvre **@BotFather** et envoie `/newbot`, puis choisis un nom et un identifiant (ex. `footmercato_digest_bot`).
2. Copie le **token** fourni (format `123456789:AA...`). C'est `TELEGRAM_BOT_TOKEN`.
3. Ouvre ton bot et envoie-lui un message (ex. `/start`). **Obligatoire**, sinon il ne peut pas t'écrire.
4. Dans un navigateur, ouvre `https://api.telegram.org/bot<TON_TOKEN>/getUpdates`. Dans la réponse, `"chat":{"id":123456789,...}` est ton `TELEGRAM_CHAT_ID`.

### 2. Clé API Gemini
1. Va sur [Google AI Studio](https://aistudio.google.com/apikey), connecté avec ton compte Google.
2. Clique sur **Create API key** et copie la clé. C'est `GEMINI_API_KEY`.

> Le free tier n'exige pas de carte bancaire. Sur le free tier, Google peut utiliser les requêtes pour améliorer ses produits : ici ce ne sont que des vidéos publiques.

### 3. Publier sur GitHub
1. Crée un **nouveau repo public** vide sur GitHub (ex. `footmercato-digest`), sans README.
2. Dans ce dossier :
   ```bash
   git init -b main
   git add .
   git commit -m "Initial commit"
   git remote add origin https://github.com/<ton-user>/footmercato-digest.git
   git push -u origin main
   ```

### 4. Ajouter les secrets
Dans le repo, va dans **Settings → Secrets and variables → Actions → New repository secret** et crée :

| Nom | Valeur |
|---|---|
| `GEMINI_API_KEY` | la clé AI Studio |
| `TELEGRAM_BOT_TOKEN` | le token BotFather |
| `TELEGRAM_CHAT_ID` | ton chat id |

### 5. Lancer un premier test
Va dans **Actions → Digest → Run workflow**.
- Sans paramètre : premier lancement normal. Tu reçois le résumé de la dernière vidéo.
- Avec un `video_id` (ex. `DBNgeGLkgtY`) : résume cette vidéo précise, sans toucher à l'état.

Ensuite, tout tourne seul toutes les 15 minutes.

## Développement local

Prérequis : [uv](https://docs.astral.sh/uv/). Il installe aussi Python 3.13, épinglé dans `.python-version`.

```bash
uv sync                                         # dépendances
cp .env.example .env                            # puis remplir les clés
uv run python -m footmercato_digest --dry-run   # affiche les résumés, n'envoie rien
uv run python -m footmercato_digest --video-id DBNgeGLkgtY --dry-run

uv run pytest           # tests (aucun appel réseau réel)
uv run ruff check .     # lint
uv run ruff format .    # formatage
uv run mypy             # typage strict
```

## Configuration

Variables d'environnement, toutes optionnelles sauf les secrets :

| Variable | Défaut | Rôle |
|---|---|---|
| `GEMINI_MODEL` | `gemini-3.8-flash` | Modèle Gemini. Sur GitHub, modifiable via *Settings → Variables* sans toucher au code. |
| `GEMINI_FALLBACK_MODEL` | `gemini-3.6-flash` | Modèle de secours si le principal est surchargé (503) ou hors quota (429). |
| `MAX_VIDEOS_PER_RUN` | `3` | Plafond par exécution (protège le quota). |
| `MAX_VIDEO_AGE_HOURS` | `48` | Ignore les vidéos plus anciennes. |
| `MAX_ATTEMPTS` | `3` | Essais avant abandon et alerte. |
| `YOUTUBE_CHANNEL_ID` | Foot Mercato | Pour suivre une autre chaîne. |

## Dépannage
- **Rien ne se passe** : vérifie l'onglet *Actions*. Les crons GitHub peuvent avoir quelques minutes de retard, et ils sont désactivés sur un fork tant que tu ne les actives pas.
- **`chat not found`** : tu n'as pas envoyé de message à ton bot (étape 1.3), ou le chat id est faux.
- **Erreur 429 Gemini** : quota gratuit atteint. Les vidéos sont retentées au passage suivant.
- **Modèle introuvable** : Google renomme régulièrement ses modèles. Change la variable `GEMINI_MODEL` (liste sur [ai.google.dev/gemini-api/docs/models](https://ai.google.dev/gemini-api/docs/models)).
