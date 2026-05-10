import os

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from functools import wraps

from .models import Report, UserProfile, ScanResult
from .forms import (
    InstitutionUserRegisterForm, LoginForm,
    ResourceUploadForm, ScanUploadForm
)
from .utils import extract_text, perform_cross_institution_scan
from .ai_detection import detect_ai_generated
from core.models import Institution, SubscriptionPackage

PLAGIARISM_THRESHOLD = 30.0

ALLOWED_UPLOAD_EXT = {'.pdf', '.docx', '.txt'}
RESOURCE_MAX_FILES = 10
RESOURCE_MAX_BYTES = 15 * 1024 * 1024  # 15 MB per file


def _upload_ext_ok(filename):
    return os.path.splitext(filename)[1].lower() in ALLOWED_UPLOAD_EXT


def _resource_title_for_file(base_title, filename, file_index, total_files):
    base_title = (base_title or '').strip()
    if total_files <= 1:
        return base_title[:255]
    suffix = f" — {os.path.basename(filename)}"
    room = max(1, 255 - len(suffix))
    return (base_title[:room] + suffix)[:255]


def get_context_base(request):
    ctx = {}
    if request.user.is_authenticated and hasattr(request.user, 'profile'):
        profile = request.user.profile
        ctx['user_profile'] = profile
        if profile.institution:
            ctx['institution'] = profile.institution
            ctx['institution_name'] = profile.institution.name
        else:
            ctx['institution_name'] = 'MirrorDocs'
    else:
        ctx['institution_name'] = 'MirrorDocs'
    return ctx


def license_required(view_func):
    """Decorator to check institution has valid license before scanning."""
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        profile = request.user.profile
        if profile.role == 'superadmin':
            return view_func(request, *args, **kwargs)
        if not profile.institution:
            messages.error(request, 'You are not associated with any institution.')
            return redirect('dashboard')
        if not profile.institution.has_valid_license:
            messages.error(request, 'Your institution\'s license has expired or is inactive. Contact your administrator.')
            return redirect('dashboard')
        return view_func(request, *args, **kwargs)
    return wrapper


# ─── PUBLIC ──────────────────────────────────────────────────

def home(request):
    ctx = get_context_base(request)
    ctx['packages'] = SubscriptionPackage.objects.filter(is_active=True)
    ctx.update({
        'total_institutions': Institution.objects.filter(status='active').count(),
        'total_scans': ScanResult.objects.count(),
        'total_resources': Report.objects.filter(report_type='resource').count(),
    })
    return render(request, 'reports/home.html', ctx)


def about(request):
    ctx = get_context_base(request)
    return render(request, 'reports/about.html', ctx)


def pricing(request):
    ctx = get_context_base(request)
    ctx['packages'] = SubscriptionPackage.objects.filter(is_active=True)
    return render(request, 'reports/pricing.html', ctx)


# ─── AUTH ────────────────────────────────────────────────────

def register_view(request):
    ctx = get_context_base(request)
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = InstitutionUserRegisterForm(request.POST)
        if form.is_valid():
            institution_code = form.cleaned_data['institution_code']
            try:
                institution = Institution.objects.get(institution_code=institution_code)
            except Institution.DoesNotExist:
                messages.error(request, 'Invalid institution code. Please check with your institution.')
                ctx['form'] = form
                return render(request, 'reports/register.html', ctx)

            if institution.status != 'active':
                messages.error(request, 'This institution is not currently active.')
                ctx['form'] = form
                return render(request, 'reports/register.html', ctx)

            user = form.save()
            UserProfile.objects.create(
                user=user, institution=institution,
                role='student', status='pending'
            )
            messages.success(request, f'Registered under {institution.name}. Wait for admin approval to access scanning.')
            return redirect('login')
    else:
        form = InstitutionUserRegisterForm()

    ctx['form'] = form
    return render(request, 'reports/register.html', ctx)


def login_view(request):
    ctx = get_context_base(request)
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            user = authenticate(
                request,
                username=form.cleaned_data['username'],
                password=form.cleaned_data['password']
            )
            if user is not None:
                login(request, user)
                if not hasattr(user, 'profile'):
                    UserProfile.objects.create(user=user, role='student', status='pending')
                # Route superadmin to core dashboard
                if user.profile.role == 'superadmin':
                    return redirect('superadmin_dashboard')
                return redirect('dashboard')
            else:
                messages.error(request, 'Invalid username or password.')
    else:
        form = LoginForm()

    ctx['form'] = form
    return render(request, 'reports/login.html', ctx)


def logout_view(request):
    logout(request)
    return redirect('home')


# ─── DASHBOARD ───────────────────────────────────────────────

@login_required
def dashboard(request):
    ctx = get_context_base(request)
    profile = request.user.profile

    if profile.role == 'superadmin':
        return redirect('superadmin_dashboard')

    institution = profile.institution
    if not institution:
        messages.error(request, 'You are not associated with any institution.')
        return render(request, 'reports/dashboard_error.html', ctx)

    sub = institution.active_subscription
    license_obj = institution.active_license

    ctx.update({
        'subscription': sub,
        'license': license_obj,
        'has_valid_license': institution.has_valid_license,
    })

    if profile.role == 'admin':
        ctx.update({
            'pending_users': institution.user_profiles.filter(status='pending').select_related('user'),
            'all_users': institution.user_profiles.all().select_related('user').order_by('-created_at'),
            'total_resources': institution.resource_count,
            'total_scans': institution.scan_count,
            'teacher_count': institution.teacher_count,
            'student_count': institution.student_count,
        })
        return render(request, 'reports/dashboard_admin.html', ctx)

    elif profile.role == 'teacher':
        ctx.update({
            'my_resources': Report.objects.filter(
                uploaded_by=request.user, report_type='resource'
            ).order_by('-uploaded_at'),
            'recent_scans': ScanResult.objects.filter(
                scanned_by=request.user
            ).order_by('-scanned_at')[:10],
            'total_resources': institution.resource_count,
        })
        return render(request, 'reports/dashboard_teacher.html', ctx)

    else:  # student
        ctx.update({
            'recent_scans': ScanResult.objects.filter(
                scanned_by=request.user
            ).order_by('-scanned_at')[:10],
            'scans_remaining': profile.scans_remaining,
            'max_words': profile.max_words,
        })
        return render(request, 'reports/dashboard_student.html', ctx)


# ─── ADMIN ACTIONS ───────────────────────────────────────────

@login_required
def admin_update_role(request, user_id):
    profile = request.user.profile
    if profile.role not in ('admin', 'superadmin'):
        messages.error(request, 'Access denied.')
        return redirect('dashboard')

    target = get_object_or_404(UserProfile, id=user_id)

    # Ensure admin can only manage users in their own institution
    if profile.role == 'admin' and target.institution != profile.institution:
        messages.error(request, 'Access denied.')
        return redirect('dashboard')

    if request.method == 'POST':
        new_role = request.POST.get('role', 'student')
        new_status = request.POST.get('status', 'pending')

        # Prevent escalation to superadmin
        if new_role == 'superadmin' and profile.role != 'superadmin':
            messages.error(request, 'Cannot assign superadmin role.')
            return redirect('dashboard')

        # Check teacher/student limits
        if new_role == 'teacher' and new_status == 'approved' and target.institution:
            sub = target.institution.active_subscription
            if sub and sub.package.max_teachers > 0:
                current = target.institution.teacher_count
                if target.role != 'teacher':
                    current += 1  # would-be new teacher
                if current > sub.package.max_teachers:
                    messages.error(request, f'Teacher limit reached ({sub.package.max_teachers}). Upgrade subscription.')
                    return redirect('dashboard')

        target.role = new_role
        target.status = new_status
        target.save()
        messages.success(request, f'Updated {target.user.username} to {new_role} ({new_status}).')

    return redirect('dashboard')


@login_required
def admin_delete_user(request, user_id):
    profile = request.user.profile
    if profile.role not in ('admin', 'superadmin'):
        messages.error(request, 'Access denied.')
        return redirect('dashboard')

    target = get_object_or_404(UserProfile, id=user_id)
    if target.user == request.user:
        messages.error(request, 'You cannot delete yourself.')
        return redirect('dashboard')
    if profile.role == 'admin' and target.institution != profile.institution:
        messages.error(request, 'Access denied.')
        return redirect('dashboard')

    username = target.user.username
    target.user.delete()
    messages.success(request, f'User {username} deleted.')
    return redirect('dashboard')


# ─── UPLOAD RESOURCES ────────────────────────────────────────

@login_required
@license_required
def upload_resource(request):
    ctx = get_context_base(request)
    profile = request.user.profile

    if profile.role == 'student':
        messages.error(request, 'Students cannot upload resources.')
        return redirect('dashboard')

    if not profile.is_approved:
        messages.error(request, 'Your account is pending approval.')
        return redirect('dashboard')

    if request.method == 'POST':
        form = ResourceUploadForm(request.POST)
        files = request.FILES.getlist('files')
        if form.is_valid():
            if not files:
                messages.error(request, 'Select at least one file.')
            elif len(files) > RESOURCE_MAX_FILES:
                messages.error(
                    request,
                    f'You can upload at most {RESOURCE_MAX_FILES} files at once.',
                )
            else:
                file_errors = []
                for f in files:
                    if f.size > RESOURCE_MAX_BYTES:
                        file_errors.append(
                            f'{f.name}: exceeds {RESOURCE_MAX_BYTES // (1024 * 1024)} MB limit'
                        )
                    elif not _upload_ext_ok(f.name):
                        file_errors.append(f'{f.name}: only PDF, DOCX, or TXT allowed')
                if file_errors:
                    for msg in file_errors:
                        messages.error(request, msg)
                else:
                    sub = profile.institution.active_subscription
                    max_r = sub.package.max_resources if sub else 0
                    if max_r > 0:
                        remaining = max_r - profile.institution.resource_count
                        if len(files) > remaining:
                            messages.error(
                                request,
                                'Institution resource limit reached or batch too large. '
                                f'You can add at most {max(0, remaining)} more resource(s).',
                            )
                            file_errors.append('limit')
                    if not file_errors:
                        base_title = form.cleaned_data['title']
                        try:
                            with transaction.atomic():
                                for idx, f in enumerate(files):
                                    title = _resource_title_for_file(
                                        base_title, f.name, idx, len(files)
                                    )
                                    report = Report(
                                        title=title,
                                        report_type='resource',
                                        file=f,
                                        uploaded_by=request.user,
                                        institution=profile.institution,
                                    )
                                    report.save()
                                    report.content = extract_text(report.file.path)
                                    report.save()
                            n = len(files)
                            if n == 1:
                                messages.success(request, '1 resource uploaded successfully.')
                            else:
                                messages.success(
                                    request,
                                    f'{n} resources uploaded successfully.',
                                )
                            return redirect('repository')
                        except Exception as e:
                            messages.error(request, f'Upload failed: {e}')
    else:
        form = ResourceUploadForm()

    ctx['form'] = form
    ctx['resource_max_files'] = RESOURCE_MAX_FILES
    ctx['resource_max_mb'] = RESOURCE_MAX_BYTES // (1024 * 1024)
    return render(request, 'reports/upload_resource.html', ctx)


# ─── SCAN DOCUMENT ───────────────────────────────────────────

@login_required
@license_required
def scan_document(request):
    ctx = get_context_base(request)
    profile = request.user.profile

    if not profile.is_approved:
        messages.error(request, 'Your account is pending approval.')
        return redirect('dashboard')

    if not profile.can_scan:
        messages.error(request, 'You have reached your scan limit or your license has expired.')
        return redirect('dashboard')

    if request.method == 'POST':
        form = ScanUploadForm(request.POST, request.FILES)
        if form.is_valid():
            uploaded_file = form.cleaned_data.get('file')
            has_file = bool(uploaded_file and getattr(uploaded_file, 'name', ''))
            paste = form.cleaned_data.get('paste_text', '')

            file_invalid = False
            if has_file:
                if not _upload_ext_ok(uploaded_file.name):
                    messages.error(request, 'Only PDF, DOCX, or TXT files are allowed.')
                    file_invalid = True
                elif uploaded_file.size > RESOURCE_MAX_BYTES:
                    messages.error(
                        request,
                        f'File exceeds {RESOURCE_MAX_BYTES // (1024 * 1024)} MB limit.',
                    )
                    file_invalid = True

            if not file_invalid:
                report = Report(
                    title=form.cleaned_data['title'],
                    report_type='scan',
                    uploaded_by=request.user,
                    institution=profile.institution,
                )
                if has_file:
                    report.file = uploaded_file
                report.save()

                if has_file:
                    report.content = extract_text(report.file.path)
                else:
                    report.content = paste
                report.save()

                max_w = profile.max_words
                if profile.role == 'student' and max_w > 0:
                    wc = len((report.content or '').split())
                    if wc > max_w:
                        messages.error(
                            request,
                            f'Document exceeds word limit ({wc} words). Max: {max_w} words.',
                        )
                        report.delete()
                        return redirect('scan_document')

                institution_id = profile.institution.id if profile.institution else None
                result_data = perform_cross_institution_scan(report.content, institution_id)

                if not result_data['details']:
                    messages.warning(
                        request,
                        'No resources in any repository to compare against.',
                    )
                    report.delete()
                    return redirect('dashboard')

                ai_info = detect_ai_generated(report.content)

                scan_result = ScanResult.objects.create(
                    scan_report=report,
                    scanned_by=request.user,
                    institution=profile.institution,
                    highest_similarity=result_data['highest_similarity'],
                    details=result_data['details'],
                    cross_institution_matches=result_data['cross_institution_matches'],
                    ai_detection=ai_info,
                )

                profile.increment_scan()
                return redirect('scan_result', result_id=scan_result.id)
    else:
        form = ScanUploadForm()

    ctx['form'] = form
    ctx['scans_remaining'] = profile.scans_remaining
    ctx['max_words'] = profile.max_words if profile.role == 'student' else 0
    ctx['resource_max_mb'] = RESOURCE_MAX_BYTES // (1024 * 1024)
    return render(request, 'reports/scan_document.html', ctx)


@login_required
def scan_result(request, result_id):
    ctx = get_context_base(request)
    result = get_object_or_404(ScanResult, id=result_id)
    profile = request.user.profile

    if result.scanned_by != request.user and profile.role not in ('admin', 'superadmin'):
        messages.error(request, 'Access denied.')
        return redirect('dashboard')

    # Separate own-institution and cross-institution results
    own_details = [d for d in result.details if not d.get('is_cross_institution')]
    cross_details = [d for d in result.details if d.get('is_cross_institution') and d.get('similarity', 0) > 5]

    raw_ai = result.ai_detection if isinstance(result.ai_detection, dict) else {}
    ai_detection = {
        'available': bool(raw_ai.get('available')),
        'perplexity': raw_ai.get('perplexity'),
        'classification': raw_ai.get('classification', 'Unavailable'),
        'ai_probability': raw_ai.get('ai_probability'),
        'error': raw_ai.get('error'),
    }

    ctx.update({
        'result': result,
        'threshold': PLAGIARISM_THRESHOLD,
        'own_details': own_details,
        'cross_details': cross_details,
        'cross_matches': result.cross_institution_matches,
        'ai_detection': ai_detection,
    })
    return render(request, 'reports/scan_result.html', ctx)


# ─── REPOSITORY ──────────────────────────────────────────────

@login_required
def repository(request):
    ctx = get_context_base(request)
    profile = request.user.profile

    if profile.role == 'student':
        messages.error(request, 'Students cannot access the repository.')
        return redirect('dashboard')

    ctx['resources'] = Report.objects.filter(
        report_type='resource', institution=profile.institution
    ).order_by('-uploaded_at')
    return render(request, 'reports/repository.html', ctx)


@login_required
def delete_resource(request, resource_id):
    profile = request.user.profile
    if profile.role == 'student':
        messages.error(request, 'Access denied.')
        return redirect('dashboard')

    resource = get_object_or_404(
        Report, id=resource_id, report_type='resource',
        institution=profile.institution
    )
    resource.delete()
    messages.success(request, 'Resource deleted.')
    return redirect('repository')


# ─── SCAN HISTORY ────────────────────────────────────────────

@login_required
def scan_history(request):
    ctx = get_context_base(request)
    profile = request.user.profile

    if profile.role == 'admin':
        ctx['scans'] = ScanResult.objects.filter(
            institution=profile.institution
        ).select_related('scan_report', 'scanned_by').order_by('-scanned_at')
    elif profile.role == 'superadmin':
        ctx['scans'] = ScanResult.objects.all().select_related(
            'scan_report', 'scanned_by'
        ).order_by('-scanned_at')
    else:
        ctx['scans'] = ScanResult.objects.filter(
            scanned_by=request.user
        ).order_by('-scanned_at')

    return render(request, 'reports/scan_history.html', ctx)
