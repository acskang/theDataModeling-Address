from django.urls import path

from . import views

app_name = 'source_data'

urlpatterns = [
    path('', views.upload_list, name='upload_list'),
    path('upload/', views.upload_form, name='upload_form'),
    path('<int:pk>/', views.upload_detail, name='upload_detail'),
    path('<int:pk>/confirm-dataset/', views.confirm_dataset, name='confirm_dataset'),
    path('<int:pk>/delete/', views.delete_upload, name='delete_upload'),
    path('<int:pk>/run/', views.trigger_run, name='trigger_run'),
    path('<int:pk>/status-fragment/', views.status_fragment, name='status_fragment'),
    path('<int:pk>/run-history-fragment/', views.run_history_fragment, name='run_history_fragment'),
]
