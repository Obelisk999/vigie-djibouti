"""Variables communes à toutes les pages."""

from django.conf import settings


def en_ligne(request):
    return {"en_ligne": settings.EN_LIGNE}
