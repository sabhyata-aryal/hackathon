from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from datetime import timedelta
from functools import wraps

from django.contrib.auth.models import User

from .models import Institution, SubscriptionPackage, Subscription, LicenseKey
from .forms import InstitutionRegistrationForm, InstitutionEditForm, SubscriptionCreateForm, CreateInstitutionAdminForm
from reports.models import UserProfile, ScanResult, Report


def superadmin_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not hasattr(request.user, 'profile') or request.user.profile.role != 'superadmin':
            messages.error(request, 'Access denied. SuperAdmin privileges required.')
            return redirect('home')
        return view_func(request, *args, **kwargs)
    return wrapper


def get_core_context(request):
    ctx = {'is_superadmin': True}
    if hasattr(request.user, 'profile'):
        ctx['user_profile'] = request.user.profile
    return ctx


# ─── SUPERADMIN DASHBOARD ────────────────────────────────────

@superadmin_required
def superadmin_dashboard(request):
    ctx = get_core_context(request)
    ctx.update({
        'total_institutions': Institution.objects.count(),
        'active_institutions': Institution.objects.filter(status='active').count(),
        'pending_institutions': Institution.objects.filter(status='pending').count(),
        'total_subscriptions': Subscription.objects.filter(is_active=True).count(),
        'total_users': UserProfile.objects.exclude(role='superadmin').count(),
        'total_scans': ScanResult.objects.count(),
        'total_resources': Report.objects.filter(report_type='resource').count(),
        'recent_institutions': Institution.objects.order_by('-created_at')[:5],
        'pending_list': Institution.objects.filter(status='pending').order_by('-created_at'),
        'expiring_soon': Subscription.objects.filter(
            is_active=True,
            expires_at__lte=timezone.now() + timedelta(days=7)
        ).select_related('institution', 'package')[:5],
    })
    return render(request, 'core/superadmin_dashboard.html', ctx)


# ─── INSTITUTION MANAGEMENT ──────────────────────────────────

@superadmin_required
def institution_list(request):
    ctx = get_core_context(request)
    ctx['institutions'] = Institution.objects.all().order_by('-created_at')
    return render(request, 'core/institution_list.html', ctx)


@superadmin_required
def institution_detail(request, inst_id):
    ctx = get_core_context(request)
    inst = get_object_or_404(Institution, id=inst_id)
    ctx.update({
        'inst': inst,
        'subscription': inst.active_subscription,
        'license': inst.active_license,
        'users': inst.user_profiles.select_related('user').order_by('-created_at'),
        'resources': inst.reports.filter(report_type='resource').count(),
        'scans': inst.scan_results.count(),
        'subscriptions_history': inst.subscriptions.select_related('package').order_by('-subscribed_at'),
        'license_history': inst.license_keys.order_by('-issued_at'),
    })
    return render(request, 'core/institution_detail.html', ctx)


@superadmin_required
def institution_register(request):
    ctx = get_core_context(request)
    if request.method == 'POST':
        form = InstitutionRegistrationForm(request.POST)
        if form.is_valid():
            inst = form.save()
            messages.success(request, f'Institution "{inst.name}" registered with code: {inst.institution_code}')
            return redirect('institution_detail', inst_id=inst.id)
    else:
        form = InstitutionRegistrationForm()
    ctx['form'] = form
    return render(request, 'core/institution_register.html', ctx)


@superadmin_required
def institution_edit(request, inst_id):
    ctx = get_core_context(request)
    inst = get_object_or_404(Institution, id=inst_id)
    if request.method == 'POST':
        form = InstitutionEditForm(request.POST, instance=inst)
        if form.is_valid():
            form.save()
            messages.success(request, f'Institution "{inst.name}" updated.')
            return redirect('institution_detail', inst_id=inst.id)
    else:
        form = InstitutionEditForm(instance=inst)
    ctx['form'] = form
    ctx['inst'] = inst
    return render(request, 'core/institution_edit.html', ctx)


@superadmin_required
def institution_activate(request, inst_id):
    inst = get_object_or_404(Institution, id=inst_id)
    inst.status = 'active'
    inst.save()
    messages.success(request, f'Institution "{inst.name}" activated.')
    return redirect('institution_detail', inst_id=inst.id)


@superadmin_required
def institution_suspend(request, inst_id):
    inst = get_object_or_404(Institution, id=inst_id)
    inst.status = 'suspended'
    inst.save()
    messages.success(request, f'Institution "{inst.name}" suspended.')
    return redirect('institution_detail', inst_id=inst.id)


# ─── SUBSCRIPTION MANAGEMENT ─────────────────────────────────

@superadmin_required
def subscription_packages(request):
    ctx = get_core_context(request)
    ctx['packages'] = SubscriptionPackage.objects.all()
    return render(request, 'core/subscription_packages.html', ctx)


@superadmin_required
def create_subscription(request, inst_id):
    ctx = get_core_context(request)
    inst = get_object_or_404(Institution, id=inst_id)

    if request.method == 'POST':
        form = SubscriptionCreateForm(request.POST)
        if form.is_valid():
            sub = form.save(commit=False)
            sub.institution = inst
            # Calculate expiry
            if sub.billing_cycle == 'yearly':
                sub.expires_at = timezone.now() + timedelta(days=365)
            else:
                sub.expires_at = timezone.now() + timedelta(days=30)
            sub.save()
            messages.success(request, f'Subscription created for "{inst.name}". Activate to generate license key.')
            return redirect('institution_detail', inst_id=inst.id)
    else:
        form = SubscriptionCreateForm()

    ctx['form'] = form
    ctx['inst'] = inst
    return render(request, 'core/create_subscription.html', ctx)


@superadmin_required
def activate_subscription(request, sub_id):
    sub = get_object_or_404(Subscription, id=sub_id)
    license_key = sub.activate()
    messages.success(
        request,
        f'Subscription activated! License key: {license_key.key}'
    )
    return redirect('institution_detail', inst_id=sub.institution.id)


@superadmin_required
def deactivate_subscription(request, sub_id):
    sub = get_object_or_404(Subscription, id=sub_id)
    sub.is_active = False
    sub.save()
    messages.info(request, 'Subscription deactivated.')
    return redirect('institution_detail', inst_id=sub.institution.id)


# ─── LICENSE MANAGEMENT ───────────────────────────────────────

@superadmin_required
def revoke_license(request, license_id):
    lic = get_object_or_404(LicenseKey, id=license_id)
    lic.is_active = False
    lic.save()
    messages.info(request, f'License key revoked for {lic.institution.name}.')
    return redirect('institution_detail', inst_id=lic.institution.id)


@superadmin_required
def regenerate_license(request, inst_id):
    inst = get_object_or_404(Institution, id=inst_id)
    sub = inst.active_subscription
    if not sub:
        messages.error(request, 'No active subscription to generate license for.')
        return redirect('institution_detail', inst_id=inst.id)

    license_key = LicenseKey.generate_for_institution(inst, sub.expires_at)
    messages.success(request, f'New license key generated: {license_key.key}')
    return redirect('institution_detail', inst_id=inst.id)


# ─── ANALYTICS ────────────────────────────────────────────────

@superadmin_required
def platform_analytics(request):
    ctx = get_core_context(request)
    institutions = Institution.objects.all()

    inst_data = []
    for inst in institutions:
        sub = inst.active_subscription
        inst_data.append({
            'institution': inst,
            'package': sub.package.name if sub else 'None',
            'users': inst.user_count,
            'teachers': inst.teacher_count,
            'students': inst.student_count,
            'resources': inst.resource_count,
            'scans': inst.scan_count,
            'status': inst.status,
            'license_valid': inst.has_valid_license,
        })

    ctx.update({
        'inst_data': inst_data,
        'total_scans': ScanResult.objects.count(),
        'total_resources': Report.objects.filter(report_type='resource').count(),
        'total_users': UserProfile.objects.exclude(role='superadmin').count(),
    })
    return render(request, 'core/analytics.html', ctx)


# ─── CREATE INSTITUTION ADMIN ────────────────────────────────

@superadmin_required
def create_institution_admin(request, inst_id):
    ctx = get_core_context(request)
    inst = get_object_or_404(Institution, id=inst_id)

    if request.method == 'POST':
        form = CreateInstitutionAdminForm(request.POST)
        if form.is_valid():
            user = User.objects.create_user(
                username=form.cleaned_data['username'],
                email=form.cleaned_data['email'],
                password=form.cleaned_data['password'],
                first_name=form.cleaned_data['first_name'],
                last_name=form.cleaned_data['last_name'],
            )
            UserProfile.objects.create(
                user=user,
                institution=inst,
                role='admin',
                status='approved',
            )
            messages.success(
                request,
                f'Admin user "{user.username}" created for {inst.name}. '
                f'They can login with username: {user.username} and the password you set.'
            )
            return redirect('institution_detail', inst_id=inst.id)
    else:
        form = CreateInstitutionAdminForm()

    ctx['form'] = form
    ctx['inst'] = inst
    return render(request, 'core/create_institution_admin.html', ctx)


# ─── SUPERADMIN: UPDATE USER ROLE ────────────────────────────

@superadmin_required
def superadmin_update_user_role(request, profile_id):
    profile = get_object_or_404(UserProfile, id=profile_id)

    if request.method == 'POST':
        new_role = request.POST.get('role', profile.role)
        new_status = request.POST.get('status', profile.status)

        if new_role == 'superadmin':
            messages.error(request, 'Cannot assign superadmin role from here.')
            return redirect('institution_detail', inst_id=profile.institution.id)

        profile.role = new_role
        profile.status = new_status
        profile.save()
        messages.success(request, f'Updated {profile.user.username} → {new_role} ({new_status})')

    if profile.institution:
        return redirect('institution_detail', inst_id=profile.institution.id)
    return redirect('superadmin_dashboard')


# ─── SUPERADMIN: DELETE USER ─────────────────────────────────

@superadmin_required
def superadmin_delete_user(request, profile_id):
    profile = get_object_or_404(UserProfile, id=profile_id)
    inst_id = profile.institution.id if profile.institution else None
    username = profile.user.username
    profile.user.delete()
    messages.success(request, f'User {username} deleted.')
    if inst_id:
        return redirect('institution_detail', inst_id=inst_id)
    return redirect('superadmin_dashboard')
