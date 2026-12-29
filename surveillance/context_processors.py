from django.utils import timezone

from .models import Event


def sentinel_context(request):
    pending = 0
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        pending = Event.objects.filter(acknowledged=False).count()
    return {
        "APP_NAME": "SENTINEL",
        "APP_TAGLINE": "Surveillance Command Center",
        "pending_events_count": pending,
        "now": timezone.localtime(),
    }
