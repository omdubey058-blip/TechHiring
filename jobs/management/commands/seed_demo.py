from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from jobs.models import Employer, Job, Rule
from publishing.models import Article
from publishing.services import transition
from publishing.starter_pages import pages

roles = [
    (
        "Software Engineer",
        "Prismbyte",
        "Bengaluru",
        "Hybrid",
        "Full-time",
        "CSE IT ECE",
        "2025 2026",
        "Python, SQL, REST APIs",
        "Build the service that routes customer tickets to support teams",
        "Write one API endpoint and explain how it handles repeated requests",
        "₹6–9 LPA",
    ),
    (
        "Data Analyst Intern",
        "Wavefin",
        "Hyderabad",
        "On-site",
        "Internship",
        "CSE IT ECE EEE",
        "2026 2027",
        "SQL, Excel, Python",
        "Study transaction trends and trace unexpected changes in weekly reports",
        "Bring a short analysis showing how you handle missing values",
        "₹25,000/month",
    ),
    (
        "Graduate Engineer Trainee",
        "Layerforge",
        "Pune",
        "On-site",
        "Graduate trainee",
        "ME Civil EEE",
        "2025 2026",
        "AutoCAD, CAD, GD&T",
        "Check production drawings and log differences between plans and measurements",
        "Prepare a drawing with tolerances and explain one dimension you changed",
        "₹4.5–6 LPA",
    ),
    (
        "Frontend Developer",
        "Orbitalyn",
        "Chennai",
        "Remote",
        "Full-time",
        "CSE IT",
        "2025 2026",
        "JavaScript, HTML, CSS",
        "Develop accessible booking tools used on smaller screens",
        "Show how you tested a form using only the keyboard",
        "₹5–8 LPA",
    ),
    (
        "Embedded Systems Intern",
        "Voltwing",
        "Pune",
        "On-site",
        "Internship",
        "ECE EEE",
        "2027",
        "C, microcontrollers, UART",
        "Debug serial communication between a sensor board and an embedded controller",
        "Show a timing trace from a real or simulated board",
        "₹18,000/month",
    ),
    (
        "Mechanical Design Engineer",
        "Gridcraft Labs",
        "Mumbai",
        "On-site",
        "Full-time",
        "ME",
        "2025 2026",
        "SolidWorks, CAD",
        "Design fixtures that hold small components during assembly",
        "Explain what material you chose for a fixture and why",
        "₹5–7 LPA",
    ),
    (
        "Cloud Support Engineer",
        "Prismbyte",
        "Hyderabad",
        "Hybrid",
        "Full-time",
        "*",
        "2026",
        "Linux, networking",
        "Investigate service failures and write incident notes",
        "Walk through the first three commands you would run for a timeout",
        "",
    ),
    (
        "Software Engineer Intern",
        "Orbitalyn",
        "Pune",
        "Remote",
        "Internship",
        "*",
        "2027 2028",
        "Python, Git",
        "Build internal tools that check daily file uploads",
        "Write a test for a corrupt CSV file",
        "₹32,000/month",
    ),
    (
        "Electrical Engineer",
        "Voltwing",
        "Delhi",
        "On-site",
        "Full-time",
        "EEE",
        "2024 2025",
        "ETAP, power systems",
        "Review low-voltage panel schedules and check capacity",
        "Prepare a single-line diagram with one load calculation",
        "₹6 LPA",
    ),
    (
        "Quality Assurance Intern",
        "Layerforge",
        "Pune",
        "Hybrid",
        "Internship",
        "",
        "2027",
        "Selenium, Python",
        "Test product flows and write reports for reproducible defects",
        "Bring a short bug report with clear reproduction steps",
        "",
    ),
    (
        "Civil Site Engineer",
        "Gridcraft Labs",
        "Noida",
        "On-site",
        "Full-time",
        "Civil",
        "2026",
        "Surveying, AutoCAD",
        "Record construction progress and reconcile quantities on site",
        "Explain how you would verify the level of two points",
        "₹5 LPA",
    ),
    (
        "Machine Learning Intern",
        "Wavefin",
        "Bengaluru",
        "Hybrid",
        "Internship",
        "CSE IT",
        "2026 2027",
        "Python, Pandas",
        "Evaluate prediction errors across different user groups",
        "Describe how you separated test data from training data",
        "₹30,000/month",
    ),
    (
        "Test Engineer",
        "Voltwing",
        "Mumbai",
        "On-site",
        "Full-time",
        "ECE",
        "2024",
        "LabVIEW",
        "Write automated tests for control boards",
        "Describe how you identified a bad reading",
        "",
    ),
]
guides = [
    (
        "debugging-project",
        "How to explain a debugging project in an interview",
        "Turn a circuit that failed into a clear account of how you solved the problem.",
        """## Start with the symptom
Imagine your temperature sensor logs sensible values at room temperature but stops responding when a motor starts. “I fixed a sensor” hides the interesting part. Begin with what you expected, what you measured and the single condition that changed.

## Change one thing at a time
Keep the sensor code and sampling rate fixed. Run a test with the motor off, another with it on and a third with an isolated supply. Record missed samples out of the same number of requests. A table makes the comparison much easier to defend than an isolated screenshot.

## Explain what a trace proves
A voltage dip that overlaps a missed reading suggests a power problem. It does not establish the cause. Explain where the probe was connected, how the scope was triggered and which experiment would distinguish a supply issue from a timing bug.

## Finish with a limit
Compare the result before and after your fix using the same load. Then mention a condition you still need to test, such as a longer cable. Bring one labelled trace, your test table and a simple wiring diagram.""",
    ),
    (
        "backlog-rules",
        "Can you apply with a backlog?",
        "Read the exact cutoff and distinguish cleared subjects from active backlogs.",
        """## Look for the date
“No active backlogs at joining” and “no backlogs at application” have different consequences. If you have written a supplementary exam and results are pending, ask what status the employer uses. Do not assume a pending result counts as cleared.

## Make a simple timeline
Suppose applications close on 10 May, results arrive on 20 May and joining is in July. A rule based on the application date may exclude you even if your final record will be clear in July. A joining-date rule still requires you to confirm that the employer permits pending results earlier in selection.

## Ask a precise question
Write to the official recruiting address with the requisition ID. Try “The notice says no active backlogs at joining. My final result is expected on 20 May. May I submit an application before results are published?” Keep a copy of the response.

## Check the form
A question about historical backlogs includes subjects already cleared. Answer the question as written. If a form conflicts with the notice, ask for clarification before submitting.""",
    ),
]


class Command(BaseCommand):
    @transaction.atomic
    def handle(self, *args, **kwargs):
        if not settings.DEMO:
            raise CommandError("Requires development and ALLOW_DEMO=1")
        user = User(username="demo-editor", is_staff=True, is_superuser=True, is_active=True)
        now = timezone.now()
        for i, (title, name, city, mode, kind, branch, batch, skills, task, tip, pay) in enumerate(
            roles
        ):
            slug = slugify(name + " " + title)
            url = "https://" + slugify(name) + ".example.invalid/"
            company, _ = Employer.objects.get_or_create(
                name=name,
                defaults=dict(website=url, destinations=url, slug=slugify(name), mark=i % 6 + 1),
            )
            if Job.objects.filter(slug=slug).exists():
                continue
            date = now - timedelta(hours=[2, 5, 8, 12, 17, 22, 27, 33, 41, 48, 53, 59, 70][i])
            j = Job.objects.create(
                status="review",
                demo=True,
                title=title,
                slug=slug,
                author="Anika Rao (demo)",
                employer=company,
                kind=kind,
                mode=mode,
                cities=[city],
                skills=skills,
                tasks=task
                + ". Document the result and present a short demonstration at the team review.",
                summary=task
                + f" with the {name} engineering team. You will work with a mentor on a focused project and receive feedback on your work.",
                preparation=tip + ".",
                preferred="Experience with a relevant course project and version control.",
                min_years=int(i == 8),
                max_years=0 if kind == "Internship" else 2 if i == 8 else 1,
                pay=pay,
                steps="Review the job description and prepare a short CV with a project relevant to this position. Follow the employer’s instructions on the application page.",
                source=url + slug,
                apply=url + slug + "/apply",
                evidence="Fictional demonstration",
                rights="Original example",
                verified=now - timedelta(minutes=20 + i),
                next_check=now + timedelta(days=6),
                published=date,
                deadline=now + timedelta(days=[10, 6, 3, 5, 14, 4, 9, 6, 12, 15, 11, 7, 1][i])
                if i != 6
                else None,
            )
            Rule.objects.create(
                job=j, branches=branch.split(), degrees=["BE", "BTech"], batches=batch.split()
            )
            transition(j, user, "publish")
            if i == 12:
                transition(j, user, "closed")
        for slug, title, summary, body in guides + [(k, *v) for k, v in pages.items()]:
            if not Article.objects.filter(slug=slug).exists():
                a = Article.objects.create(
                    status="review",
                    demo=True,
                    slug=slug,
                    title=title,
                    summary=summary,
                    body=body,
                    author="Anika Rao (demo)",
                    kind="page" if slug in pages else "guide",
                )
                transition(a, user, "publish")
