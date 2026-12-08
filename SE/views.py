from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.utils.html import escape
from django.core.cache import cache
from datetime import datetime, timedelta
import time  # ← Ajoutez en haut du fichier avec les autres imports
import logging
from .models import Profil, Propriete, RendezVous, Categorie, Favori, Photo
from .forms import InscriptionForm, ConnexionForm

logger = logging.getLogger('SE')

# ═══════════════════════════════════════════════════════════════
# SÉCURITÉ — PROTECTION CONTRE LE BRUTE-FORCE
# ═══════════════════════════════════════════════════════════════
# Verrouillage temporaire basé sur le cache (Redis) après trop d'échecs
# de connexion, par couple (adresse IP + identifiant saisi).

LOGIN_MAX_ATTEMPTS = 5          # échecs tolérés avant verrouillage
LOGIN_LOCKOUT_SECONDS = 300     # durée du verrouillage (5 min)


def _client_ip(request):
    """Récupère l'IP réelle du client, même derrière nginx/proxy."""
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', 'inconnue')


def _bf_key(request, username):
    return f"bf:{_client_ip(request)}:{(username or '').lower()}"


def _bf_is_locked(request, username):
    data = cache.get(_bf_key(request, username))
    return bool(data) and data >= LOGIN_MAX_ATTEMPTS


def _bf_register_failure(request, username):
    key = _bf_key(request, username)
    try:
        count = cache.get(key, 0) + 1
        cache.set(key, count, LOGIN_LOCKOUT_SECONDS)
    except Exception:
        count = 0
    return count


def _bf_reset(request, username):
    try:
        cache.delete(_bf_key(request, username))
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════

def _redirect_by_role(user):
    """EF-A3: Redirige l'utilisateur vers son dashboard selon son rôle."""
    try:
        role = user.profil.role
        return {
            'bailleur': redirect('bailleur'),
            'agent': redirect('agent'),
            'manager': redirect('manager'),
            'client': redirect('client'),
        }.get(role, redirect('accueil'))
    except Profil.DoesNotExist:
        return redirect('accueil')


def _require_role(request, role):
    """Vérifie que l'utilisateur a le rôle attendu."""
    try:
        return request.user.profil.role == role
    except Profil.DoesNotExist:
        return False


def _safe(value):
    """Échappe une valeur pour affichage HTML — anti-XSS."""
    return escape(str(value)) if value else ''


# ═══════════════════════════════════════════════════════════════
# EF-A — GESTION DES ACCÈS ET AUTHENTIFICATION
# ═══════════════════════════════════════════════════════════════

# EF-A2: Inscription (Client ou Bailleur uniquement)
def inscription(request):
    if request.user.is_authenticated:
        return _redirect_by_role(request.user)

    if request.method == 'POST':
        form = InscriptionForm(request.POST)
        if form.is_valid():
            try:
                user = form.save()
                login(request, user)
                messages.success(
                    request,
                    f"✅ Bienvenue {_safe(user.first_name)} ! Votre compte a été créé."
                )
                return _redirect_by_role(user)
            except Exception:
                messages.error(request, "❌ Erreur lors de l'inscription.")
        else:
            for field, errs in form.errors.items():
                for err in errs:
                    messages.error(request, err)
    else:
        form = InscriptionForm()

    return render(request, 'SE/inscription.html', {'form': form, 'page_title': 'Inscription'})


# EF-A3: Connexion
def connexion(request):
    if request.user.is_authenticated:
        return _redirect_by_role(request.user)

    if request.method == 'POST':
        username_saisi = request.POST.get('username', '')

        # SÉCURITÉ: blocage si trop d'échecs récents (anti-brute-force)
        if _bf_is_locked(request, username_saisi):
            logger.warning("Connexion bloquée (brute-force) ip=%s user=%s",
                           _client_ip(request), username_saisi)
            messages.error(
                request,
                "⛔ Trop de tentatives échouées. Réessayez dans quelques minutes."
            )
            return render(request, 'SE/connexion.html',
                          {'form': ConnexionForm(), 'page_title': 'Connexion'})

        form = ConnexionForm(request, data=request.POST)
        if form.is_valid():
            user = authenticate(
                username=form.cleaned_data['username'],
                password=form.cleaned_data['password'],
            )
            if user is not None and user.is_active:
                _bf_reset(request, username_saisi)   # succès → on efface le compteur
                login(request, user)
                if not form.cleaned_data.get('remember_me'):
                    request.session.set_expiry(0)
                messages.success(request, f"✅ Content de vous revoir {_safe(user.first_name)} !")
                return _redirect_by_role(user)

        # Échec: on incrémente le compteur et on avertit
        _bf_register_failure(request, username_saisi)
        logger.info("Échec de connexion ip=%s user=%s",
                    _client_ip(request), username_saisi)
        messages.error(request, "❌ Identifiant ou mot de passe incorrect.")
    else:
        form = ConnexionForm()

    return render(request, 'SE/connexion.html', {'form': form, 'page_title': 'Connexion'})


def deconnexion(request):
    logout(request)
    messages.success(request, "👋 Vous avez été déconnecté avec succès.")
    return redirect('accueil')


# ═══════════════════════════════════════════════════════════════
# EF-E1 / EF-A1 — ACCUEIL (PROPRIÉTÉS PUBLIÉES)
# ═══════════════════════════════════════════════════════════════

def accueil(request):
    """
    EF-E1 / EF-A1: UNIQUEMENT les propriétés publiées
    EF-B1: Filtres (type, usage, option, prix, zone)
    """
    # Récupération des propriétés publiées avec photos
    proprietes = Propriete.objects.filter(
        statut='publiee'
    ).select_related(
        'categorie'
    ).prefetch_related(
        'photos'
    ).order_by('-id')

    # EF-B1: Filtres
    type_filtre   = request.GET.get('type', '').strip()
    usage_filtre  = request.GET.get('usage', '').strip()
    option_filtre = request.GET.get('option', '').strip()
    prix_max      = request.GET.get('prix_max', '').strip()
    zone_filtre   = request.GET.get('zone', '').strip()

    if type_filtre:
        proprietes = proprietes.filter(type_bien=type_filtre)
    if usage_filtre:
        proprietes = proprietes.filter(usage=usage_filtre)
    if option_filtre:
        proprietes = proprietes.filter(option=option_filtre)
    if prix_max:
        try:
            proprietes = proprietes.filter(prix__lte=int(prix_max))
        except ValueError:
            pass
    if zone_filtre:
        proprietes = proprietes.filter(adresse__icontains=zone_filtre)

    # Y a-t-il un filtre actif ? (la page d'accueil "nue" est la plus visitée)
    sans_filtre = not any([type_filtre, usage_filtre, option_filtre, prix_max, zone_filtre])

    # PERF: le regroupement par catégorie fait une requête par catégorie.
    # Quand aucun filtre n'est actif (cas le plus fréquent), on met le
    # résultat en cache quelques secondes (Redis) au lieu de le recalculer
    # à chaque visite.
    categories = list(Categorie.objects.all())

    def _build_par_categorie():
        data = {}
        for cat in categories:
            props = list(proprietes.filter(categorie=cat)[:6])
            if props:
                data[cat] = props
        return data

    if sans_filtre:
        proprietes_par_categorie = cache.get_or_set(
            'accueil_par_categorie', _build_par_categorie, 30
        )
        total_proprietes = cache.get_or_set(
            'accueil_total_proprietes', lambda: proprietes.count(), 30
        )
    else:
        proprietes_par_categorie = _build_par_categorie()
        total_proprietes = proprietes.count()

    # PERF: compteurs d'utilisateurs identiques pour tout le monde → cache 60s
    total_bailleurs = cache.get_or_set(
        'accueil_total_bailleurs',
        lambda: User.objects.filter(profil__role='bailleur').count(), 60
    )
    total_clients = cache.get_or_set(
        'accueil_total_clients',
        lambda: User.objects.filter(profil__role='client').count(), 60
    )

    context = {
        'proprietes': proprietes,
        'proprietes_par_categorie': proprietes_par_categorie,
        'dernieres_proprietes': proprietes[:6],
        'categories': categories,
        'total_proprietes': total_proprietes,
        'total_bailleurs': total_bailleurs,
        'total_clients': total_clients,
        'type_choices': Propriete.TYPE_CHOICES,
        'usage_choices': Propriete.USAGE_CHOICES,
        'option_choices': Propriete.OPTION_CHOICES,
    }
    return render(request, 'SE/accueil.html', context)


# EF-E2: Fiche détaillée d'une propriété
def fiche_propriete(request, pk):
    """
    EF-E2: Fiche détaillée avec image, caractéristiques et prix
    EF-A1: Les visiteurs non authentifiés ne voient pas les coordonnées du bailleur
    """
    propriete = get_object_or_404(Propriete, pk=pk, statut='publiee')
    
    # EF-A1: Masquer les coordonnées du bailleur pour les visiteurs
    montrer_bailleur = request.user.is_authenticated
    
    # EF-B2: Vérifier si le client a ajouté aux favoris
    est_favori = False
    if request.user.is_authenticated and _require_role(request, 'client'):
        est_favori = Favori.objects.filter(client=request.user, propriete=propriete).exists()
    
    # EF-E2: Photos de la propriété
    photos = propriete.photos.all()
    
    # Propriétés similaires
    proprietes_similaires = Propriete.objects.filter(
        statut='publiee',
        type_bien=propriete.type_bien,
        option=propriete.option
    ).exclude(id=propriete.id)[:4]
    
    context = {
        'propriete': propriete,
        'photos': photos,
        'est_favori': est_favori,
        'montrer_bailleur': montrer_bailleur,
        'proprietes_similaires': proprietes_similaires,
        'page_title': f"{propriete.get_type_bien_display()} - {propriete.adresse}",
    }
    return render(request, 'SE/fiche_propriete.html', context)


# ═══════════════════════════════════════════════════════════════
# EF-B — MODULE CLIENT
# ═══════════════════════════════════════════════════════════════

@login_required
def client(request):
    """
    EF-B2: Favoris (ajouter/consulter/supprimer)
    EF-B4: Historique des demandes de visite (statut: en_attente, validee, refusee)
    """
    if not _require_role(request, 'client'):
        messages.error(request, "⛔ Accès réservé aux clients.")
        return redirect('connexion')

    if request.method == 'POST':
        action = request.POST.get('action')

        # EF-B2: Ajouter aux favoris
        if action == 'ajouter':
            prop = get_object_or_404(Propriete, id=request.POST.get('propriete_id'), statut='publiee')
            _, created = Favori.objects.get_or_create(client=request.user, propriete=prop)
            if created:
                messages.success(request, f"✅ {prop} ajouté aux favoris.")
            else:
                messages.info(request, f"ℹ️ {prop} déjà en favoris.")

        # EF-B2: Supprimer des favoris
        elif action == 'supprimer':
            favori = get_object_or_404(Favori, id=request.POST.get('favori_id'), client=request.user)
            nom = str(favori.propriete)
            favori.delete()
            messages.success(request, f"🗑️ {nom} retiré des favoris.")

        return redirect('client')

    # EF-B2: Liste des favoris
    favoris_qs = Favori.objects.filter(client=request.user).select_related('propriete').order_by('-date_ajout')
    favoris_ids = favoris_qs.values_list('propriete_id', flat=True)
    favoris = Paginator(favoris_qs, 12).get_page(request.GET.get('page'))

    # EF-B4: Historique des demandes de visite
    historique_visites = RendezVous.objects.filter(
        client=request.user
    ).select_related('propriete').order_by('-date', '-heure')

    context = {
        'favoris': favoris,
        'total_favoris': favoris_qs.count(),
        'historique_visites': historique_visites,
        'proprietes_disponibles': Propriete.objects.filter(statut='publiee').exclude(id__in=favoris_ids).order_by('-id')[:20],
        'page_title': 'Mes propriétés favorites',
    }
    return render(request, 'SE/dashboard_client.html', context)


# EF-B3: Demande de visite
@login_required
def rdv(request):
    """
    EF-B3: Demande de visite transmise à l'agent responsable
    """
    propriete_id = request.GET.get('propriete_id') or request.POST.get('propriete_id')
    if not propriete_id:
        messages.error(request, "❌ Veuillez sélectionner une propriété.")
        return redirect('accueil')

    propriete = get_object_or_404(Propriete, id=propriete_id, statut='publiee')

    if not _require_role(request, 'client'):
        messages.error(request, "❌ Seuls les clients peuvent prendre des rendez-vous.")
        return redirect('accueil')

    # EF-B3: Vérifier que l'agent est assigné à la propriété
    if not propriete.agent:
        messages.error(request, "❌ Cette propriété n'a pas d'agent assigné pour le moment.")
        return redirect('accueil')

    if request.method == 'POST':
        date_str = request.POST.get('date', '').strip()
        heure_str = request.POST.get('heure', '10:00').strip()
        
        try:
            date_rdv = datetime.strptime(date_str, '%Y-%m-%d').date()
            heure_rdv = datetime.strptime(heure_str, '%H:%M').time()
        except ValueError:
            messages.error(request, "❌ Format de date ou heure invalide.")
            return redirect(request.path)

        if date_rdv < timezone.now().date():
            messages.error(request, "❌ La date ne peut pas être dans le passé.")
            return redirect(request.path)

        try:
            RendezVous.objects.create(
                client=request.user,
                propriete=propriete,
                date=date_rdv,
                heure=heure_rdv,
                lieu="Agence Immobilière",
                adresse=propriete.adresse,
                statut='en_attente',
            )
            messages.success(request, f"✅ Rendez-vous du {date_rdv.strftime('%d/%m/%Y')} enregistré !")
            return redirect('accueil')
        except Exception:
            messages.error(request, "❌ Erreur lors de la création du rendez-vous.")

    context = {
        'propriete': propriete,
        'aujourd_hui': timezone.now().date().isoformat(),
        'page_title': 'Prendre rendez-vous',
    }
    return render(request, 'SE/rdv.html', context)


# ═══════════════════════════════════════════════════════════════
# EF-C — MODULE BAILLEUR
# ═══════════════════════════════════════════════════════════════

@login_required
def bailleur(request):
    """
    EF-C1: Déposer une annonce (type, usage, option, adresse, surface, prix, description, photos)
    EF-C2: Annonce en attente de validation
    EF-C3: Consulter, modifier ou supprimer ses annonces
    EF-C4: Visualiser le statut des annonces (en_attente, publiee, retiree)
    """
    if not _require_role(request, 'bailleur'):
        messages.error(request, "⛔ Accès réservé aux bailleurs.")
        return redirect('connexion')

    if request.method == 'POST':
        action = request.POST.get('action')

        # EF-C1: Déposer une annonce
        if action == 'ajouter':
            try:
                # Récupérer les photos multiples
                photos = request.FILES.getlist('photos')
                
                # Vérifier qu'il y a au moins une photo
                if not photos:
                    messages.error(request, "❌ Veuillez ajouter au moins une photo.")
                    return redirect('bailleur')

                # 🔧 CORRECTION: Vérifier que l'adresse est renseignée
                adresse = request.POST.get('adresse', '').strip()
                if not adresse:
                    messages.error(request, "❌ L'adresse est obligatoire.")
                    return redirect('bailleur')

                prop = Propriete.objects.create(
                    type_bien=request.POST.get('type_bien'),
                    usage=request.POST.get('usage'),
                    option=request.POST.get('option'),
                    adresse=adresse,  # ✅ Adresse vérifiée
                    surface=float(request.POST.get('surface', 0)),
                    nombre_piece=0,  # Valeur par défaut
                    annee=2000,       # Valeur par défaut
                    prix=int(request.POST.get('prix', 0)),
                    description=request.POST.get('description', '').strip(),
                    categorie_id=request.POST.get('categorie'),
                    bailleur=request.user,
                    statut='en_attente',  # EF-C2: En attente de validation
                )
                
                # Sauvegarder toutes les photos
                for idx, photo in enumerate(photos):
                    Photo.objects.create(
                        propriete=prop,
                        image=photo,
                        est_principale=(idx == 0)
                    )
                
                messages.success(request, f"✅ Annonce déposée ! En attente de validation par un agent.")
            except ValueError as e:
                messages.error(request, logger.exception("Valeur invalide") or "❌ Valeur invalide dans le formulaire.")
            except Exception as e:
                messages.error(request, logger.exception("Erreur dashboard") or "❌ Une erreur est survenue.")

        # EF-C3: Modifier une annonce
        elif action == 'modifier':
            prop = get_object_or_404(Propriete, id=request.POST.get('propriete_id'), bailleur=request.user)
            try:
                # 🔧 CORRECTION: Vérifier que l'adresse est renseignée
                adresse = request.POST.get('adresse', '').strip()
                if not adresse:
                    messages.error(request, "❌ L'adresse est obligatoire.")
                    return redirect('bailleur')

                prop.type_bien = request.POST.get('type_bien')
                prop.usage = request.POST.get('usage')
                prop.option = request.POST.get('option')
                prop.adresse = adresse  # ✅ Adresse vérifiée
                prop.surface = float(request.POST.get('surface', prop.surface))
                prop.prix = int(request.POST.get('prix', prop.prix))
                prop.description = request.POST.get('description', '').strip()
                prop.categorie_id = request.POST.get('categorie')
                
                # Ajout de photos si fournies
                photos = request.FILES.getlist('photos')
                for idx, photo in enumerate(photos):
                    Photo.objects.create(
                        propriete=prop,
                        image=photo,
                        est_principale=(idx == 0 and not prop.photos.exists())
                    )
                prop.save()
                messages.success(request, f"✅ Annonce modifiée avec succès !")
            except ValueError as e:
                messages.error(request, logger.exception("Valeur invalide") or "❌ Valeur invalide dans le formulaire.")
            except Exception as e:
                messages.error(request, logger.exception("Erreur modification") or "❌ Erreur lors de la modification.")

        # EF-C3: Supprimer une annonce
        elif action == 'supprimer':
            prop = get_object_or_404(Propriete, id=request.POST.get('propriete_id'), bailleur=request.user)
            prop.delete()
            messages.success(request, f"🗑️ Annonce supprimée.")

        return redirect('bailleur')

    # ════════════════════════════════════════════════════════════════
    # EF-C4: STATISTIQUES DES ANNONCES
    # ════════════════════════════════════════════════════════════════

    # Récupérer toutes les annonces du bailleur
    proprietes_qs = Propriete.objects.filter(
        bailleur=request.user
    ).select_related('categorie').prefetch_related('photos').order_by('-id')

    # Pagination
    proprietes = Paginator(proprietes_qs, 9).get_page(request.GET.get('page'))

    # Statistiques des statuts (EF-C4)
    total_proprietes = proprietes_qs.count()
    total_en_attente = proprietes_qs.filter(statut='en_attente').count()
    total_publiees = proprietes_qs.filter(statut='publiee').count()
    total_retirees = proprietes_qs.filter(statut='retiree').count()

    # Statistiques par option (vente/location)
    total_vente = proprietes_qs.filter(option='vente').count()
    total_location = proprietes_qs.filter(option='location').count()

    context = {
        'proprietes': proprietes,
        'total_proprietes': total_proprietes,
        'total_en_attente': total_en_attente,
        'total_publiees': total_publiees,
        'total_retirees': total_retirees,
        'total_vente': total_vente,
        'total_location': total_location,
        'categories': Categorie.objects.all(),
        'usage_choices': Propriete.USAGE_CHOICES,
        'bailleur_nom': _safe(request.user.get_full_name() or request.user.username),
        'mois_courant': timezone.now().strftime('%B %Y'),
    }
    return render(request, 'SE/dashboard_bailleur.html', context)


# ═══════════════════════════════════════════════════════════════
# EF-D1 à EF-D4 — MODULE AGENT
# ═══════════════════════════════════════════════════════════════

@login_required
def agent(request):
    """
    EF-D1: Valider ou refuser les annonces des bailleurs
    EF-D2: Traiter les demandes de visite des clients affectés
    EF-D3: Consulter la liste des clients affectés
    EF-D4: Ajouter directement une annonce (agence) sans validation
    """
    if not _require_role(request, 'agent'):
        messages.error(request, "⛔ Accès réservé aux agents.")
        return redirect('accueil')

    if request.method == 'POST':
        action = request.POST.get('action')

        # EF-D1: Valider une annonce
        if action == 'valider_annonce':
            prop = get_object_or_404(Propriete, id=request.POST.get('annonce_id'), statut='en_attente')
            prop.agent = request.user
            prop.publier()
            messages.success(request, f"✅ Annonce {prop.get_type_bien_display()} validée et publiée !")
            return redirect('agent')

        # EF-D1: Refuser une annonce
        elif action == 'refuser_annonce':
            prop = get_object_or_404(Propriete, id=request.POST.get('annonce_id'), statut='en_attente')
            prop.refuser()
            messages.warning(request, f"⚠️ Annonce {prop.get_type_bien_display()} refusée.")
            return redirect('agent')

        # EF-D2: Valider une demande de visite
        elif action == 'valider_rdv':
            rdv = get_object_or_404(RendezVous, id=request.POST.get('rdv_id'), propriete__agent=request.user)
            rdv.valider()
            messages.success(request, f"✅ Rendez-vous du {rdv.date.strftime('%d/%m/%Y')} validé !")
            return redirect('agent')

        # EF-D2: Refuser une demande de visite
        elif action == 'refuser_rdv':
            rdv = get_object_or_404(RendezVous, id=request.POST.get('rdv_id'), propriete__agent=request.user)
            rdv.refuser()
            messages.warning(request, f"⚠️ Rendez-vous du {rdv.date.strftime('%d/%m/%Y')} refusé.")
            return redirect('agent')

        # EF-D4: Ajouter une annonce agence (sans validation) - AVEC PHOTOS MULTIPLES
        elif action == 'ajouter_annonce_agence':
            try:
                # Récupérer les photos multiples
                photos = request.FILES.getlist('photos')
                
                # Vérifier qu'il y a au moins une photo (exigence EF-C1)
                if not photos:
                    messages.error(request, "❌ Veuillez ajouter au moins une photo.")
                    return redirect('agent')

                # Vérifier que l'adresse est renseignée
                adresse = request.POST.get('adresse', '').strip()
                if not adresse:
                    messages.error(request, "❌ La zone géographique est obligatoire.")
                    return redirect('agent')

                # Créer la propriété avec publication directe
                prop = Propriete.objects.create(
                    type_bien=request.POST.get('type_bien'),
                    usage=request.POST.get('usage'),
                    option=request.POST.get('option'),
                    adresse=adresse,
                    surface=float(request.POST.get('surface', 0)),
                    nombre_piece=0,  # Valeur par défaut
                    annee=2000,       # Valeur par défaut
                    prix=int(request.POST.get('prix', 0)),
                    description=request.POST.get('description', '').strip(),
                    categorie_id=request.POST.get('categorie'),
                    agent=request.user,
                    bailleur=request.user,
                    statut='publiee',  # Directement publiée (EF-D4)
                )

                # Sauvegarder toutes les photos
                for idx, photo in enumerate(photos):
                    Photo.objects.create(
                        propriete=prop,
                        image=photo,
                        est_principale=(idx == 0)
                    )

                messages.success(request, f"✅ Annonce agence {prop.get_type_bien_display()} ajoutée et publiée !")

            except ValueError as e:
                messages.error(request, logger.exception("Valeur invalide") or "❌ Valeur invalide dans le formulaire.")
            except Exception as e:
                messages.error(request, logger.exception("Erreur ajout") or "❌ Erreur lors de l'ajout.")
            
            return redirect('agent')

        # 🔧 NOUVEAU: L'agent retire une annonce qu'il a publiée
        elif action == 'retirer_annonce_agent':
            try:
                annonce_id = request.POST.get('annonce_id')
                if not annonce_id:
                    messages.error(request, "❌ Aucune annonce sélectionnée.")
                    return redirect('agent')
                    
                prop = get_object_or_404(Propriete, id=annonce_id, agent=request.user, statut='publiee')
                prop.retirer()  # Méthode définie dans le modèle
                messages.success(request, f"✅ Annonce {prop.get_type_bien_display()} retirée de la publication.")
            except Propriete.DoesNotExist:
                messages.error(request, "❌ Annonce introuvable ou vous n'êtes pas autorisé.")
            except Exception as e:
                messages.error(request, logger.exception("Erreur retrait") or "❌ Erreur lors du retrait.")
            
            return redirect('agent')

    # ── RÉCUPÉRATION DES DONNÉES POUR LE TEMPLATE ──

    # EF-D3: Clients affectés à cet agent
    clients_affectes = User.objects.filter(
        profil__role='client',
        profil__agent=request.user
    ).select_related('profil').distinct()

    # EF-D1: Annonces en attente de validation
    annonces_attente = Propriete.objects.filter(
        statut='en_attente'
    ).select_related('bailleur', 'categorie').order_by('-id')

    # EF-D2: Demandes de visite en attente
    demandes_visite = RendezVous.objects.filter(
        propriete__agent=request.user,
        statut='en_attente'
    ).select_related('client', 'propriete').order_by('date', 'heure')

    # 🔧 NOUVEAU: Annonces publiées par l'agent (pour retrait)
    annonces_publiees_agent = Propriete.objects.filter(
        agent=request.user,
        statut='publiee'
    ).select_related('categorie').order_by('-date_creation')

    # Statistiques pour les cartes
    stats = {
        'total_annonces_agent': annonces_publiees_agent.count(),
    }

    # Calendrier des rendez-vous (7 prochains jours)
    aujourd_hui = timezone.now().date()
    date_fin = aujourd_hui + timedelta(days=7)
    rdv_prochains = RendezVous.objects.filter(
        propriete__agent=request.user,
        date__range=[aujourd_hui, date_fin]
    ).exclude(statut='refusee').exclude(statut='annulee').order_by('date', 'heure')

    calendrier_rdv = []
    jours_semaine = ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche']
    jour_actuel = aujourd_hui
    for _ in range(7):
        rdv_jour = rdv_prochains.filter(date=jour_actuel)
        if rdv_jour.exists():
            calendrier_rdv.append({
                'jour_semaine': jours_semaine[jour_actuel.weekday()],
                'jour_formate': jour_actuel.strftime('%d/%m/%Y'),
                'rdv': rdv_jour,
            })
        jour_actuel += timedelta(days=1)

    # Derniers rendez-vous (10 derniers)
    derniers_rdv = RendezVous.objects.filter(
        propriete__agent=request.user
    ).select_related('client', 'propriete').order_by('-date', '-heure')[:10]

    context = {
        'clients_affectes': clients_affectes,
        'annonces_attente': annonces_attente,
        'demandes_visite': demandes_visite,
        'annonces_publiees_agent': annonces_publiees_agent,  # 🔧 NOUVEAU
        'categories': Categorie.objects.all(),
        'type_choices': Propriete.TYPE_CHOICES,
        'usage_choices': Propriete.USAGE_CHOICES,
        'option_choices': Propriete.OPTION_CHOICES,
        'agent_nom': _safe(request.user.get_full_name() or request.user.username),
        'page_title': 'Dashboard Agent',
        'stats': stats,
        'calendrier_rdv': calendrier_rdv,
        'derniers_rdv': derniers_rdv,
        'mois_courant': timezone.now().strftime('%B %Y'),
    }
    return render(request, 'SE/dashboard_agent.html', context)

# ═══════════════════════════════════════════════════════════════
# EF-A4 / EF-D5 à EF-D8 — MODULE MANAGER
# ═══════════════════════════════════════════════════════════════





@login_required
def manager(request):
    """
    EF-A4: Création d'employé (Agent ou Manager) par le Manager
    EF-D5: CRUD complet sur tous les comptes utilisateurs
    EF-D6: Affecter/réaffecter un client à un agent
    EF-D7: Tableau de bord statistique
    EF-D8: Retirer une annonce publique
    """
    if not _require_role(request, 'manager'):
        messages.error(request, "❌ Accès non autorisé.")
        return redirect('accueil')

    if request.method == 'POST':
        action = request.POST.get('action')

        # EF-A4 / EF-D5: Créer un utilisateur
        if action == 'ajouter_utilisateur':
            username = request.POST.get('username', '').strip()
            email = request.POST.get('email', '').strip()
            
            if not username:
                messages.error(request, "❌ Le nom d'utilisateur est obligatoire.")
                return redirect('manager')
                
            if User.objects.filter(username=username).exists():
                messages.error(request, "❌ Ce nom d'utilisateur est déjà utilisé.")
                return redirect('manager')
                
            if User.objects.filter(email=email).exists():
                messages.error(request, "❌ Cet email est déjà utilisé.")
                return redirect('manager')
                
            try:
                role = request.POST.get('role', 'client')
                password = request.POST.get('password', 'Passer@123')
                
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    first_name=request.POST.get('prenom', '').strip(),
                    last_name=request.POST.get('nom', '').strip(),
                )
                Profil.objects.create(
                    user=user,
                    role=role,
                    telephone=request.POST.get('telephone', '').strip(),
                    adresse=request.POST.get('adresse', '').strip(),
                )
                messages.success(request, f"✅ {_safe(role)} ajouté : {_safe(user.get_full_name())}")
            except Exception as e:
                messages.error(request, logger.exception("Erreur dashboard") or "❌ Une erreur est survenue.")
            
            return redirect('manager')

        # EF-D5: Modifier un utilisateur
        elif action == 'modifier_utilisateur':
            try:
                user_id = request.POST.get('user_id')
                if not user_id:
                    messages.error(request, "❌ Aucun utilisateur sélectionné.")
                    return redirect('manager')
                    
                user = User.objects.get(id=user_id)
                
                email = request.POST.get('email', '').strip()
                if User.objects.filter(email=email).exclude(id=user.id).exists():
                    messages.error(request, "❌ Cet email est déjà utilisé.")
                    return redirect('manager')
                
                username = request.POST.get('username', '').strip()
                if User.objects.filter(username=username).exclude(id=user.id).exists():
                    messages.error(request, "❌ Ce nom d'utilisateur est déjà utilisé.")
                    return redirect('manager')
                
                user.username = username
                user.email = email
                user.first_name = request.POST.get('prenom', '').strip()
                user.last_name = request.POST.get('nom', '').strip()
                
                new_password = request.POST.get('password', '').strip()
                if new_password:
                    if len(new_password) < 8:
                        messages.error(request, "❌ Le mot de passe doit contenir au moins 8 caractères.")
                        return redirect('manager')
                    user.set_password(new_password)
                
                user.save()
                
                if hasattr(user, 'profil'):
                    profil = user.profil
                    profil.role = request.POST.get('role', profil.role)
                    profil.telephone = request.POST.get('telephone', '').strip()
                    profil.adresse = request.POST.get('adresse', '').strip()
                    profil.save()
                    messages.success(request, f"✅ {_safe(user.get_full_name())} modifié.")
                else:
                    messages.error(request, "❌ Profil introuvable.")
            except User.DoesNotExist:
                messages.error(request, "❌ Utilisateur introuvable.")
            except Exception as e:
                messages.error(request, logger.exception("Erreur dashboard") or "❌ Une erreur est survenue.")
            
            return redirect('manager')

        # EF-D5: Supprimer un utilisateur
        elif action == 'supprimer_utilisateur':
            try:
                user_id = request.POST.get('user_id')
                if not user_id:
                    messages.error(request, "❌ Aucun utilisateur sélectionné.")
                    return redirect('manager')
                    
                user = User.objects.get(id=user_id)
                
                if user.id == request.user.id:
                    messages.error(request, "❌ Impossible de supprimer votre propre compte.")
                    return redirect('manager')
                
                if Propriete.objects.filter(bailleur=user).exists():
                    messages.error(request, f"❌ {_safe(user.get_full_name())} a des propriétés.")
                    return redirect('manager')
                
                nom = user.get_full_name()
                role = user.profil.role if hasattr(user, 'profil') else 'utilisateur'
                user.delete()
                messages.success(request, f"✅ {_safe(role)} {_safe(nom)} supprimé.")
            except User.DoesNotExist:
                messages.error(request, "❌ Utilisateur introuvable.")
            except Exception as e:
                messages.error(request, logger.exception("Erreur dashboard") or "❌ Une erreur est survenue.")
            
            return redirect('manager')

        # EF-D6: Affecter un client
        elif action == 'affecter_client':
            try:
                client_id = request.POST.get('client_id')
                agent_id = request.POST.get('agent_id')
                
                if not client_id or not agent_id:
                    messages.error(request, "❌ Veuillez sélectionner un client et un agent.")
                    return redirect('manager')
                    
                cli = User.objects.get(id=client_id, profil__role='client')
                agt = User.objects.get(id=agent_id, profil__role='agent')
                
                cli.profil.agent = agt
                cli.profil.save(update_fields=['agent'])
                
                messages.success(request, f"✅ {_safe(cli.first_name)} affecté à {_safe(agt.first_name)}.")
            except User.DoesNotExist:
                messages.error(request, "❌ Client ou agent introuvable.")
            except Exception as e:
                messages.error(request, logger.exception("Erreur dashboard") or "❌ Une erreur est survenue.")
            
            return redirect('manager')

        # EF-D6: Réaffecter un client
        elif action == 'reaffecter_client':
            try:
                client_id = request.POST.get('client_id')
                nouvel_agent_id = request.POST.get('nouvel_agent_id')
                
                if not client_id or not nouvel_agent_id:
                    messages.error(request, "❌ Veuillez sélectionner un client et un nouvel agent.")
                    return redirect('manager')
                    
                cli = User.objects.get(id=client_id, profil__role='client')
                ancien = cli.profil.agent
                ancien_nom = ancien.first_name if ancien else 'non assigné'
                
                nouvel_agt = User.objects.get(id=nouvel_agent_id, profil__role='agent')
                cli.profil.agent = nouvel_agt
                cli.profil.save(update_fields=['agent'])
                
                messages.success(request, f"✅ {_safe(cli.first_name)} réaffecté.")
            except User.DoesNotExist:
                messages.error(request, "❌ Client ou agent introuvable.")
            except Exception as e:
                messages.error(request, logger.exception("Erreur dashboard") or "❌ Une erreur est survenue.")
            
            return redirect('manager')

        # EF-D8: Retirer une annonce
        elif action == 'retirer_annonce':
            try:
                annonce_id = request.POST.get('annonce_id')
                if not annonce_id:
                    messages.error(request, "❌ Aucune annonce sélectionnée.")
                    return redirect('manager')
                    
                prop = get_object_or_404(Propriete, id=annonce_id, statut='publiee')
                prop.retirer()
                messages.success(request, f"✅ Annonce {prop.get_type_bien_display()} retirée.")
            except Exception as e:
                messages.error(request, logger.exception("Erreur dashboard") or "❌ Une erreur est survenue.")
            
            return redirect('manager')

    # ═══════════════════════════════════════════════════════════════
    # STATISTIQUES (RECALCULÉES À CHAQUE CHARGEMENT)
    # ═══════════════════════════════════════════════════════════════

    now = timezone.now()
    timestamp = int(time.time())

    # ── STATISTIQUES GÉNÉRALES ──
    total_utilisateurs = User.objects.count()
    total_bailleurs = User.objects.filter(profil__role='bailleur').count()
    total_agents = User.objects.filter(profil__role='agent').count()
    total_clients = User.objects.filter(profil__role='client').count()
    total_proprietes_publiees = Propriete.objects.filter(statut='publiee').count()
    total_annonces_attente = Propriete.objects.filter(statut='en_attente').count()

    # ── 1. EF-D7: Propriétés par type (CORRIGÉ AVEC ANNOTATE) ──
    from django.db.models import Count
    
    proprietes_par_type_data = Propriete.objects.values('type_bien').annotate(
        total=Count('id')
    ).order_by('type_bien')
    
    type_labels = dict(Propriete.TYPE_CHOICES)
    proprietes_par_type = []
    
    for item in proprietes_par_type_data:
        proprietes_par_type.append({
            'type': type_labels.get(item['type_bien'], item['type_bien']),
            'total': item['total'],
        })
    
    # Ajouter les types avec 0
    types_existants = [item['type_bien'] for item in proprietes_par_type_data]
    for value, label in Propriete.TYPE_CHOICES:
        if value not in types_existants:
            proprietes_par_type.append({
                'type': label,
                'total': 0,
            })
    
    proprietes_par_type.sort(key=lambda x: x['type'])

    # ── 2. EF-D7: Visites par mois (6 derniers mois) ──
    visites_par_mois = []
    for i in range(5, -1, -1):
        mois = now.month - i
        annee = now.year
        while mois <= 0:
            mois += 12
            annee -= 1
        total = RendezVous.objects.filter(date__year=annee, date__month=mois).count()
        visites_par_mois.append({
            'mois': datetime(annee, mois, 1).strftime('%B %Y'),
            'total': total,
        })

    # ── 3. EF-D7: Annonces en attente de validation ──
    annonces_en_attente = Propriete.objects.filter(
        statut='en_attente'
    ).select_related('bailleur', 'categorie').order_by('-id')

    # ── EF-D5: Liste des utilisateurs (paginée) ──
    tous_les_utilisateurs = User.objects.all().select_related('profil').order_by('-date_joined')
    paginator_utilisateurs = Paginator(tous_les_utilisateurs, 10)
    page_utilisateurs = request.GET.get('page_utilisateurs')
    utilisateurs = paginator_utilisateurs.get_page(page_utilisateurs)

    # ── EF-D6: Listes pour affectation ──
    liste_clients = User.objects.filter(profil__role='client').select_related('profil').order_by('first_name')
    liste_agents = User.objects.filter(profil__role='agent').order_by('first_name')

    # ── EF-D8: Annonces publiées (pour retrait) ──
    annonces_publiees = Propriete.objects.filter(
        statut='publiee'
    ).select_related('bailleur', 'categorie', 'agent').order_by('-date_creation')

    context = {
        # Statistiques générales
        'total_utilisateurs': total_utilisateurs,
        'total_bailleurs': total_bailleurs,
        'total_agents': total_agents,
        'total_clients': total_clients,
        'total_proprietes_publiees': total_proprietes_publiees,
        'total_annonces_attente': total_annonces_attente,
        
        # EF-D7
        'proprietes_par_type': proprietes_par_type,
        'visites_par_mois': visites_par_mois,
        'annonces_en_attente': annonces_en_attente,
        
        # EF-D5
        'utilisateurs': utilisateurs,
        
        # EF-D6
        'liste_clients': liste_clients,
        'liste_agents': liste_agents,
        
        # EF-D8
        'annonces_publiees': annonces_publiees,
        
        # Général
        'manager_nom': _safe(request.user.get_full_name() or request.user.username),
        'page_title': 'Tableau de bord Manager',
        'mois_courant': now.strftime('%B %Y'),
        'timestamp': timestamp,
    }
    return render(request, 'SE/dashboard_manager.html', context)
def propos(request):
    """Page À propos (hors exigences fonctionnelles)"""
    return render(request, 'SE/propos.html', {
        'page_title': 'À propos',
    })