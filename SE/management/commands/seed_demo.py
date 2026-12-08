"""
Données de démonstration pour le site en ligne (Render + Neon).

    python manage.py seed_demo                      # mot de passe lu dans DEMO_PASSWORD
    python manage.py seed_demo --password "xxxxx"

Idempotent : peut être relancé à chaque déploiement (build.sh). Il recrée ou
remet en état :
  - 4 comptes de démo, un par rôle : demo_client, demo_bailleur, demo_agent,
    demo_manager (mot de passe = DEMO_PASSWORD ; sans mot de passe, les comptes
    existent mais on ne peut pas s'y connecter) ;
  - 4 catégories et 10 biens (9 publiés, 1 en attente de validation) dont les
    photos pointent vers les fichiers versionnés dans media/images_proprietes/ ;
  - un rendez-vous en attente et un favori pour le client de démo.

Les autres données (comptes et biens créés par les visiteurs) ne sont pas touchées.
"""
import os
from datetime import time, timedelta

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from SE.models import Categorie, Favori, Photo, Profil, Propriete, RendezVous

PHOTO_DIR = 'images_proprietes/'

COMPTES = [
    # username, rôle, prénom, nom, téléphone, adresse
    ('demo_bailleur', 'bailleur', 'Awa', 'Ouédraogo', '70000001', 'Ouagadougou'),
    ('demo_agent', 'agent', 'Issa', 'Compaoré', '70000002', 'Ouagadougou'),
    ('demo_manager', 'manager', 'Mariam', 'Sawadogo', '70000003', 'Ouagadougou'),
    ('demo_client', 'client', 'Paul', 'Kaboré', '70000004', 'Ouagadougou'),
]

CATEGORIES = ['Villas', 'Appartements', 'Terrains', 'Bureaux']

# La 1re photo de chaque liste est la photo principale.
BIENS = [
    dict(adresse='Pissy, Ouagadougou', type_bien='villa', option='location',
         usage='residence', categorie='Villas', surface=300, nombre_piece=5,
         annee=2015, prix=250000, statut='publiee',
         description="Villa basse dans une cour fermée : grand salon carrelé, "
                     "véranda, cuisine équipée, salle de bain avec baignoire.",
         photos=['A.jpeg', 'WhatsApp_Image_2026-06-29_at_23.58.10_1.jpeg',
                 'WhatsApp_Image_2026-06-29_at_23.58.10_2.jpeg',
                 'WhatsApp_Image_2026-06-29_at_23.58.11.jpeg',
                 'WhatsApp_Image_2026-06-29_at_23.58.11_1.jpeg']),
    dict(adresse='Ouaga 2000, Ouagadougou', type_bien='villa', option='vente',
         usage='residence', categorie='Villas', surface=450, nombre_piece=7,
         annee=2021, prix=185000000, statut='publiee',
         description="Duplex moderne neuf, façade en bardage, terrasse à l'étage, "
                     "quartier calme proche des ambassades.",
         photos=['Duplex-en-vente-Ouaga.jpg', 'Duplex-en-vente-facade-1.jpg']),
    dict(adresse='Karpala, Ouagadougou', type_bien='villa', option='vente',
         usage='residence', categorie='Villas', surface=600, nombre_piece=8,
         annee=2023, prix=350000000, statut='publiee',
         description="Villa de standing avec piscine, patio éclairé et grand salon.",
         photos=['782e37bbd060a3b47c6df987a33c0fb1.jpg',
                 '8dd6b4ca-5beb-4828-b5c8-145fd329db6d.jpeg']),
    dict(adresse='Koulouba, Ouagadougou', type_bien='villa', option='location',
         usage='residence', categorie='Villas', surface=500, nombre_piece=6,
         annee=2012, prix=750000, statut='publiee',
         description="Villa de style soudano-sahélien avec piscine et jardin arboré.",
         photos=['0792c322-4dcc-401b-a4d9-59511f064c50.jpeg', 'ab.jpg']),
    dict(adresse='Sarfalao, Bobo-Dioulasso', type_bien='villa', option='vente',
         usage='residence', categorie='Villas', surface=350, nombre_piece=5,
         annee=2022, prix=120000000, statut='publiee',
         description="Villa contemporaine lumineuse, baies vitrées et piscine.",
         photos=['R_1.jpg', 'R_2.jpg']),
    dict(adresse='Ouaga 2000, Ouagadougou - Zone A', type_bien='villa',
         option='vente', usage='residence', categorie='Villas', surface=700,
         nombre_piece=9, annee=2024, prix=450000000, statut='publiee',
         description="Villa d'architecte sur deux niveaux avec piscine à débordement.",
         photos=['59ec74f336e152e5f67a99512db54541.png']),
    dict(adresse='Zogona, Ouagadougou', type_bien='appartement', option='location',
         usage='residence', categorie='Appartements', surface=110, nombre_piece=4,
         annee=2020, prix=350000, statut='publiee',
         description="Appartement F4 dans une résidence récente, salon spacieux.",
         photos=['ap.jpg', 'R_3.jpg']),
    dict(adresse='Saaba, périphérie de Ouagadougou', type_bien='terrain',
         option='vente', usage='agriculture', categorie='Terrains', surface=5000,
         nombre_piece=0, annee=2024, prix=25000000, statut='publiee',
         description="Terrain clôturé de 5 000 m², titre foncier, accès par piste.",
         photos=['WhatsApp-Image-2026-06-11-at-14.42.38-1-1170x785.jpeg']),
    dict(adresse='Avenue Kwame Nkrumah, Ouagadougou', type_bien='bureau',
         option='location', usage='bureau', categorie='Bureaux', surface=120,
         nombre_piece=4, annee=2022, prix=400000, statut='publiee',
         description="Plateau de bureaux cloisonné en verre, carrelage neuf, "
                     "au cœur du centre-ville.",
         photos=['712523717_862413046920292_1292762093418117000_n.jpg']),
    # En attente : visible dans le tableau de bord de l'agent (à valider)
    dict(adresse='Tampouy, Ouagadougou', type_bien='villa', option='vente',
         usage='residence', categorie='Villas', surface=400, nombre_piece=6,
         annee=2019, prix=95000000, statut='en_attente',
         description="Villa moderne au milieu de la végétation, grandes baies vitrées.",
         photos=['5d4317db3a336b3d1e034fe8_House-Tsi-Afrique-du-sud-800x533.jpeg']),
]


class Command(BaseCommand):
    help = "Crée ou remet en état les comptes et les biens de démonstration (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            '--password',
            default=os.environ.get('DEMO_PASSWORD', ''),
            help="Mot de passe des comptes de démo (défaut : variable DEMO_PASSWORD).",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        password = options['password']
        users = {}
        for username, role, prenom, nom, tel, adresse in COMPTES:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={'email': f'{username}@demo.invalid'},
            )
            user.first_name, user.last_name = prenom, nom
            user.is_active = True
            if password:
                user.set_password(password)
            elif created:
                user.set_unusable_password()
            user.save()
            Profil.objects.update_or_create(
                user=user,
                defaults={'role': role, 'telephone': tel, 'adresse': adresse},
            )
            users[role] = user

        # Le client de démo est suivi par l'agent de démo
        Profil.objects.filter(user=users['client']).update(agent=users['agent'])

        categories = {
            nom: Categorie.objects.get_or_create(type_categorie=nom)[0]
            for nom in CATEGORIES
        }

        biens = []
        manquantes = []
        for data in BIENS:
            data = dict(data)
            fichiers = [PHOTO_DIR + f for f in data.pop('photos')]
            fichiers_ok = [f for f in fichiers if default_storage.exists(f)]
            manquantes += [f for f in fichiers if f not in fichiers_ok]
            data['categorie'] = categories[data['categorie']]
            data['agent'] = users['agent']
            data['image'] = fichiers_ok[0] if fichiers_ok else None
            propriete, _ = Propriete.objects.update_or_create(
                bailleur=users['bailleur'],
                adresse=data.pop('adresse'),
                defaults=data,
            )
            # Photos : exactement la liste versionnée (supprime les uploads
            # éphémères ajoutés en ligne sur ces biens de démo)
            propriete.photos.exclude(image__in=fichiers_ok).delete()
            for i, f in enumerate(fichiers_ok):
                Photo.objects.update_or_create(
                    propriete=propriete, image=f,
                    defaults={'est_principale': i == 0},
                )
            biens.append(propriete)

        # Activité du client de démo : un favori et un rendez-vous en attente
        Favori.objects.get_or_create(client=users['client'], propriete=biens[2])
        RendezVous.objects.update_or_create(
            client=users['client'], propriete=biens[0],
            defaults={
                'lieu': 'Sur place',
                'adresse': biens[0].adresse,
                'date': (timezone.now() + timedelta(days=7)).date(),
                'heure': time(10, 0),
                'statut': 'en_attente',
            },
        )

        # L'accueil met en cache la liste des biens : on la rafraîchit
        try:
            cache.clear()
        except Exception:
            pass

        for f in manquantes:
            self.stderr.write(self.style.WARNING(f"Photo introuvable : {f}"))
        self.stdout.write(self.style.SUCCESS(
            f"Démo prête : {len(users)} comptes, {len(biens)} biens, "
            f"{Photo.objects.filter(propriete__in=biens).count()} photos"
            + ("" if password else " (aucun mot de passe : connexion impossible)")
        ))
