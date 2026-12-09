import json
import jdatetime
from django.shortcuts import render, get_object_or_404,redirect
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from .models import Year, Month, Category, Transaction, UserFinanceSetting
from django.contrib.auth import authenticate,login,logout
from account.models import CustomUser
from .flytoday_login import get_encrypted_phone, send_login_request, verify_otp


PERSIAN_MONTHS = {
    1: 'فروردین', 2: 'اردیبهشت', 3: 'خرداد',
    4: 'تیر', 5: 'مرداد', 6: 'شهریور',
    7: 'مهر', 8: 'آبان', 9: 'آذر',
    10: 'دی', 11: 'بهمن', 12: 'اسفند'
}

WEEKDAYS_FA = {
    0: 'شنبه', 1: 'یکشنبه', 2: 'دوشنبه',
    3: 'سه‌شنبه', 4: 'چهارشنبه', 5: 'پنج‌شنبه', 6: 'جمعه'
}


def get_jalali_month_days(year_int, month_int):
    """محاسبه دقیق ۳۰، ۳۱ یا ۲۹ روزه بودن ماه شمسی"""
    if 1 <= month_int <= 6:
        return 31
    elif 7 <= month_int <= 11:
        return 30
    else:
        return 30 if jdatetime.date(year_int, 1, 1).isleap() else 29


def ensure_current_month_and_categories(user):
    """بررسی ورود به ماه جدید شمسی و ساخت خودکار آن + دسته‌بندی‌های پیش‌فرض بدون تکرار"""
    now_j = jdatetime.datetime.now()
    y_str = str(now_j.year)
    m_num = now_j.month
    m_title = f"{PERSIAN_MONTHS[m_num]} {now_j.year}"

    year_obj, _ = Year.objects.get_or_create(name=y_str)
    month_obj, _ = Month.objects.get_or_create(
        user=user,
        year=year_obj,
        month_number=m_num,
        defaults={'name': m_title}
    )

    setting, _ = UserFinanceSetting.objects.get_or_create(user=user)
    has_any_category = Category.objects.filter(user=user).exists()

    if not setting.defaults_created:
        if not has_any_category:
            defaults = [
                ('خوراک و سوپرمارکت', 'shopping-cart', None),
                ('مسکن و قبوض', 'home', None),
                ('حمل و نقل و خودرو', 'car', None),
                ('تفریح و کافه', 'coffee', None),
                ('تجهیزات و اشتراک‌ها', 'laptop', None),
                ('درمان و سلامت', 'heart-pulse', None),
            ]
            for name, icon, ceil in defaults:
                Category.objects.create(user=user, name=name, icone=icon, ceiling=ceil)
        setting.defaults_created = True
        setting.save(update_fields=['defaults_created'])

    return month_obj, now_j

def serialize_dashboard_state(user, active_month):
    """ساخت خروجی JSON کامل برای همگام‌سازی کل داشبورد بدون رفرش"""
    now_j = jdatetime.datetime.now()
    y_int = int(active_month.year.name)
    m_int = active_month.month_number
    total_days = get_jalali_month_days(y_int, m_int)

    is_current_period = (y_int == now_j.year and m_int == now_j.month)
    if is_current_period:
        current_day = now_j.day
        weekday_name = WEEKDAYS_FA[now_j.weekday()]
        full_date_text = f"{weekday_name} {now_j.day} {PERSIAN_MONTHS[m_int]} {y_int}"
    else:
        current_day = total_days
        full_date_text = f"پایان {active_month.name}"

    active_month.recalculate()

    categories = Category.objects.filter(user=user).order_by('id')
    transactions = active_month.MonthTran.select_related('category').order_by('id')

    all_months = Month.objects.filter(user=user).select_related('year')
    months_list = [
        {
            'id': m.id,
            'name': f"{m.name} (جاری)" if (int(m.year.name) == now_j.year and m.month_number == now_j.month) else m.name
        }
        for m in all_months
    ]

    return {
        'activeMonthId': active_month.id,
        'monthsList': months_list,
        'dayInfo': {
            'current': current_day,
            'total': total_days,
            'fullDateText': full_date_text
        },
        'summary': {
            'income': active_month.income,
            'spent': active_month.spent,
            'remainder': active_month.remainder,
        },
        'categories': [
            {
                'id': c.id,
                'name': c.name,
                'ceiling': c.ceiling,
                'icon': c.icone
            }
            for c in categories
        ],
        'transactions': [
            {
                'id': t.id,
                'type': t.choice,
                'title': t.title,
                'amount': t.cost,
                'category': t.category.id if t.category else None,
                'date': t.jalali_date_str or jdatetime.datetime.fromgregorian(datetime=t.date).strftime('%Y/%m/%d'),
                'time': t.time_str or jdatetime.datetime.fromgregorian(datetime=t.date).strftime('%H:%M'),
            }
            for t in transactions
        ]
    }


@login_required
def dashboard_view(request):
    active_month, _ = ensure_current_month_and_categories(request.user)
    initial_state = serialize_dashboard_state(request.user, active_month)
    return render(request, 'index.html', {
        'initial_state_json': json.dumps(initial_state, ensure_ascii=False)
    })


@login_required
def api_get_month_data(request, month_id):
    month_obj = get_object_or_404(Month, id=month_id, user=request.user)
    data = serialize_dashboard_state(request.user, month_obj)
    return JsonResponse({'status': 'ok', 'state': data})


@login_required
@require_POST
def api_add_transaction(request):
    payload = json.loads(request.body)
    month_obj = get_object_or_404(Month, id=payload.get('month_id'), user=request.user)

    tx_type = payload.get('type')
    title = payload.get('title', '').strip()
    cost = int(payload.get('amount', 0))
    cat_id = payload.get('category')
    j_date = payload.get('date', '').strip()
    t_str = payload.get('time', '').strip()

    if not title or cost <= 0 or tx_type not in ['income', 'expense']:
        return JsonResponse({'status': 'error', 'message': 'اطلاعات نامعتبر است'}, status=400)

    cat_obj = None
    if tx_type == 'expense' and cat_id:
        cat_obj = get_object_or_404(Category, id=cat_id, user=request.user)

    Transaction.objects.create(
        month=month_obj,
        category=cat_obj,
        title=title,
        choice=tx_type,
        cost=cost,
        jalali_date_str=j_date,
        time_str=t_str
    )

    data = serialize_dashboard_state(request.user, month_obj)
    return JsonResponse({'status': 'ok', 'state': data})


@login_required
@require_POST
def api_delete_transaction(request, tx_id):
    tx = get_object_or_404(Transaction, id=tx_id, month__user=request.user)
    month_obj = tx.month
    tx.delete()

    data = serialize_dashboard_state(request.user, month_obj)
    return JsonResponse({'status': 'ok', 'state': data})


@login_required
@require_POST
def api_add_category(request):
    payload = json.loads(request.body)
    month_obj = get_object_or_404(Month, id=payload.get('month_id'), user=request.user)

    name = payload.get('name', '').strip()
    icone = payload.get('icon', 'tag').strip()
    ceiling_raw = payload.get('ceiling')
    ceiling = int(ceiling_raw) if ceiling_raw not in [None, '', 0, '0'] else None

    if not name:
        return JsonResponse({'status': 'error', 'message': 'نام دسته‌بندی الزامی است'}, status=400)

    Category.objects.create(
        user=request.user,
        name=name,
        icone=icone,
        ceiling=ceiling
    )

    data = serialize_dashboard_state(request.user, month_obj)
    return JsonResponse({'status': 'ok', 'state': data})


@login_required
@require_POST
def api_delete_category(request, cat_id):
    """حذف دسته‌بندی به همراه تراکنش‌های داخل آن و بازمحاسبه خودکار تمام ماه‌های درگیر"""
    payload = json.loads(request.body or '{}')
    active_month = get_object_or_404(Month, id=payload.get('month_id'), user=request.user)
    cat_obj = get_object_or_404(Category, id=cat_id, user=request.user)

    # پیدا کردن تمام ماه‌هایی که تراکنشی در این دسته‌بندی داشته‌اند تا موجودی‌شان سینک شود
    affected_month_ids = list(
        Transaction.objects.filter(category=cat_obj).values_list('month_id', flat=True).distinct()
    )

    # حذف دسته‌بندی (به دلیل on_delete=models.CASCADE تراکنش‌های داخل آن نیز حذف می‌شوند)
    cat_obj.delete()

    # همگام‌سازی مجدد همه ماه‌های درگیر
    for m in Month.objects.filter(id__in=affected_month_ids):
        m.recalculate()

    data = serialize_dashboard_state(request.user, active_month)
    return JsonResponse({'status': 'ok', 'state': data})


@login_required
@require_POST
def api_update_base_salary(request):
    payload = json.loads(request.body)
    month_obj = get_object_or_404(Month, id=payload.get('month_id'), user=request.user)
    new_amount = int(payload.get('amount', 0))

    base_tx = month_obj.MonthTran.filter(choice='income').order_by('id').first()
    if base_tx:
        base_tx.cost = new_amount
        base_tx.save(update_fields=['cost'])
    else:
        now_j = jdatetime.datetime.now()
        Transaction.objects.create(
            month=month_obj,
            title='حقوق پایه ماهانه',
            choice='income',
            cost=new_amount,
            jalali_date_str=now_j.strftime('%Y/%m/%d'),
            time_str=now_j.strftime('%H:%M')
        )

    data = serialize_dashboard_state(request.user, month_obj)
    return JsonResponse({'status': 'ok', 'state': data})



# Authenticate 

def ViewAuthen(request):
    if request.user.is_authenticated:
            return redirect('money:dashbord')
    return render(request,'authen.html')


def Register(request):
    if request.user.is_authenticated:
        return redirect('money:dashbord')
    if request.method == 'POST':
        name = request.POST.get('name')
        user = request.POST.get('user')
        pass1 = request.POST.get('pass1')
        pass2 = request.POST.get('pass2')
        if CustomUser.objects.filter(phone_number=user).exists():
            p = 'این کاربر قبلا ثبت نام کرده '
            return render(request,'authen.html',{'p':p})
        if pass1 != pass2:
            p = 'پسورد ها یکسان نیستن'
            return render(request,'authen.html',{'p':p})
        
        if CustomUser.objects.filter(full_name=name).exists():
            p = 'این نام قبلا ثبت شده لطفا از یک نام دیگه استفاده کنید '
            return render(request,'authen.html',{'p':p})
        encrypted_phone = get_encrypted_phone(user)
        if not encrypted_phone:
            p = 'خطا در پردازش شماره موبایل'
            return render(request, 'authen.html', {'p': p})
            
        result = send_login_request(encrypted_phone)
        if not result.get("success") or "ticket" not in result:
            p = f"خطا در ارسال کد تایید: {result.get('error', 'نامشخص')}"
            return render(request, 'authen.html', {'p': p})
        
        name_s = request.session['name'] = name
        user_s = request.session['user'] = user
        pass1_s = request.session['pass1'] = pass1
        request.session['ticket'] = result["ticket"]
        return redirect('money:very')

def verify(request):
    if request.user.is_authenticated:
        return redirect('money:dashbord')

    name = request.session.get('name')
    user = request.session.get('user')
    pass1 = request.session.get('pass1')
    ticket = request.session.get('ticket')

    if not (name and user and pass1 and ticket):
        return redirect('money:register') 
    if request.method == 'POST':
        code = request.POST.get('code') 
        verify_result = verify_otp(ticket, code)

        if verify_result.get("success"):
            new_user = CustomUser.objects.create_user(phone_number=user,full_name=name,password=pass1)

            if new_user:
                for key in ['name', 'user', 'pass1', 'ticket']:
                    request.session.pop(key, None)

                login(request, new_user, backend='account.authentication.PhoneAuthBackend')
                return redirect('money:dashbord')
        else:
            p = 'کد وارد شده اشتباه است '
            return render(request, 'verify.html', {'p': p})

    return render(request, 'verify.html')





def Login_user(request):
    if request.user.is_authenticated:
        return redirect('money:dashbord')

    if request.method == 'POST':
        phone = request.POST.get('user')
        pass1 = request.POST.get('pass')

        user = authenticate(
            request,
            phone_number=phone,
            password=pass1
        )

        if user is not None:
            login(
                request,
                user,
                backend='account.authentication.PhoneAuthBackend'
            )
            return redirect('money:dashbord')

        else:
            p = 'اطلاعات وارد شده معتبر نیست'
            return render(request, 'authen.html', {'p': p})

    return render(request, 'authen.html')
           
def logout_user(request):
    logout(request)
    return redirect('money:authen')