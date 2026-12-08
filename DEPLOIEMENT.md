# Déploiement du site de gestion immobilière — Render Free + Neon Free (0 €)

Architecture en ligne :

- **Application Django** (`gif` + app `SE`) : Render, plan Free « Web Service »,
  runtime Python natif, région Frankfurt. Pas de nginx : WhiteNoise sert les statiques,
  Django sert les photos (`SERVE_MEDIA=True`).
- **Base PostgreSQL** : Neon Free (1 Go, sans expiration, sans carte bancaire), région Frankfurt.
  Ne **jamais** utiliser la base Postgres gratuite de Render : elle expire au bout de 30 jours.
- **Cache** : pas de Redis en ligne. Sans `REDIS_URL` ni `CACHE_HOST`, le cache (accueil,
  anti brute-force de la connexion) utilise une table en base, créée par `build.sh`.
- **Photos des biens** : versionnées dans `media/images_proprietes/`, donc présentes
  à chaque déploiement malgré le disque éphémère de Render.

Nom du service : `immo-gestion`. URL attendue : `https://immo-gestion.onrender.com`
(Render ajoute un suffixe si le nom est pris, ex. `immo-gestion-xxxx.onrender.com`).
Sonde de santé : `/healthz/` → `ok`.

Mêmes comptes Render et Neon que EASY CV.

---

## 1. Créer la base sur Neon

1. https://neon.com → **New Project** (un projet séparé de celui d'EASY CV :
   chaque projet a son propre quota gratuit de 100 h de calcul par mois).
2. Nom : `immo-gestion` ; Postgres 16 ou plus ; région **AWS Europe Central 1 (Frankfurt)**.
3. **Connect** : décocher **Connection pooling** pour obtenir l'URL **directe** (hôte sans `-pooler`).
4. Copier la chaîne de connexion :
   `postgresql://UTILISATEUR:MOT_DE_PASSE@ep-xxxx.eu-central-1.aws.neon.tech/neondb?sslmode=require`
   Elle contient un mot de passe : ne la colle **dans aucun fichier du dépôt**.

## 2. Pousser le code sur GitHub

1. `git status` : `.env` et `db.sqlite3` ne doivent pas apparaître (ils sont dans `.gitignore`).
2. Committer `build.sh`, `render.yaml`, `.env.example`, `.gitattributes`, `DEPLOIEMENT.md`,
   `.github/workflows/`, `SE/management/`, `SE/tests_deploiement.py` et les modifications de
   `gif/settings.py`, `gif/urls.py`, `requirements.txt`, `SE/templates/SE/propos.html`,
   puis pousser la branche `main` (branche par défaut du dépôt `DEVELVIS54/Projet-Docker`).
3. Onglet **Actions** : le workflow **CI** doit être vert.

## 3. Créer le service sur Render

1. https://render.com → **New → Blueprint** → dépôt `Projet-Docker`.
   Render lit `render.yaml` et propose le service `immo-gestion` (plan Free, Frankfurt).
2. Variables à saisir (marquées `sync: false`) :

   | Variable        | Valeur à saisir                                                       |
   |-----------------|-----------------------------------------------------------------------|
   | `DATABASE_URL`  | la chaîne Neon de l'étape 1 (avec `?sslmode=require`)                 |
   | `DEMO_PASSWORD` | un mot de passe (12 caractères ou plus) pour les 4 comptes de démo   |

   Déjà fixées par `render.yaml` (rien à saisir) : `PYTHON_VERSION`, `DJANGO_DEBUG=False`,
   `DJANGO_SECRET_KEY` (générée par Render), `COOKIE_SECURE=True`, `SSL_REDIRECT=True`,
   `SERVE_MEDIA=True`. `ALLOWED_HOSTS` et `CSRF_TRUSTED_ORIGINS` reçoivent automatiquement
   l'hôte Render (`RENDER_EXTERNAL_HOSTNAME`).

   Facultatif (accès à `/admin/`) : `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_PASSWORD`,
   `DJANGO_SUPERUSER_EMAIL`.
3. **Apply**. `build.sh` installe les dépendances, collecte les statiques, applique les
   migrations sur Neon, crée la table de cache et lance `seed_demo`.

Sans Blueprint (« New → Web Service ») : runtime Python 3, plan Free, région Frankfurt,
Build Command `bash build.sh`, Start Command identique à `startCommand` de `render.yaml`,
Health Check Path `/healthz/`, mêmes variables (générer `DJANGO_SECRET_KEY` avec
`python -c "import secrets; print(secrets.token_urlsafe(50))"`).

## 4. Après la création : mettre la vraie URL dans le keep-alive

1. Copier l'adresse affichée par Render (en haut de la page du service).
2. Dans `.github/workflows/keep-alive.yml`, remplacer `https://immo-gestion.onrender.com/healthz/`
   par la vraie adresse + `/healthz/`, committer et pousser.
3. Onglet **Actions** → **Keep-alive** → **Run workflow** pour tester.

## 5. Vérifier

1. `https://<service>.onrender.com/healthz/` affiche `ok`.
2. L'accueil affiche les biens **avec leurs photos**, CSS compris.
3. Une fiche de bien s'ouvre avec sa galerie de photos.
4. Connexion avec un compte de démo (mot de passe = `DEMO_PASSWORD`) :

   | Compte          | Rôle     | Ce qu'on voit                                           |
   |-----------------|----------|---------------------------------------------------------|
   | `demo_client`   | Client   | favoris, rendez-vous en attente                          |
   | `demo_bailleur` | Bailleur | ses 10 biens (dont 1 en attente de validation)          |
   | `demo_agent`    | Agent    | bien à valider, rendez-vous à traiter, client affecté   |
   | `demo_manager`  | Manager  | statistiques, gestion des utilisateurs                  |

---

## Données de démonstration (`seed_demo`)

`python manage.py seed_demo` (lancé par `build.sh` à chaque déploiement) crée ou **remet en
état** : les 4 comptes ci-dessus, 4 catégories, 10 biens (9 publiés, 1 en attente) avec
leurs photos versionnées, un favori et un rendez-vous. Il est idempotent : relancé, il ne crée
pas de doublons et restaure les biens de démo modifiés par les visiteurs. Les autres données
(comptes et annonces créés par les visiteurs) ne sont pas touchées.

Sans `DEMO_PASSWORD`, les biens sont créés mais on ne peut pas se connecter aux comptes de démo.

## Points de vigilance

- **Réveil** : le service s'endort après 15 min sans visite ; la première visite prend
  environ 1 minute. À indiquer sur le CV : « la démo peut mettre 1 minute à démarrer ».
- **Photos envoyées en ligne = éphémères** : une photo ajoutée par un visiteur (bailleur)
  est écrite sur le disque de Render et **disparaît** au prochain redéploiement, redémarrage
  ou mise en veille ; l'annonce reste en base mais son image est cassée. Les photos des biens
  de démo, elles, sont dans git et toujours présentes. Solution gratuite possible plus tard :
  stockage objet externe (Cloudinary Free, bucket S3 compatible) via `django-storages`.
- **Compte manager de démo** : il peut supprimer des utilisateurs et retirer des annonces.
  Chaque déploiement remet la démo en état ; en cas de vandalisme, relancer un déploiement
  (**Manual Deploy → Deploy latest commit**).
- **Heures Render** : 750 h gratuites par mois **pour tout l'espace de travail**, partagées avec
  EASY CV. Avec les deux keep-alive (lun.–ven., 7 h–20 h), compter environ 2 × 290 h par mois,
  plus les visites hors de ces heures. Si le quota est épuisé, Render suspend les services gratuits
  jusqu'au mois suivant.
- **Neon** : 100 h de calcul par mois et par projet, mise en veille après 5 min d'inactivité.

## Lancement local (inchangé)

- **docker compose** (nginx + Django + PostgreSQL + Redis) : comme avant,
  `docker compose up -d --build`, puis http://localhost:8080. Redis reste utilisé
  (`CACHE_HOST=cache` est fixé dans `docker-compose.yml`). Pour avoir les biens de démo :
  `docker compose exec backend python manage.py seed_demo --password "xxxx"`.
- **Sans Docker** (PostgreSQL local, variables `POSTGRES_*` / `DB_HOST`, voir `.env.example`) :
  ```bash
  python manage.py migrate
  python manage.py createcachetable   # nécessaire si aucun Redis n'est configuré (REDIS_URL / CACHE_HOST)
  python manage.py seed_demo --password "xxxx"   # facultatif
  python manage.py runserver
  ```

## Intégration continue (GitHub Actions)

`.github/workflows/ci.yml` se lance à chaque push et pull request sur `main` : migrations
manquantes, tests Django sur PostgreSQL 16 (comme Neon), `check --deploy`, build Render simulé
(`build.sh`), démarrage de gunicorn avec test des pages et d'une photo de bien.
`render.yaml` contient `autoDeployTrigger: checksPass` : Render ne déploie un commit que si
ce workflow est vert. Aucun secret GitHub n'est nécessaire.

## Réveil automatique

`.github/workflows/keep-alive.yml` visite `/healthz/` toutes les 10 minutes, du lundi au
vendredi, de 7 h à 20 h (UTC = heure de Ouagadougou). Les tâches planifiées ne tournent que
depuis la branche par défaut (`main`). GitHub les met en pause après 60 jours sans commit :
onglet **Actions** → **Keep-alive** → **Enable workflow** pour relancer.
