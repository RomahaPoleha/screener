from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

from django.shortcuts import redirect
from django.contrib.auth import logout as auth_logout

class LogoutGetView(auth_views.LogoutView):
    http_method_names = ['get', 'post', 'options']

    def get(self, request, *args, **kwargs):
        auth_logout(request)
        return redirect('/')

urlpatterns = [
    path('login/', views.CustomLoginView.as_view(), name='login'),
    path('logout/', LogoutGetView.as_view(next_page='/'), name='logout'),
    path('register/', views.register, name='register'),
    path('verify/<str:token>/', views.verify_email, name='verify_email'),
    path('resend-verification/', views.resend_verification, name='resend_verification'),
]