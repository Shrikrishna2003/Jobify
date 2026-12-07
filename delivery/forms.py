from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.db import transaction

from .models import Customer


class SignupForm(UserCreationForm):
    email = forms.EmailField()
    mobile = forms.CharField(max_length=10)
    address = forms.CharField(max_length=50, widget=forms.Textarea)

    class Meta:
        model = get_user_model()
        fields = ('username', 'email')

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            with transaction.atomic():
                user.save()
                Customer.objects.create(
                    user=user,
                    mobile=self.cleaned_data['mobile'],
                    address=self.cleaned_data['address'],
                )
        return user
