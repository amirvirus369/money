from django.urls import path
from . import views
app_name = 'money'

urlpatterns = [
    path('',views.ViewAuthen,name='authen'),
    path('reg',views.Register,name='reg'),
    path('very',views.verify,name='very'),
    path('login',views.Login_user,name='login'),
    path('logout',views.logout_user,name='logout'),
    path('dashboard', views.dashboard_view, name='dashbord'),
    path('api/month/<int:month_id>/', views.api_get_month_data, name='api_get_month'),
    path('api/transaction/add/', views.api_add_transaction, name='api_add_transaction'),
    path('api/transaction/delete/<int:tx_id>/', views.api_delete_transaction, name='api_delete_transaction'),
    path('api/category/add/', views.api_add_category, name='api_add_category'),
    path('api/category/delete/<int:cat_id>/', views.api_delete_category, name='api_delete_category'),
    path('api/salary/update/', views.api_update_base_salary, name='api_update_salary'),
]