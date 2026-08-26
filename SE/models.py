from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


# ────────────────────────────────────────────
# PROFIL
# ────────────────────────────────────────────

class Profil(models.Model):
    ROLE_CHOICES = [
        ('client', 'Client'),
        ('agent', 'Agent'),
        ('manager', 'Manager'),
        ('bailleur', 'Bailleur'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    telephone = models.CharField(max_length=20, blank=True, null=True)

    # NOUVEAU (EF-A2): adresse demandée lors de l'enregistrement
    # Client (section C) et Bailleur (section B) du cahier des charges
    adresse = models.CharField(max_length=255, blank=True, null=True)

    # NOUVEAU (EF-D3 / EF-D6): affectation directe Client -> Agent
    # Seul un Profil de role='client' utilise ce champ.
    # Renseigné/modifié exclusivement par le Manager (EF-D6).
    agent = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='clients_affectes',
        limit_choices_to={'profil__role': 'agent'},
        help_text="Agent affecté à ce client (rempli uniquement si role='client')"
    )

    # NOUVEAU (EF-C1 / Bailleur "raison sociale" possible)
    raison_sociale = models.CharField(max_length=150, blank=True, null=True)

    def __str__(self):
        return f"{self.user.username} ({self.role})"


# ─────────────────────────────────────────────
# CATEGORIE
# ─────────────────────────────────────────────

class Categorie(models.Model):
    type_categorie = models.CharField(max_length=100)

    def __str__(self):
        return self.type_categorie


# ─────────────────────────────────────────────
# PROPRIETE
# ─────────────────────────────────────────────

class Propriete(models.Model):
    TYPE_CHOICES = [
        ('villa', 'Villa'),
        ('appartement', 'Appartement'),
        ('terrain', 'Terrain'),
        ('bureau', 'Bureau'),
    ]

    OPTION_CHOICES = [
        ('vente', 'Vente'),
        ('location', 'Location'),
    ]

    # NOUVEAU (EF-B1): usage possible du bien — exigé explicitement par
    # le filtre client "type, usage (résidence, bureau, commerce, agriculture)"
    USAGE_CHOICES = [
        ('residence', 'Résidence'),
        ('bureau', 'Bureau'),
        ('commerce', 'Commerce'),
        ('agriculture', 'Agriculture'),
    ]

    STATUT_CHOICES = [
        ('en_attente', 'En attente de validation'),
        ('publiee', 'Publiée'),
        ('retiree', 'Retirée'),
    ]

    type_bien = models.CharField(max_length=50, choices=TYPE_CHOICES)
    option = models.CharField(max_length=10, choices=OPTION_CHOICES)

    # NOUVEAU (EF-B1 / EF-C1): usage(s) possible(s) — champ requis au dépôt
    usage = models.CharField(max_length=20, choices=USAGE_CHOICES)

    adresse = models.CharField(max_length=255)
    surface = models.FloatField()
    nombre_piece = models.IntegerField()
    annee = models.IntegerField()
    prix = models.IntegerField()

    # NOUVEAU (EF-C1): description textuelle de l'annonce — exigée
    # explicitement ("...prix, description et au moins une photo")
    description = models.TextField(blank=True, null=True)

    categorie = models.ForeignKey(Categorie, on_delete=models.CASCADE)
    bailleur = models.ForeignKey(User, on_delete=models.CASCADE, related_name='proprietes_bailleur')
    agent = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='proprietes_agent')

    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='en_attente')

    # Image conservée pour compatibilité (ex: vignette principale),
    # les photos multiples sont désormais gérées par le modèle Photo ci-dessous.
    image = models.ImageField(upload_to='images_proprietes/', null=True, blank=True)

    date_creation = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.get_type_bien_display()} - {self.prix} FCFA ({self.get_statut_display()})"

    # ── Méthodes métier (ENF-9: logique testable) ──

    def publier(self):
        """EF-D1: passage En attente -> Publiée, déclenché par un Agent."""
        self.statut = 'publiee'
        self.save(update_fields=['statut'])

    def refuser(self):
        """EF-D1: l'agent refuse l'annonce du bailleur."""
        self.statut = 'retiree'
        self.save(update_fields=['statut'])

    def retirer(self):
        """EF-D8: le manager retire une annonce publiée."""
        self.statut = 'retiree'
        self.save(update_fields=['statut'])

    def est_visible(self):
        """EF-A1: seules les annonces publiées sont visibles publiquement."""
        return self.statut == 'publiee'

    def a_au_moins_une_photo(self):
        """Contrainte EF-C1: au moins une photo est requise."""
        return self.photos.exists() or bool(self.image)


# ─────────────────────────────────────────────
# PHOTO (NOUVEAU)
# ─────────────────────────────────────────────
# EF-C1 / ENF-11: une propriété doit pouvoir avoir plusieurs photos.
# ENF-11: seul le chemin du fichier est conservé en base, le fichier
# physique reste sur le filesystem (upload_to).

class Photo(models.Model):
    propriete = models.ForeignKey(Propriete, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(upload_to='images_proprietes/')
    est_principale = models.BooleanField(default=False)
    date_ajout = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-est_principale', 'date_ajout']

    def __str__(self):
        return f"Photo de {self.propriete} ({'principale' if self.est_principale else 'secondaire'})"


# ─────────────────────────────────────────────
# FAVORI
# ─────────────────────────────────────────────

class Favori(models.Model):
    client = models.ForeignKey(User, on_delete=models.CASCADE, related_name='favoris')
    propriete = models.ForeignKey(Propriete, on_delete=models.CASCADE, related_name='favoris')
    date_ajout = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('client', 'propriete')

    def __str__(self):
        return f"{self.client.username} - {self.propriete}"


# ─────────────────────────────────────────────
# RENDEZ-VOUS
# ─────────────────────────────────────────────

class RendezVous(models.Model):
    # Vocabulaire aligné strictement sur EF-B4 du cahier des charges
    # ("statut : en attente, validée, refusée") tout en gardant la
    # possibilité pour le client/agent d'annuler après validation.
    STATUT_CHOICES = [
        ('en_attente', 'En attente'),
        ('validee', 'Validée'),
        ('refusee', 'Refusée'),
        ('annulee', 'Annulée'),
    ]

    client = models.ForeignKey(User, on_delete=models.CASCADE, related_name='rendezvous')
    propriete = models.ForeignKey(Propriete, on_delete=models.CASCADE, related_name='rendezvous')

    lieu = models.CharField(max_length=255)
    adresse = models.CharField(max_length=255)
    date = models.DateField()
    heure = models.TimeField()
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='en_attente')

    date_demande = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"RDV {self.client.username} - {self.date} - {self.get_statut_display()}"

    # ── Méthodes métier (EF-D2 / ENF-9) ──

    def valider(self):
        self.statut = 'validee'
        self.save(update_fields=['statut'])

    def refuser(self):
        self.statut = 'refusee'
        self.save(update_fields=['statut'])

    def annuler(self):
        self.statut = 'annulee'
        self.save(update_fields=['statut'])