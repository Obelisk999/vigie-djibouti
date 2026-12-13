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
