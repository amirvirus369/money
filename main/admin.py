from django.contrib import admin
from django.db.models import Sum
from django.utils.html import format_html
from .models import (
    UserFinanceProfile,
    UserFinanceSetting,
    Year,
    Category,
    Month,
    Transaction,
)


def _to_int(val):
    if val is None or val == "":
        return 0
    if isinstance(val, bool):
        return int(val)
    if isinstance(val, (int, float)):
        return int(val)
    cleaned = str(val).replace(",", "").replace("٬", "").strip()
    try:
        return int(float(cleaned))
    except (ValueError, TypeError):
        return 0


def _fmt_num(val):
    return f"{_to_int(val):,}"


class MonthInline(admin.TabularInline):
    """نمایش ماه‌ها به تفکیک سال داخل صفحه هر کاربر"""
    model = Month
    extra = 0
    fields = (
        'year',
        'month_number',
        'name',
        'formatted_income',
        'formatted_spent',
        'formatted_remainder',
    )
    readonly_fields = (
        'formatted_income',
        'formatted_spent',
        'formatted_remainder',
    )
    ordering = ('-year__name', 'month_number')
    show_change_link = True

    @admin.display(description='درآمد')
    def formatted_income(self, obj):
        return format_html(
            '<span style="color: #16a34a; font-weight: bold;">{}</span>',
            _fmt_num(obj.income),
        )

    @admin.display(description='خرج')
    def formatted_spent(self, obj):
        return format_html(
            '<span style="color: #dc2626; font-weight: bold;">{}</span>',
            _fmt_num(obj.spent),
        )

    @admin.display(description='باقی‌مانده')
    def formatted_remainder(self, obj):
        val = _to_int(obj.remainder)
        color = '#16a34a' if val >= 0 else '#dc2626'
        return format_html(
            '<span style="color: {}; font-weight: bold;">{}</span>',
            color,
            f"{val:,}",
        )


@admin.register(UserFinanceProfile)
class UserFinanceAdmin(admin.ModelAdmin):
    """لیست کاربران و نمایش ماه‌های هر کاربر با کلیک روی آن"""
    list_display = (
        '__str__',
        'months_count',
        'total_income_display',
        'total_spent_display',
    )
    search_fields = ('username', 'email', 'first_name', 'last_name')
    inlines = [MonthInline]
    fields = ('username', 'email', 'first_name', 'last_name')
    readonly_fields = ('username', 'email', 'first_name', 'last_name')

    def has_add_permission(self, request):
        return False

    @admin.display(description='تعداد ماه‌ها')
    def months_count(self, obj):
        return obj.UserMonth.count()

    @admin.display(description='مجموع کل درآمد')
    def total_income_display(self, obj):
        total = obj.UserMonth.aggregate(total=Sum('income'))['total']
        return format_html(
            '<span style="color: #16a34a; font-weight: bold;">{}</span>',
            _fmt_num(total),
        )

    @admin.display(description='مجموع کل خرج')
    def total_spent_display(self, obj):
        total = obj.UserMonth.aggregate(total=Sum('spent'))['total']
        return format_html(
            '<span style="color: #dc2626; font-weight: bold;">{}</span>',
            _fmt_num(total),
        )


