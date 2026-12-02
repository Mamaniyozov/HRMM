from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from rest_framework.test import APIClient

from apps.departments.models import Department
from apps.users.models import User
from apps.users.serializers import UserCreateSerializer


class UserDeleteTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.director = User.objects.create(
            username="director_delete",
            email="director_delete@example.com",
            password_hash="123456789012",
            full_name="Director Delete",
            role="DIRECTOR",
            is_active=True,
        )
        self.target_user = User.objects.create(
            username="target_user",
            email="target_user@example.com",
            password_hash="123456789012",
            full_name="Target User",
            role="SPECIALIST",
            is_active=True,
        )
        self.client.force_authenticate(user=self.director)

    def test_director_can_soft_delete_user(self):
        response = self.client.delete(f"/api/v1/users/{self.target_user.id}/delete/")
        self.target_user.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.target_user.is_active)

    def test_director_cannot_delete_self(self):
        response = self.client.delete(f"/api/v1/users/{self.director.id}/delete/")

        self.assertEqual(response.status_code, 400)


class UserJobProfileTests(TestCase):
    def setUp(self):
        Department.objects.all().delete()
        self.backend_department = Department.objects.create(name="Backend Development", code="BACK")
        self.hr_department = Department.objects.create(name="HR Department", code="HR")

    def test_it_job_role_and_level_are_valid_for_it_department(self):
        serializer = UserCreateSerializer(
            data={
                "username": "backend_junior",
                "email": "backend_junior@example.com",
                "password": "123456789012",
                "full_name": "Backend Junior",
                "role": "SPECIALIST",
                "job_role": "BACKEND_DEV",
                "job_level": "JUNIOR",
                "department_id": self.backend_department.id,
            }
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        user = serializer.save()

        self.assertEqual(user.job_role, "BACKEND_DEV")
        self.assertEqual(user.job_level, "JUNIOR")

    def test_job_level_requires_job_role(self):
        serializer = UserCreateSerializer(
            data={
                "username": "frontend_middle",
                "email": "frontend_middle@example.com",
                "password": "123456789012",
                "full_name": "Frontend Middle",
                "role": "SPECIALIST",
                "job_level": "MIDDLE",
                "department_id": self.hr_department.id,
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("job_level", serializer.errors)

    def test_manager_job_role_is_valid_for_it_department(self):
        serializer = UserCreateSerializer(
            data={
                "username": "it_manager",
                "email": "it_manager@example.com",
                "password": "123456789012",
                "full_name": "IT Manager",
                "role": "SPECIALIST",
                "job_role": "MANAGER",
                "job_level": "SENIOR",
                "department_id": self.backend_department.id,
            }
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_director_with_job_role_and_level_is_valid_without_department(self):
        serializer = UserCreateSerializer(
            data={
                "username": "director_it",
                "email": "director_it@example.com",
                "password": "123456789012",
                "full_name": "Director IT",
                "role": "DIRECTOR",
                "job_role": "DIRECTOR",
                "job_level": "SENIOR",
            }
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        user = serializer.save()

        self.assertEqual(user.role, "DIRECTOR")
        self.assertEqual(user.job_role, "DIRECTOR")
        self.assertEqual(user.job_level, "SENIOR")
        self.assertIsNone(user.department_id)
        self.assertIsNone(user.unit_id)


class EnsureAdminCommandTests(TestCase):
    """`ensure_admin` must never ship a known password or reset a changed one."""

    ENV = {
        "HRMM_ADMIN_USERNAME": "boss",
        "HRMM_ADMIN_EMAIL": "boss@example.com",
        "HRMM_ADMIN_PASSWORD": "a-long-random-pass-42",
    }

    def _run(self, env, clear=False):
        out = StringIO()
        with mock.patch.dict("os.environ", env, clear=clear):
            call_command("ensure_admin", stdout=out)
        return out.getvalue()

    def test_skips_without_env_and_creates_no_default_admin(self):
        self._run({}, clear=True)
        self.assertFalse(get_user_model().objects.filter(username="admin").exists())
        self.assertFalse(User.objects.filter(username="admin").exists())

    def test_creates_admins_from_env(self):
        self._run(self.ENV)
        django_admin = get_user_model().objects.get(username="boss")
        self.assertTrue(django_admin.is_superuser)
        self.assertTrue(django_admin.check_password("a-long-random-pass-42"))
        app_admin = User.objects.get(username="boss")
        self.assertEqual(app_admin.role, "DIRECTOR")
        self.assertTrue(check_password("a-long-random-pass-42", app_admin.password_hash))

    def test_does_not_overwrite_a_changed_password(self):
        self._run(self.ENV)
        django_admin = get_user_model().objects.get(username="boss")
        django_admin.set_password("changed-by-the-admin-1")
        django_admin.save()
        User.objects.filter(username="boss").update(password_hash=make_password("changed-by-the-admin-1"))

        self._run(self.ENV)
        django_admin.refresh_from_db()
        self.assertTrue(django_admin.check_password("changed-by-the-admin-1"))
        self.assertTrue(check_password("changed-by-the-admin-1", User.objects.get(username="boss").password_hash))

    def test_rejects_weak_password(self):
        with self.assertRaises(CommandError):
            self._run({**self.ENV, "HRMM_ADMIN_PASSWORD": "admin123"})
