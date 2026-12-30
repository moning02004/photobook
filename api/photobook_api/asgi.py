import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "photobook_api.settings.product")

application = get_asgi_application()
