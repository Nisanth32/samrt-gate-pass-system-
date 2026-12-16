"""Interactive management command to securely provision HOD, PRINCIPAL, or SECURITY staff accounts."""
from __future__ import annotations

import getpass
import re

from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.core.exceptions import ValidationError as DjangoValidationError
from pymongo.errors import PyMongoError

from apps.accounts.constants import STAFF_ROLES
from apps.accounts.services import create_staff_account
from common.exceptions import AppError


def _validate_password(password: str) -> None:
    if len(password) < 8:
        raise CommandError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise CommandError("Password must not exceed 128 characters.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise CommandError("Password must contain at least one letter and one digit.")


class Command(BaseCommand):
    help = "Interactively create a staff account (HOD, PRINCIPAL, or SECURITY) with a securely hashed password."

    def add_arguments(self, parser):
        parser.add_argument(
            "--role",
            choices=STAFF_ROLES,
            help="Staff role (HOD, PRINCIPAL, SECURITY). Prompted if omitted.",
        )
        parser.add_argument("--email", help="Login email address. Prompted if omitted.")
        parser.add_argument("--full-name", help="Staff member full name. Prompted if omitted.")
        parser.add_argument("--department", default="", help="Optional department name.")
        parser.add_argument("--staff-code", default="", help="Optional institutional staff code.")
        parser.add_argument("--designation", default="", help="Optional designation title.")
        parser.add_argument("--phone", default="", help="Optional phone number.")

    def handle(self, *args, **options):
        role = (options.get("role") or "").strip().upper()
        if not role:
            role = input(f"Role ({'/'.join(STAFF_ROLES)}): ").strip().upper()
        if role not in STAFF_ROLES:
            raise CommandError(f"Invalid role '{role}'. Choose one of: {', '.join(STAFF_ROLES)}.")

        email = (options.get("email") or "").strip()
        if not email:
            email = input("Email: ").strip()
        try:
            validate_email(email)
        except DjangoValidationError as exc:
            raise CommandError("Please provide a valid email address.") from exc

        full_name = (options.get("full_name") or "").strip()
        if not full_name:
            full_name = input("Full name: ").strip()
        if len(full_name) < 2:
            raise CommandError("Full name must be at least 2 characters.")

        department = options.get("department") or None
        if department is None and role == "HOD":
            entered_dept = input("Department (optional, press Enter to skip): ").strip()
            department = entered_dept or None

        password = getpass.getpass("Password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            raise CommandError("Passwords do not match.")
        _validate_password(password)

        try:
            result = create_staff_account(
                role=role,
                email=email,
                full_name=full_name,
                password=password,
                staff_code=options.get("staff_code") or None,
                department=department,
                designation=options.get("designation") or None,
                phone=options.get("phone") or None,
            )
        except AppError as exc:
            raise CommandError(exc.message) from exc
        except PyMongoError as exc:
            raise CommandError(
                "MongoDB operation failed. Check MONGODB_URI in .env and clear any stale $env:MONGODB_URI in this terminal."
            ) from exc

        user_info = result["user"]
        self.stdout.write(
            self.style.SUCCESS(
                f"Staff account created: id={user_info['id']} role={user_info['role']} email={user_info['email']}"
            )
        )
