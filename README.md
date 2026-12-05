# Async FastAPI POC

API REST **multi-tenant** de matching entre personnes à partir de leurs réponses à un questionnaire, avec **traitements asynchrones** (jobs suivis par URL de statut) et déploiement **Cloud Run** piloté par GitHub Actions.

Stack : Python 3.11, FastAPI, SQLAlchemy 2 async (asyncpg), PostgreSQL, Pydantic v2, Google Cloud Tasks, Cloud Run, Docker.

> **Algorithme de matching supprimé.** Ce dépôt est une version publique d'un projet réel. L'algorithme de scoring d'origine (package `matching_generator`) a été **retiré** et remplacé par une implémentation **factice** qui garde exactement la même interface : le score est simplement le pourcentage de réponses identiques entre deux personnes. Il n'a aucune valeur métier, mais il permet de faire tourner l'API, les jobs asynchrones et les tests de bout en bout.

> **Développé entièrement avec [Google Antigravity](https://antigravity.google/).** Tout le code a été écrit par les agents de l'IDE Antigravity. Mon rôle a été de piloter : définir le besoin et l'architecture, découper le travail, relire, tester et corriger la trajectoire.

![Swagger UI](docs/images/swagger.jpg)

## Ce que montre le projet

- **FastAPI entièrement asynchrone** : routes `async`, sessions SQLAlchemy `AsyncSession` sur asyncpg, injection de dépendances (`Depends`) pour la base et l'authentification.
- **Multi-tenant par schéma PostgreSQL** : chaque client a son schéma `client_{id}` et sa table `responses` (JSONB), créés à la volée depuis un template SQL. Les données des clients sont isolées physiquement.
- **Authentification par en-têtes** : `X-client-ID` + `X-API-Key` pour un client, `X-Admin-Key` pour l'administration, `X-Internal-Secret` pour les workers.
- **Jobs asynchrones** sur le modèle *Async Request-Reply* : la requête renvoie `202 Accepted` et des URLs `status` / `result` / `terminate` / `purge`. Le job est exécuté par **Google Cloud Tasks** en production, ou par les `BackgroundTasks` de FastAPI en local, sans changer le code des routes.
- **Imports de masse** : fichiers JSON, ZIP ou CSV (des milliers de lignes), en synchrone ou en asynchrone.
- **Questionnaire versionné** : les poids des questions sont privés et masqués dans la vue client.
- **Moteur de calcul découplé** : `matching_generator` est un package Python indépendant, installable et testé à part, que l'API appelle à travers une interface stable.
- **Secrets hors du code** : GitHub Secrets pour le déploiement, Workload Identity Federation (pas de clé JSON de service account), Google Secret Manager en repli.

## Architecture

```mermaid
flowchart LR
    C["Client<br/>X-client-ID / X-API-Key"] -->|HTTPS| API
    A["Admin<br/>X-Admin-Key"] -->|HTTPS| API

    subgraph CR["Cloud Run"]
        API["FastAPI<br/>routers"]
        W["/internal/worker<br/>X-Internal-Secret"]
        M["matching_generator<br/>(dummy)"]
        API --> M
        W --> M
    end

    API -->|"crée une tâche"| CT["Cloud Tasks<br/>queue"]
    CT -->|"POST + secret"| W

    API -->|asyncpg| DB[("PostgreSQL")]
    W -->|asyncpg| DB

    subgraph DB_S["Schémas PostgreSQL"]
        P["public<br/>clients, questionnaires,<br/>jobs, parameters"]
        T1["client_1.responses"]
        T2["client_2.responses"]
    end
    DB --- DB_S

    GH["GitHub Actions<br/>+ GitHub Secrets"] -->|"build, push, deploy"| CR
```

### Cycle de vie d'un job asynchrone

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant API as FastAPI
    participant DB as PostgreSQL (jobs)
    participant Q as Cloud Tasks / BackgroundTasks
    participant W as Worker

    C->>API: POST /matching/batch-async
    API->>DB: INSERT job (Pending)
    API->>Q: enqueue(job_id)
    API-->>C: 202 Accepted + statusQueryGetUri, resultGetUri...
    Q->>W: POST /matching/internal/worker (X-Internal-Secret)
    W->>DB: status = Running
    W->>W: calcul des matchs
    W->>DB: status = SUCCESS + résultat
    loop polling
        C->>API: GET /jobs/{id}/status
        API-->>C: Pending / Running / SUCCESS
    end
    C->>API: GET /jobs/{id}/result
    API-->>C: résultat du job
```

## Organisation du code

```
app/
  main.py               application FastAPI, enregistrement des routers
  routers/              health, responses, matching, jobs, client, questionnaire
  helpers/
    config.py           configuration (variables d'environnement, Secret Manager)
    db.py               moteur et sessions SQLAlchemy async
    auth.py             vérification des clés client / admin
    jobs.py             gestion des jobs (Cloud Tasks ou BackgroundTasks)
    questionnaires.py   traitement et vue publique des questionnaires
    matching.py, responses.py   accès aux données des clients
  models/               modèles SQLAlchemy et schémas Pydantic
matching_generator/     moteur de matching (implémentation factice) + tests
sql/                    schéma, template de table par client, données de démo
data/                   jeux de données synthétiques (questionnaire, 100 / 1000 réponses)
tests/test.py           scénario fonctionnel de bout en bout contre l'API
.github/workflows/      tests + déploiement Cloud Run
```

## Endpoints

| Méthode | Route | Auth | Rôle |
|---|---|---|---|
| GET | `/health` | | État et version de l'API |
| POST | `/responses/upload` | client | Import d'un fichier ZIP / JSON / CSV |
| POST | `/responses/upload-json` | client | Import d'un tableau JSON |
| POST | `/responses/upload-one` | client | Ajout ou mise à jour d'une personne |
| POST | `/responses/upload-batch-async` | client | Import asynchrone (job) |
| DELETE | `/responses/clear` | client | Suppression des réponses du client |
| GET | `/matching/count` | client | Nombre de personnes |
| GET | `/matching/{person_id}` | client | Les 10 meilleurs matchs d'une personne |
| POST | `/matching/batch` | client | Matchs d'une liste de personnes |
| POST | `/matching/batch-async` | client | Matchs d'une liste, en job asynchrone |
| GET | `/jobs/{id}/status` | | Statut du job |
| GET | `/jobs/{id}/result` | | Résultat du job |
| POST | `/jobs/{id}/terminate` | | Demande d'arrêt |
| POST | `/jobs/{id}/purge` | | Suppression du job |
| GET | `/questionnaire/` | client | Questionnaire du client (sans les poids) |
| GET / POST | `/questionnaire/{id}`, `/questionnaire` | admin | Lecture / création d'un questionnaire |
| GET / POST | `/client/{id}`, `/client` | admin | Lecture / création d'un client (crée son schéma) |

La documentation interactive est sur `/docs` (Swagger UI) et `/redoc`.

## Lancer en local

Prérequis : Docker.

```bash
docker compose up -d --build
```

- API : http://localhost:8080/docs
- PostgreSQL : `localhost:5432` (postgres / postgres), initialisé avec `sql/01`, `03` et `04`.

Les clés de démo créées par `sql/04_seed_demo.sql` : client `1`, clé `demo-api-key` ; clé admin `demo-admin-key`. Sans configuration GCP, les jobs asynchrones s'exécutent dans le processus de l'API.

```bash
# Importer 1000 réponses synthétiques
curl -X POST http://localhost:8080/responses/upload \
  -H "X-client-ID: 1" -H "X-API-Key: demo-api-key" \
  -F "file=@data/responses_demo_1000.zip"

# Matchs d'une personne
curl http://localhost:8080/matching/g2zrf \
  -H "X-client-ID: 1" -H "X-API-Key: demo-api-key"

# Job asynchrone, puis suivi par l'URL renvoyée
curl -X POST http://localhost:8080/matching/batch-async \
  -H "X-client-ID: 1" -H "X-API-Key: demo-api-key" \
  -H "Content-Type: application/json" -d '{"ids": ["g2zrf", "bgvd3"]}'
```

Sans Docker : copier `.env.example` en `.env`, puis `uvicorn app.main:app --reload`.

### Tests

```bash
# Tests unitaires du moteur
PYTHONPATH=matching_generator/src pytest matching_generator/tests

# Scénario de bout en bout contre une API qui tourne
API_URL=http://localhost:8080 CLIENT_ID=1 API_KEY=demo-api-key python tests/test.py
```

## Déploiement sur Cloud Run

Le workflow [`.github/workflows/deploy-cloud-run.yml`](.github/workflows/deploy-cloud-run.yml) lance les tests, construit l'image, la pousse dans Artifact Registry et déploie le service. Aucun secret n'est dans le dépôt : tout est dans **Settings > Secrets and variables > Actions**.

| Secret GitHub | Contenu |
|---|---|
| `GCP_WORKLOAD_IDENTITY_PROVIDER` | Fournisseur Workload Identity Federation (authentification OIDC, sans clé JSON) |
| `GCP_SERVICE_ACCOUNT` | Service account de déploiement |
| `DATABASE_URL` | `postgresql+asyncpg://user:password@host:5432/db` |
| `INTERNAL_SECRET` | Secret partagé entre l'API et ses workers |

| Variable GitHub | Contenu |
|---|---|
| `DEPLOY_ENABLED` | `true` pour activer le déploiement |
| `GCP_PROJECT_ID`, `GCP_REGION` | Projet et région GCP |
| `SERVICE_NAME`, `ARTIFACT_REPOSITORY` | Service Cloud Run et dépôt d'images |
| `TASKS_QUEUE`, `TASKS_SERVICE_ACCOUNT` | File Cloud Tasks et service account qui appelle le worker |
| `BUCKET` | Bucket Cloud Storage des imports asynchrones |

Sur Cloud Run, l'API utilise l'identité du service pour appeler Cloud Tasks. Si `DATABASE_URL` n'est pas injectée, elle est lue dans Google Secret Manager.

## Intérêt pédagogique

Le projet sert de référence pour plusieurs sujets qu'on rencontre dès qu'une API sort du tutoriel :

1. **Async de bout en bout** : pourquoi un driver async (asyncpg) et une `AsyncSession` sont nécessaires pour que `async def` serve à quelque chose, et comment gérer le cycle de vie des sessions avec `Depends`.
2. **Traitements longs hors de la requête HTTP** : le pattern *Async Request-Reply* (202 + URL de statut), la persistance de l'état des jobs, l'annulation et la purge.
3. **Abstraction de l'exécution** : le même code tourne avec Cloud Tasks en production et `BackgroundTasks` en local, ce qui rend le développement et les tests simples.
4. **Multi-tenant** : isolation par schéma PostgreSQL, création dynamique des tables, authentification par client et séparation des droits admin.
5. **Séparation API / moteur métier** : l'algorithme vit dans un package indépendant derrière une interface stable. C'est ce qui a permis de le remplacer par une version factice sans toucher à l'API.
6. **Industrialisation** : Docker, docker compose avec base initialisée, configuration par variables d'environnement, CI/CD GitHub Actions vers Cloud Run, secrets dans GitHub et authentification sans clé (Workload Identity Federation).
7. **Développement piloté par agents IA** : tout le code a été produit dans Antigravity. Le projet montre ce qu'on peut obtenir en pilotant des agents sur une vraie API (cadrage, revue, tests), au lieu d'écrire le code soi-même.
