from django.urls import path

from . import views

app_name = 'manual'

urlpatterns = [
    path('', views.index, name='index'),
    # search/는 반드시 <path:file>/ catch-all보다 먼저 등록해야 한다 - 순서가 바뀌면
    # <path:file>이 "search"라는 문자열을 파일 ID로 먼저 먹어버려 이 경로가 매치되지 않는다.
    path('search/', views.search, name='search'),
    path('<path:file>/', views.document_fragment, name='document'),
]
