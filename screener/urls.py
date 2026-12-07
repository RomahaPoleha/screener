from django.urls import path
from django.shortcuts import redirect
from django.contrib.auth import views as auth_views
from . import views


urlpatterns = [
    path('login/', lambda request: redirect('landing'), name='login'),
    path('register/', lambda request: redirect('landing'), name='register'),
    path('logout/', auth_views.LogoutView.as_view(next_page='/'), name='logout'),
    path('verify/<str:token>/', views.verify_email, name='verify_email'),
    path('resend-verification/', views.resend_verification, name='resend_verification'),
]