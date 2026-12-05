"""Management command to securely provision initial HOD and Security staff accounts."""
from getpass import getpass
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from accounts.services import log_audit_event


class Command(BaseCommand):
    help = "Securely provision an HOD or Security staff account (no public staff registration)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True, help="Staff email address")
        parser.add_argument(
            "--role",
            required=True,
            choices=[User.Role.HOD, User.Role.SECURITY],
            help="Operational role (HOD or SECURITY)",
        )
        parser.add_argument("--password", required=False, help="Password (prompted securely if omitted)")
        parser.add_argument("--is-staff", action="store_true", help="Grant Django admin access")

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        role = options["role"]
        password = options.get("password") or getpass(f"Enter password for {email}: ")
        if not password:
            raise CommandError("Password cannot be empty.")

        if User.objects.filter(email=email).exists():
            raise CommandError(f"User with email {email} already exists.")

        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages)) from exc

        user = User.objects.create_user(
            email=email,
            password=password,
            role=role,
            is_active=True,
            is_staff=options.get("is_staff", False),
        )
        log_audit_event(
            user=user,
            action="STAFF_PROVISIONED",
            description=f"Staff account provisioned via CLI: {email} ({role})",
            related_object_type="User",
            related_object_id=user.id,
        )
        self.stdout.write(self.style.SUCCESS(f"Successfully provisioned {role} account: {email}"))
