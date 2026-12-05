from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from exchange import views
from exchange.forms import LoginForm

urlpatterns = [
    path("", views.home, name="home"),
    path("signup/", views.signup, name="signup"),
    path("login/", LoginView.as_view(
        template_name="exchange/form.html", authentication_form=LoginForm,
        extra_context={"title": "Вход", "action": "Войти"},
        redirect_authenticated_user=True,
    ), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("groups/new/", views.create_group, name="group-new"),
]
