from django.shortcuts import render


def home(request):
    return render(request, "core/home.html")


def ratelimited(request, exception):
    """View used by django-ratelimit when a request is throttled."""
    return render(request, "429.html", status=429)
