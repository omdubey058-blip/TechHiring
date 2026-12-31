from django import forms

from .models import Job, Rule


class Search(forms.Form):
    q = forms.CharField(max_length=100, required=False)
    location = forms.ChoiceField(required=False)
    kind = forms.MultipleChoiceField(
        required=False, choices=Job._meta.get_field("kind").choices, label="Job type"
    )
    batches = forms.MultipleChoiceField(required=False, label="Graduation year")
    branches = forms.MultipleChoiceField(required=False, label="Branch")
    degrees = forms.MultipleChoiceField(required=False, label="Degree")
    mode = forms.MultipleChoiceField(
        required=False, choices=Job._meta.get_field("mode").choices, label="Work mode"
    )
    experience = forms.ChoiceField(
        required=False,
        choices=[
            ("", "Any experience"),
            ("0", "Fresher"),
            ("1", "1 year"),
            ("2", "2 years"),
            ("3", "3 years"),
        ],
    )
    unknown = forms.BooleanField(required=False)
    sort = forms.ChoiceField(
        required=False, choices=[("", "Newest first"), ("closing", "Closing soon")]
    )

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        active = Job.objects.active().order_by()

        def values(qs, key):
            return sorted(
                {v for items in qs.values_list(key, flat=True) for v in items if v != "*"}
            )

        self.fields["location"].choices = [("", "All locations")] + [
            (x, x) for x in values(active, "cities")
        ]
        for name in ("batches", "branches", "degrees"):
            vals = values(Rule.objects.filter(job__in=active), name)
            if name == "branches":
                vals = sorted(
                    vals,
                    key=lambda v: (
                        ["CSE", "IT", "ECE", "EEE"].index(v)
                        if v in ["CSE", "IT", "ECE", "EEE"]
                        else 5
                    ),
                )
            self.fields[name].choices = [(v, v) for v in vals]
        for key in self.fields:
            self.fields[key].widget.attrs["aria-label"] = self.fields[key].label or key.title()
