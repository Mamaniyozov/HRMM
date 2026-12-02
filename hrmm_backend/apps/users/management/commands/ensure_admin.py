import os

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import identify_hasher, make_password
from django.core.management.base import BaseCommand, CommandError

from apps.users.models import User as AppUser

# Ilgari bu buyruq `admin` / `admin123` ni kodga qotirib, har deploy'da
# parolni shu qiymatga QAYTA tiklardi — ya'ni ochiq internetdagi har bir
# o'rnatma ma'lum parolli superuser bilan ishlardi va admin parolni
# o'zgartirsa ham keyingi deploy uni bekor qilardi.
MIN_PASSWORD_LENGTH = 12
WEAK_PASSWORDS = {"admin", "admin123", "password", "changeme"}


def needs_password_hash(value):
    if not value:
        return True
    try:
        identify_hasher(value)
        return False
    except ValueError:
        return True


class Command(BaseCommand):
    help = (
        "Create the initial admin accounts from HRMM_ADMIN_* environment variables. "
        "Existing accounts and their passwords are never overwritten."
    )

    def handle(self, *args, **options):
        admin_username = os.getenv("HRMM_ADMIN_USERNAME", "").strip()
        admin_email = os.getenv("HRMM_ADMIN_EMAIL", "").strip()
        admin_password = os.getenv("HRMM_ADMIN_PASSWORD", "")

        if not admin_username or not admin_email or not admin_password:
            self.stdout.write(
                "HRMM_ADMIN_USERNAME / HRMM_ADMIN_EMAIL / HRMM_ADMIN_PASSWORD not set; skipping admin bootstrap."
            )
            return
        if len(admin_password) < MIN_PASSWORD_LENGTH or admin_password.lower() in WEAK_PASSWORDS:
            raise CommandError(
                f"HRMM_ADMIN_PASSWORD must be at least {MIN_PASSWORD_LENGTH} characters and not a default password."
            )

        django_admin_model = get_user_model()
        django_admin, django_created = django_admin_model.objects.get_or_create(
            username=admin_username,
            defaults={"email": admin_email, "is_staff": True, "is_superuser": True},
        )
        if django_created:
            django_admin.set_password(admin_password)
            django_admin.save()

        app_admin, app_created = AppUser.objects.get_or_create(
            username=admin_username,
            defaults={
                "email": admin_email,
                "full_name": "System Admin",
                "password_hash": make_password(admin_password),
                "role": "DIRECTOR",
                "is_active": True,
            },
        )
        # Faqat yaroqsiz (xeshlanmagan) parolni tuzatadi; admin o'zi
        # o'rnatgan parolga tegilmaydi.
        if not app_created and needs_password_hash(app_admin.password_hash):
            app_admin.password_hash = make_password(admin_password)
            app_admin.save(update_fields=["password_hash", "updated_at"])

        created = [name for name, flag in (("django", django_created), ("app", app_created)) if flag]
        self.stdout.write(self.style.SUCCESS(f"Admin accounts ready (created: {', '.join(created) or 'none'})."))
