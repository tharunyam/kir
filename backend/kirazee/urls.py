"""
URL configuration for kirazee project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application
import delivery.routing

# For WebSocket
application = ProtocolTypeRouter({
    "http": get_asgi_application(),
    "websocket": URLRouter(
        delivery.routing.websocket_urlpatterns
    ),
})

urlpatterns = [
    path('admin/', admin.site.urls),
    path('kirazee/', include('kirazee_app.urls')),
    path('kirazee/business/', include('business.urls')),
    path('kirazee/grocery/', include('consumer.gro_urls')),
    path('kirazee/consumer/', include('consumer.urls')),
    path('kirazee/delivery-partner/', include('delivery.urls')),
    path('kirazee/api/v1/admin/', include('kirazee_admin.urls')),
    path('kirazee/management/', include('management.urls')),
    path('kirazee/api/notifications/', include('notifications.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Always serve static files (needed for DRF admin interface)
urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
