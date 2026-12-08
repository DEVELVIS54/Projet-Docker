"""Tests de la configuration de déploiement (sonde de santé, données de démo)."""
from io import StringIO

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from SE.models import Categorie, Photo, Propriete
from SE.management.commands.seed_demo import BIENS, PHOTO_DIR


class HealthzTests(TestCase):
    def test_healthz(self):
        response = self.client.get('/healthz/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'ok')


class SeedDemoTests(TestCase):
    def setUp(self):
        call_command('seed_demo', password='mot-de-passe-de-test', stdout=StringIO())

    def test_photos_versionnees_presentes(self):
        for bien in BIENS:
            for nom in bien['photos']:
                chemin = settings.MEDIA_ROOT / PHOTO_DIR / nom
                self.assertTrue(chemin.is_file(), f"Photo manquante : {chemin}")

    def test_idempotent(self):
        avant = (User.objects.count(), Categorie.objects.count(),
                 Propriete.objects.count(), Photo.objects.count())
        call_command('seed_demo', password='autre-mot-de-passe', stdout=StringIO())
        apres = (User.objects.count(), Categorie.objects.count(),
                 Propriete.objects.count(), Photo.objects.count())
        self.assertEqual(avant, apres)
        self.assertEqual(Propriete.objects.count(), len(BIENS))

    def test_pages_publiques(self):
        response = self.client.get(reverse('accueil'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '/media/' + PHOTO_DIR)
        bien = Propriete.objects.filter(statut='publiee').first()
        response = self.client.get(reverse('fiche_propriete', args=[bien.pk]))
        self.assertEqual(response.status_code, 200)
        for nom in ('connexion', 'inscription', 'propos'):
            self.assertEqual(self.client.get(reverse(nom)).status_code, 200, nom)

    def test_connexion_comptes_demo(self):
        for username, url in [('demo_client', 'client'), ('demo_bailleur', 'bailleur'),
                              ('demo_agent', 'agent'), ('demo_manager', 'manager')]:
            self.client.logout()
            response = self.client.post(
                reverse('connexion'),
                {'username': username, 'password': 'mot-de-passe-de-test'},
            )
            self.assertRedirects(response, reverse(url), fetch_redirect_response=False)
            self.assertEqual(self.client.get(reverse(url)).status_code, 200, username)
