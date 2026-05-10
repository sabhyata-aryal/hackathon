from django.contrib import admin
from .models import Institution, SubscriptionPackage, Subscription, LicenseKey


@admin.register(Institution)
class InstitutionAdmin(admin.ModelAdmin):
    list_display = ('name', 'institution_code', 'email', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('name', 'institution_code', 'email')


@admin.register(SubscriptionPackage)
class SubscriptionPackageAdmin(admin.ModelAdmin):
    list_display = ('name', 'price_monthly', 'max_teachers', 'max_students', 'is_active')
    list_editable = ('is_active',)
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ('institution', 'package', 'billing_cycle', 'is_active', 'expires_at')
    list_filter = ('is_active', 'package')


@admin.register(LicenseKey)
class LicenseKeyAdmin(admin.ModelAdmin):
    list_display = ('key', 'institution', 'is_active', 'expires_at', 'last_validated')
    list_filter = ('is_active',)
