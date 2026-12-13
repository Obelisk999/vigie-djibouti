from django.urls import path

from . import api, views

urlpatterns = [
    path("", views.accueil, name="accueil"),
    path("lancer/", views.lancer, name="lancer"),
    path("navires/", views.navires, name="navires"),
    path("capteurs/", views.capteurs, name="capteurs"),
    path("satellite.jpg", views.satellite, name="satellite"),
    path("question/", views.question, name="question"),
    path("epreuve/", views.epreuve, name="epreuve"),
    path("sante/", views.sante, name="sante"),
    path("execution/<str:ident>/", views.execution, name="execution"),
    path("execution/<str:ident>/statut/", views.statut, name="statut"),
    path("execution/<str:ident>/arreter/", views.arreter, name="arreter"),
    path("execution/<str:ident>/briefing/", views.briefing, name="briefing"),
    path("execution/<str:ident>/fiche/", views.fiche, name="fiche"),
    path("execution/<str:ident>/decider/", views.decider, name="decider"),
    path("execution/<str:ident>/signer/", views.signer, name="signer"),
    path("execution/<str:ident>/rapport/", views.rapport_html, name="rapport_html"),
    # L'API de l'application mobile (suivi/api.py)
    path("api/accueil/", api.accueil),
    path("api/capteurs/", api.capteurs),
    path("api/navires/", api.navires),
    path("api/analyses/", api.analyses),
    path("api/analyses/<str:ident>/", api.analyse),
    path("api/analyses/<str:ident>/statut/", api.statut),
    path("api/question/", api.question),
    path("api/epreuve/", api.epreuve),
    path("api/lancer/", api.lancer),
]
