import uuid
import secrets
import string
from django.db import models
from django.utils import timezone


class Institution(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending Activation'),
        ('active', 'Active'),
        ('suspended', 'Suspended'),
        ('expired', 'Expired'),
    ]

    name = models.CharField(max_length=255)
    institution_code = models.CharField(max_length=20, unique=True)
    registration_no = models.CharField(max_length=100, unique=True)
    pan_no = models.CharField(max_length=50, unique=True)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)
    logo = models.ImageField(upload_to='institution_logos/', blank=True, null=True)
    website = models.URLField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} ({self.institution_code})"

    @property
    def is_active(self):
        return self.status == 'active'

    @property
    def active_subscription(self):
        return self.subscriptions.filter(
            is_active=True, expires_at__gt=timezone.now()
        ).select_related('package').first()

    @property
    def active_license(self):
        return self.license_keys.filter(
            is_active=True, expires_at__gt=timezone.now()
        ).first()

    @property
    def has_valid_license(self):
        return self.active_license is not None

    @property
    def user_count(self):
        return self.user_profiles.count()

    @property
    def teacher_count(self):
        return self.user_profiles.filter(role='teacher').count()

    @property
    def student_count(self):
        return self.user_profiles.filter(role='student').count()

    @property
    def resource_count(self):
        return self.reports.filter(report_type='resource').count()

    @property
    def scan_count(self):
        return self.reports.filter(report_type='scan').count()

    def save(self, *args, **kwargs):
        if not self.institution_code:
            self.institution_code = self._generate_code()
        super().save(*args, **kwargs)

    def _generate_code(self):
        prefix = ''.join(c for c in self.name[:4].upper() if c.isalpha())
        suffix = str(uuid.uuid4().int)[:4]
        return f"{prefix}{suffix}"


class SubscriptionPackage(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    price_monthly = models.DecimalField(max_digits=10, decimal_places=2)
    price_yearly = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    max_teachers = models.IntegerField(default=5, help_text="0 = unlimited")
    max_students = models.IntegerField(default=200, help_text="0 = unlimited")
    max_scans_per_student = models.IntegerField(default=10, help_text="0 = unlimited")
    max_scans_per_teacher = models.IntegerField(default=0, help_text="0 = unlimited")
    max_resources = models.IntegerField(default=100, help_text="0 = unlimited")
    storage_limit_mb = models.IntegerField(default=500, help_text="0 = unlimited")
    max_words_per_scan = models.IntegerField(default=5000, help_text="0 = unlimited")

    # Feature flags
    institution_branding = models.BooleanField(default=False)
    custom_branding = models.BooleanField(default=False)
    plagiarism_reports = models.BooleanField(default=True)
    admin_dashboard = models.BooleanField(default=True)
    api_integration = models.BooleanField(default=False)
    priority_support = models.BooleanField(default=False)
    cross_institution_scan = models.BooleanField(default=False)

    is_active = models.BooleanField(default=True)
    display_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'price_monthly']

    def __str__(self):
        return f"{self.name} (${self.price_monthly}/mo)"

    @property
    def features_list(self):
        features = []
        t = f"{self.max_teachers} teachers" if self.max_teachers else "Unlimited teachers"
        s = f"{self.max_students} students" if self.max_students else "Unlimited students"
        features.extend([t, s])
        if not self.max_scans_per_teacher:
            features.append("Unlimited teacher scans")
        if not self.max_resources:
            features.append("Unlimited resources")
        if self.institution_branding:
            features.append("Institution branding")
        if self.custom_branding:
            features.append("Custom branding")
        if self.plagiarism_reports:
            features.append("Plagiarism reports")
        if self.admin_dashboard:
            features.append("Admin dashboard")
        if self.api_integration:
            features.append("API integration")
        if self.priority_support:
            features.append("Priority support")
        if self.cross_institution_scan:
            features.append("Cross-institution scanning")
        return features


class Subscription(models.Model):
    BILLING_CHOICES = [
        ('monthly', 'Monthly'),
        ('yearly', 'Yearly'),
    ]

    institution = models.ForeignKey(Institution, on_delete=models.CASCADE, related_name='subscriptions')
    package = models.ForeignKey(SubscriptionPackage, on_delete=models.PROTECT, related_name='subscriptions')
    billing_cycle = models.CharField(max_length=10, choices=BILLING_CHOICES, default='monthly')
    subscribed_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_active = models.BooleanField(default=False)
    payment_confirmed = models.BooleanField(default=False)
    payment_reference = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-subscribed_at']

    def __str__(self):
        return f"{self.institution.name} - {self.package.name}"

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    @property
    def days_remaining(self):
        delta = self.expires_at - timezone.now()
        return max(0, delta.days)

    def activate(self):
        Subscription.objects.filter(
            institution=self.institution, is_active=True
        ).exclude(pk=self.pk).update(is_active=False)
        self.is_active = True
        self.payment_confirmed = True
        self.save()
        self.institution.status = 'active'
        self.institution.save()
        license_key = LicenseKey.generate_for_institution(
            self.institution, self.expires_at
        )
        return license_key


class LicenseKey(models.Model):
    institution = models.ForeignKey(Institution, on_delete=models.CASCADE, related_name='license_keys')
    key = models.CharField(max_length=64, unique=True, db_index=True)
    issued_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    last_validated = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-issued_at']

    def __str__(self):
        status = "Valid" if self.is_valid else "Expired"
        return f"{self.key[:16]}... [{status}]"

    @property
    def is_valid(self):
        return self.is_active and timezone.now() < self.expires_at

    @property
    def days_remaining(self):
        delta = self.expires_at - timezone.now()
        return max(0, delta.days)

    def validate(self):
        self.last_validated = timezone.now()
        self.save(update_fields=['last_validated'])
        return self.is_valid

    @classmethod
    def generate_for_institution(cls, institution, expires_at):
        cls.objects.filter(institution=institution, is_active=True).update(is_active=False)
        chars = string.ascii_uppercase + string.digits
        random_part = ''.join(secrets.choice(chars) for _ in range(24))
        key = f"MD-{institution.institution_code}-{random_part}"
        return cls.objects.create(
            institution=institution, key=key, expires_at=expires_at,
        )
