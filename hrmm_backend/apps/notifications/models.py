import uuid
from pathlib import Path, PureWindowsPath

from django.db import models


def notification_attachment_upload_to(instance, filename):
    # PureWindowsPath splits on both "/" and "\" — a POSIX Path keeps a
    # Windows client's "dir\file.png" whole, leaking the backslash into storage.
    original_name = PureWindowsPath(str(filename)).name
    suffix = Path(original_name).suffix[:20]
    stem = Path(original_name).stem[:40] or "attachment"
    short_name = f"{stem}_{uuid.uuid4().hex[:8]}{suffix}"
    return f"notifications/{instance.user_id.id}/{instance.id}/{short_name}"


class Notification(models.Model):
    TYPE_CHOICES = [
        ("APPROVAL", "Tasdiqlash"),
        ("REJECTION", "Rad etish"),
        ("INFO", "Ma'lumot"),
        ("REMINDER", "Eslatma"),
    ]
    STATUS_CHOICES = [
        ("PENDING", "Kutilmoqda"),
        ("APPROVED", "Tasdiqlangan"),
        ("REJECTED", "Rad etilgan"),
    ]
    REVIEWABLE_REFERENCE_TYPES = frozenset({"FEATURE_REQUEST", "USER_NOTIFICATION"})
    REVIEWER_ALERT_REFERENCE_TYPE = "REVIEWER_ALERT"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    notification_number = models.PositiveIntegerField(unique=True, null=True, blank=True)
    user_id = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="notifications",
        db_column="user_id",
    )
    submitted_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submitted_notifications",
        db_column="submitted_by",
    )
    reviewed_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_notifications",
        db_column="reviewed_by",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, null=True, blank=True)
    review_comment = models.TextField(blank=True, default="")
    title = models.CharField(max_length=200)
    message = models.TextField()
    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    reference_type = models.CharField(max_length=50, null=True, blank=True)
    reference_id = models.CharField(max_length=100, null=True, blank=True)
    screenshot = models.FileField(
        upload_to=notification_attachment_upload_to,
        max_length=255,
        null=True,
        blank=True,
    )
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["user_id", "is_read", "-created_at"], name="idx_notifications_user"),
        ]

    def __str__(self):
        return f"{self.user_id} - {self.title}"

    def save(self, *args, **kwargs):
        from django.db import transaction
        if self.notification_number is None:
            with transaction.atomic():
                last = Notification.objects.select_for_update().aggregate(
                    max_num=models.Max("notification_number")
                )
                self.notification_number = (last["max_num"] or 0) + 1
        super().save(*args, **kwargs)
