from django.contrib.auth.models import Group, Permission, User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django_otp.plugins.otp_totp.models import TOTPDevice


class Command(BaseCommand):
    help = "Create role permissions. Optionally enrol a staff user interactively on a trusted terminal."

    def add_arguments(self, p):
        p.add_argument("--user")
        p.add_argument("--role", choices=["Editor", "Publisher"])
        p.add_argument("--otp", action="store_true")

    @transaction.atomic
    def handle(self, **opts):
        common = [
            "view_job",
            "change_job",
            "add_job",
            "view_rule",
            "change_rule",
            "add_rule",
            "delete_rule",
            "view_employer",
            "view_article",
            "change_article",
            "add_article",
        ]
        for name in ["Editor", "Publisher"]:
            group, _ = Group.objects.get_or_create(name=name)
            extra = (
                [
                    "publish",
                    "view_event",
                    "add_employer",
                    "change_employer",
                    "view_message",
                    "change_message",
                ]
                if name == "Publisher"
                else []
            )
            group.permissions.set(
                Permission.objects.filter(
                    content_type__app_label__in=["jobs", "publishing", "support"],
                    codename__in=common + extra,
                )
            )
        if opts["user"]:
            u = User.objects.get(username=opts["user"])
            if opts["role"]:
                u.is_staff = True
                u.save()
                u.groups.remove(*Group.objects.filter(name__in=["Editor", "Publisher"]))
                u.groups.add(Group.objects.get(name=opts["role"]))
            if opts["otp"]:
                import sys

                import qrcode

                if not u.is_staff or not sys.stdin.isatty():
                    raise CommandError("Enrol staff in a private interactive terminal.")
                device = TOTPDevice(user=u, name="Authenticator")
                qr = qrcode.QRCode()
                qr.add_data(device.config_url)
                qr.print_ascii()
                if not device.verify_token(input("Enter code to confirm: ")):
                    raise CommandError("Invalid code")
                device.confirmed = True
                device.save()
