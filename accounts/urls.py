from django.contrib.auth import login, views
from django.contrib.auth.forms import BaseUserCreationForm
from django.urls import path, reverse_lazy
from django.views.generic import CreateView

from .models import User


class SignUpForm(BaseUserCreationForm):
    class Meta:
        model = User
        fields = ["name", "email"]

    def clean_email(self):
        return self.cleaned_data["email"].lower()


class SignUp(CreateView):
    form_class = SignUpForm
    template_name = "registration/signup.html"
    success_url = reverse_lazy("home")

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        return response


urlpatterns = [
    path("signup/", SignUp.as_view(), name="signup"),
    path("login/", views.LoginView.as_view(redirect_authenticated_user=True), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
]
