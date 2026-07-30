from django.urls import path

from . import views

app_name = 'dashboard'

urlpatterns = [
    path('', views.index, name='index'),
    path('status-fragment/', views.status_fragment, name='status_fragment'),
    path('runs/<int:pk>/', views.run_detail, name='run_detail'),
    path('runs/<int:pk>/log-download/', views.run_log_download, name='run_log_download'),
]
