from django.urls import path
from . import views
from django.views.generic.base import RedirectView
urlpatterns = [
    path('', views.accueil, name='accueil'),
    path('propriete/<int:pk>/', views.fiche_propriete, name='fiche_propriete'),
    path('inscription/', views.inscription, name='inscription'),
    path('connexion/', views.connexion, name='connexion'),
    path('deconnexion/', views.deconnexion, name='deconnexion'),
    path('client/', views.client, name='client'),
    path('bailleur/', views.bailleur, name='bailleur'),
    path('agent/', views.agent, name='agent'),
    path('manager/', views.manager, name='manager'),
    path('rdv/', views.rdv, name='rdv'),
    path('propos/', views.propos, name='propos'),
]
