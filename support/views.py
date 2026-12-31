from django import forms
from django.contrib import messages
from django.shortcuts import redirect, render

from .models import Message


class Submission(forms.ModelForm):
    class Meta:
        model = Message
        fields = ["reason", "job", "message", "email"]
        widgets = {"message": forms.Textarea(attrs={"rows": 5})}


def contact(request):
    report = request.path.rstrip("/") == "/corrections"
    form = Submission(
        request.POST if request.method == "POST" else None,
        initial={
            "job": request.GET.get("job", "")[:155],
            "reason": "Correction" if report else "General enquiry",
        },
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Thank you. Your message is in our review queue.")
        return redirect(request.path)
    return render(
        request,
        "contact.html",
        dict(
            form=form,
            report=report,
            title="Report a problem" if report else "Contact us",
            noindex=True,
        ),
    )
