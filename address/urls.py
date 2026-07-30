from django.urls import path

from . import views

app_name = 'address'

urlpatterns = [
    path('', views.search, name='search'),
    path('sigungu-options/', views.sigungu_options, name='sigungu_options'),
    path('<int:pk>/', views.detail, name='detail'),
]
