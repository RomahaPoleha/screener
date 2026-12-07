from django.urls import path
from django.shortcuts import redirect
from django.contrib.auth import views as auth_views
from django.contrib.auth import logout as auth_logout
from . import views


class LogoutGetView(auth_views.LogoutView):
    http_method_names = ['get', 'post', 'options']

    def get(self, request, *args, **kwargs):
        auth_logout(request)
        return redirect('/')


urlpatterns = [
    path('login/', lambda request: redirect('landing'), name='login'),
    path('register/', lambda request: redirect('landing'), name='register'),
    path('logout/', LogoutGetView.as_view(next_page='/'), name='logout'),
    path('verify/<str:token>/', views.verify_email, name='verify_email'),
    path('resend-verification/', views.resend_verification, name='resend_verification'),
]