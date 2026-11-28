import atexit
import os

from django.core.wsgi import get_wsgi_application

from config.dependencies import close_web_connections
from config.runtime import secure_environment

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")
secure_environment()
application = get_wsgi_application()

atexit.register(close_web_connections)
