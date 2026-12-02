# core/urls.py
from django.urls import path
from . import views

urlpatterns = [
    path('', views.tablero_contratistas, name='inicio'),
    path('registro/', views.registro_usuario, name='registro'),
]