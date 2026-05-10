from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('pricing/', views.pricing, name='pricing'),
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('admin-panel/update-role/<int:user_id>/', views.admin_update_role, name='admin_update_role'),
    path('admin-panel/delete-user/<int:user_id>/', views.admin_delete_user, name='admin_delete_user'),
    path('upload-resource/', views.upload_resource, name='upload_resource'),
    path('repository/', views.repository, name='repository'),
    path('delete-resource/<int:resource_id>/', views.delete_resource, name='delete_resource'),
    path('scan/', views.scan_document, name='scan_document'),
    path('scan/result/<int:result_id>/', views.scan_result, name='scan_result'),
    path('scan/history/', views.scan_history, name='scan_history'),
]
