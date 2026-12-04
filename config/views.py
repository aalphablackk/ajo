from django.shortcuts import render, redirect


def home(request):
    # if request.user.is_authenticated:
        # return redirect("accounts:dashboard")

    return render(request, "core/home.html")

def custom_404(request, exception):
    return render(request, "404.html", status=404)
