import atexit
import os

from django.core.asgi import get_asgi_application

from config.dependencies import close_web_connections
from config.runtime import secure_environment

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")
secure_environment()
application = get_asgi_application()

atexit.register(close_web_connections)
