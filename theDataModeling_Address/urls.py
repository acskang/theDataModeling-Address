"""
URL configuration for theDataModeling_Address project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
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
from django.http import HttpResponse
from django.urls import include, path
from django.views.generic import TemplateView


def htmx_ping(request):
    return HttpResponse('pong (htmx OK)')


urlpatterns = [
    path('admin/', admin.site.urls),
    path('__reload__/', include('django_browser_reload.urls')),
    path('', TemplateView.as_view(template_name='home.html'), name='index'),
    path('dev/wiring-check/', TemplateView.as_view(template_name='dev/wiring_check.html'), name='dev-wiring-check'),
    path('dev/htmx-ping/', htmx_ping, name='htmx-ping'),
    path('source-files/', include('source_data.urls')),
    path('dashboard/', include('dashboard.urls')),
    path('addresses/', include('address.urls')),
    path('manual/', include('manual.urls')),
]
