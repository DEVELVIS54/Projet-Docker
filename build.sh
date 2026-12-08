#!/usr/bin/env bash
# Script de build Render (runtime Python natif).
# Exécuté à chaque déploiement : dépendances, statiques, migrations, démo.
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --noinput
python manage.py migrate --noinput
python manage.py createcachetable   # cache en base (pas de Redis sur Render)

# Comptes et biens de démonstration (idempotent, photos versionnées dans media/).
# Sans DEMO_PASSWORD, les biens sont créés mais on ne peut pas se connecter.
python manage.py seed_demo

# Superutilisateur (optionnel) : DJANGO_SUPERUSER_USERNAME / _PASSWORD / _EMAIL
if [ -n "${DJANGO_SUPERUSER_USERNAME:-}" ] && [ -n "${DJANGO_SUPERUSER_PASSWORD:-}" ]; then
  python manage.py createsuperuser --noinput \
    --username "$DJANGO_SUPERUSER_USERNAME" \
    --email "${DJANGO_SUPERUSER_EMAIL:-admin@example.com}" 2>/dev/null \
    || echo "Superutilisateur déjà existant."
fi
