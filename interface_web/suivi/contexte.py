"""Variables communes à toutes les pages."""

from django.conf import settings


def en_ligne(request):
    return {"en_ligne": settings.EN_LIGNE}


def compte(request):
    """Le compte connecté et ses droits : les pages n'affichent que les boutons permis."""
    from . import comptes
    c = getattr(request, "compte", None)
    return {"compte": c if c is not comptes.POSTE_LOCAL else None, "droits": comptes.droits(c), "comptes_actifs": comptes.actifs(),
            "poste_local": c is comptes.POSTE_LOCAL, "lecture_publique": settings.LECTURE_PUBLIQUE}


# Les rubriques du site, dans l'ordre du menu : (nom de l'adresse, intitulé, icône SVG 24 × 24)
LIENS = [
    ("accueil", "Accueil", '<path d="M10 21l1-13h2l1 13M8 8h8M12 3v5M5 21h14M7 5l-3-1M17 5l3-1"/>'),
    ("maintenant", "En ce moment", '<circle cx="12" cy="12" r="4"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/>'),
    ("detroit", "Le détroit", '<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5l-2 5-5 2 2-5z"/>'),
    ("les_navires", "Les navires", '<path d="M3 15l2.5 5h13L21 15zM6 15V9h12v6M12 4v5M9 12h1M14 12h1"/>'),
    ("previsions", "Prévisions", '<path d="M3 17l5-5 4 3 8-8M15 7h5v5"/>'),
    ("evenements", "Événements", '<path d="M3 7h18v11H3zM7 7v11M11 7v11M15 7v11M19 7v11"/>'),
    ("epreuve", "À l'épreuve", '<path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2"/>'),
    ("journal", "Journal de bord", '<path d="M5 4.5A1.5 1.5 0 0 1 6.5 3H19v15H6.5A1.5 1.5 0 0 0 5 19.5zM5 19.5A1.5 1.5 0 0 0 6.5 21H19M9 7h6M9 10h4"/>'),
]


def liens(actif: str | None = None) -> list[dict]:
    from django.urls import reverse
    return [{"nom": n, "label": l, "icone": i, "adresse": reverse(n), "actif": n == actif} for n, l, i in LIENS]


def navigation(request):
    """Le menu de toutes les pages, avec la page en cours marquée."""
    m = getattr(request, "resolver_match", None)
    return {"liens": liens(m.url_name if m else None)}
