# Ajustements effectués (préparation à l'exercice Docker)

Ce document résume les changements apportés au projet original pour le rendre
100% local et prêt pour la conteneurisation, **sans qu'aucun fichier Docker
n'ait été ajouté** — c'est à vous et votre groupe de faire cette partie.

## 1. Suppression des fichiers liés à Railway
- `Procfile` (racine)
- `gif/Procfile`
- `railway.json`

Le projet ne dépend plus d'aucune plateforme de déploiement externe.

## 2. `requirements.txt` réencodé en UTF-8
Le fichier était en UTF-16 (probablement généré sous Windows), ce qui aurait
fait échouer `pip install -r requirements.txt` dans une image Docker Linux.
Contenu inchangé, juste l'encodage corrigé :
```
django
gunicorn
psycopg2-binary
dj-database-url
whitenoise
Pillow
```

## 3. `gif/settings.py` — configuration pilotable par variables d'environnement
Trois blocs ont été modifiés pour lire des variables d'environnement, **avec
des valeurs par défaut identiques à la configuration locale actuelle** :

| Variable              | Valeur par défaut (= comportement actuel) |
|------------------------|--------------------------------------------|
| `DJANGO_SECRET_KEY`    | la clé déjà présente dans le projet         |
| `DJANGO_DEBUG`         | `True`                                      |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,0.0.0.0`               |
| `POSTGRES_DB`          | `immo_db`                                   |
| `POSTGRES_USER`        | `immo_user`                                 |
| `POSTGRES_PASSWORD`    | `5472`                                      |
| `DB_HOST`              | `localhost`                                 |
| `DB_PORT`              | `5432`                                      |

**Conséquence pratique :** vous pouvez lancer le projet exactement comme
avant (`python manage.py runserver`) sans définir aucune variable
d'environnement. Le jour où vous écrirez votre `docker-compose.yml`, il
vous suffira de définir ces mêmes variables (ex. `DB_HOST=database`) pour
que Django se connecte au bon conteneur, sans toucher au code.

Un bonus : l'entrée invalide `'10.47.218.109:8000/'` dans `ALLOWED_HOSTS`
(format incorrect — port et slash ne devraient pas y figurer) a été retirée.

## 4. Ce qui reste à faire par vous (l'exercice)
- Écrire les `Dockerfile` (backend Django/Gunicorn, et Nginx pour le service Web)
- Écrire `docker-compose.yml` orchestrant `web`, `backend`, `database`, `cache`
- Ajouter un service **Cache** (Redis) — non présent actuellement dans le
  projet. Vous pouvez l'intégrer via `CACHES` dans `settings.py`
  (`django.core.cache.backends.redis.RedisCache`, disponible nativement
  depuis Django 4.0, package Python `redis` à ajouter à `requirements.txt`).
- Créer un fichier `.env` avec vos variables (ne pas commiter les vrais
  secrets de prod)
- Rédiger la procédure de déploiement et préparer la démonstration

## Note
- `db.sqlite3` à la racine n'est pas utilisé (le projet est configuré pour
  PostgreSQL) — vous pouvez le supprimer si vous voulez nettoyer le dépôt.
