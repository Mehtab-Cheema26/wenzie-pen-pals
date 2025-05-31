from django.contrib.auth.forms import UserCreationForm

class CustomUserCreationForm(UserCreationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # print("Available form fields:", self.fields.keys())
        if 'username' in self.fields:
            self.fields['username'].label = 'Your Username'
        if 'password1' in self.fields:
            self.fields['password1'].label = 'Choose a Password'
            self.fields['password1'].help_text = 'Your password must contain at least 8 characters and cannot be entirely numeric'
        if 'password2' in self.fields:
            self.fields['password2'].label = 'Retype Your Password'
