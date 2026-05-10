from django.contrib import admin
from .models import Report, UserProfile, ScanResult


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'institution', 'role', 'status', 'scans_used', 'unique_user_id')
    list_filter = ('role', 'status', 'institution')
    list_editable = ('role', 'status')
    search_fields = ('user__username', 'unique_user_id')


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ('title', 'report_type', 'institution', 'uploaded_by', 'word_count', 'uploaded_at')
    list_filter = ('report_type', 'institution')


@admin.register(ScanResult)
class ScanResultAdmin(admin.ModelAdmin):
    list_display = ('scan_report', 'scanned_by', 'institution', 'highest_similarity', 'scanned_at')
    list_filter = ('institution',)
