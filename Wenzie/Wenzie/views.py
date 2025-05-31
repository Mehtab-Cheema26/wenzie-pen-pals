from django.shortcuts import render, redirect
from django.contrib.auth.forms import UserCreationForm
from django.contrib import messages
from django.contrib.auth import authenticate, login
from rest_framework.authtoken.models import Token
from django.http import JsonResponse
from send.forms import CustomUserCreationForm

def home(request):
    return redirect('letter')

def register(request):
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            # Create a token for the new user
            Token.objects.create(user=user)
            messages.success(request, 'Account created successfully! You can now log in.')
            return redirect('letter')
        else:
            # If the form is invalid, re-render the template with the form and errors
            return render(request, 'send/register.html', {'form': form})
    else:
        form = CustomUserCreationForm()
    return render(request, 'send/register.html', {'form': form})

def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            # Get or create token
            token, created = Token.objects.get_or_create(user=user)
            return JsonResponse({'token': token.key})
        else:
            return JsonResponse({'error': 'Invalid credentials'}, status=400)
    return render(request, 'send/login.html') 