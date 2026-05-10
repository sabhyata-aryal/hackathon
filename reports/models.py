import hashlib
import uuid
from django.db import models
from django.contrib.auth.models import User
from core.models import Institution


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('superadmin', 'Super Admin'),
        ('admin', 'Institution Admin'),
        ('teacher', 'Teacher'),
        ('student', 'Student'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Pending Approval'),
        ('approved', 'Approved'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    institution = models.ForeignKey(
        Institution, on_delete=models.CASCADE,
        related_name='user_profiles', null=True, blank=True
    )
    role = models.CharField(max_length=15, choices=ROLE_CHOICES, default='student')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    unique_user_id = models.CharField(max_length=50, unique=True, blank=True)
    scans_used = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        inst = self.institution.institution_code if self.institution else 'CORE'
        return f"{self.user.username} ({self.get_role_display()}) [{inst}]"

    def save(self, *args, **kwargs):
        if not self.unique_user_id:
            inst_code = self.institution.institution_code if self.institution else 'MD'
            self.unique_user_id = f"{inst_code}-{self.role[:3].upper()}-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)

    @property
    def is_approved(self):
        return self.status == 'approved'

    @property
    def is_superadmin(self):
        return self.role == 'superadmin'

    @property
    def is_institution_admin(self):
        return self.role == 'admin'

    @property
    def has_unlimited_scans(self):
        if self.role in ('superadmin', 'admin'):
            return True
        if self.role == 'teacher':
            sub = self.institution.active_subscription if self.institution else None
            if sub and sub.package.max_scans_per_teacher == 0:
                return True
        return False

    @property
    def max_scans(self):
        if self.has_unlimited_scans:
            return 0
        if not self.institution:
            return 0
        sub = self.institution.active_subscription
        if not sub:
            return 0
        if self.role == 'teacher':
            return sub.package.max_scans_per_teacher
        return sub.package.max_scans_per_student

    @property
    def can_scan(self):
        if not self.is_approved:
            return False
        if self.role == 'superadmin':
            return True
        if not self.institution or not self.institution.has_valid_license:
            return False
        if self.has_unlimited_scans:
            return True
        return self.scans_used < self.max_scans

    @property
    def scans_remaining(self):
        if self.has_unlimited_scans:
            return -1
        ms = self.max_scans
        return max(0, ms - self.scans_used)

    @property
    def max_words(self):
        if self.role in ('superadmin', 'admin', 'teacher'):
            return 0
        if not self.institution:
            return 0
        sub = self.institution.active_subscription
        if not sub:
            return 500
        return sub.package.max_words_per_scan

    def increment_scan(self):
        self.scans_used += 1
        self.save(update_fields=['scans_used'])


class Report(models.Model):
    REPORT_TYPE_CHOICES = [
        ('resource', 'Resource (Repository)'),
        ('scan', 'Scan Submission'),
    ]

    title = models.CharField(max_length=255)
    report_type = models.CharField(max_length=10, choices=REPORT_TYPE_CHOICES)
    file = models.FileField(upload_to='reports/', blank=True, null=True)
    file_hash = models.CharField(max_length=64, blank=True, null=True, db_index=True)
    content = models.TextField(blank=True)
    word_count = models.IntegerField(default=0)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reports')
    institution = models.ForeignKey(
        Institution, on_delete=models.CASCADE,
        related_name='reports', null=True, blank=True
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.title} [{self.get_report_type_display()}]"

    def _compute_file_hash(self):
        if not self.file:
            return None
        hasher = hashlib.sha256()
        if hasattr(self.file, 'chunks'):
            for chunk in self.file.chunks():
                hasher.update(chunk)
            try:
                self.file.seek(0)
            except Exception:
                pass
            return hasher.hexdigest()
        try:
            with self.file.open('rb') as f:
                for chunk in iter(lambda: f.read(8192), b''):
                    hasher.update(chunk)
        except Exception:
            return None
        return hasher.hexdigest()

    def save(self, *args, **kwargs):
        if self.content:
            self.word_count = len(self.content.split())
        if self.report_type == 'resource' and self.file:
            computed_hash = self._compute_file_hash()
            if computed_hash:
                self.file_hash = computed_hash
        super().save(*args, **kwargs)


class ScanResult(models.Model):
    scan_report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name='scan_results')
    scanned_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    institution = models.ForeignKey(
        Institution, on_delete=models.CASCADE,
        related_name='scan_results', null=True, blank=True
    )
    highest_similarity = models.FloatField(default=0)
    details = models.JSONField(default=list)  # [{resource_name, similarity, institution_name, is_cross}]
    cross_institution_matches = models.JSONField(default=list)  # [{institution_name, similarity, snippet}]
    # GPT-2 perplexity snapshot from detect_ai_generated() at scan time
    ai_detection = models.JSONField(default=dict, blank=True)
    scanned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-scanned_at']

    def __str__(self):
        return f"Scan: {self.scan_report.title} - {self.highest_similarity}%"
