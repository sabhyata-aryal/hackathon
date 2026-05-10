from django.urls import path
from . import views

urlpatterns = [
    path('superadmin/', views.superadmin_dashboard, name='superadmin_dashboard'),
    path('superadmin/institutions/', views.institution_list, name='institution_list'),
    path('superadmin/institutions/register/', views.institution_register, name='institution_register'),
    path('superadmin/institutions/<int:inst_id>/', views.institution_detail, name='institution_detail'),
    path('superadmin/institutions/<int:inst_id>/edit/', views.institution_edit, name='institution_edit'),
    path('superadmin/institutions/<int:inst_id>/activate/', views.institution_activate, name='institution_activate'),
    path('superadmin/institutions/<int:inst_id>/suspend/', views.institution_suspend, name='institution_suspend'),
    path('superadmin/institutions/<int:inst_id>/create-admin/', views.create_institution_admin, name='create_institution_admin'),
    path('superadmin/institutions/<int:inst_id>/subscription/create/', views.create_subscription, name='create_subscription'),
    path('superadmin/institutions/<int:inst_id>/license/regenerate/', views.regenerate_license, name='regenerate_license'),
    path('superadmin/subscriptions/<int:sub_id>/activate/', views.activate_subscription, name='activate_subscription'),
    path('superadmin/subscriptions/<int:sub_id>/deactivate/', views.deactivate_subscription, name='deactivate_subscription'),
    path('superadmin/licenses/<int:license_id>/revoke/', views.revoke_license, name='revoke_license'),
    path('superadmin/packages/', views.subscription_packages, name='subscription_packages'),
    path('superadmin/analytics/', views.platform_analytics, name='platform_analytics'),
    path('superadmin/users/<int:profile_id>/update-role/', views.superadmin_update_user_role, name='superadmin_update_user_role'),
    path('superadmin/users/<int:profile_id>/delete/', views.superadmin_delete_user, name='superadmin_delete_user'),
]
