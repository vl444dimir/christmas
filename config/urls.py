from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from exchange import views
from exchange import group_views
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
    path("join/", group_views.join_by_code, name="join"),
    path("invite/<str:code>/", group_views.invitation, name="invite"),
    path("groups/<int:pk>/", group_views.group_detail, name="group"),
    path("groups/<int:pk>/draw/", group_views.draw, name="draw"),
    path("groups/<int:pk>/exclusions/", group_views.exclusion, name="exclude"),
    path("groups/<int:pk>/exclusions/<int:exclusion_id>/remove/", group_views.exclusion, name="remove-exclusion"),
    path("groups/<int:pk>/wishes/new/", group_views.wishes, name="wishes"),
    path("groups/<int:pk>/wishes/<int:wish_id>/remove/", group_views.remove_wish, name="remove-wish"),
    path("groups/<int:pk>/preferences/", group_views.preferences, name="preferences"),
    path("groups/<int:pk>/chat/<str:role>/", group_views.chat, name="chat"),
    path("groups/<int:pk>/status/<str:status>/", group_views.gift_status, name="gift-status"),
]
