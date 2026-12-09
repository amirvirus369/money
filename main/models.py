from django.db import models
from django.db.models import Sum
from account.models import CustomUser


class UserFinanceSetting(models.Model):
    """جلوگیری از ساخته شدن مجدد دسته‌های پیش‌فرض اگر کاربر همه آن‌ها را حذف کرد"""
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='finance_setting')
    defaults_created = models.BooleanField(default=False)

    def __str__(self):
        return f"Settings - {self.user}"


class Year(models.Model):
    name = models.CharField(max_length=50, unique=True)  # مثلاً: 1405

    def __str__(self):
        return self.name

    class Meta:
                verbose_name = 'سال '
                verbose_name_plural = 'سال ها'


class Category(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='UserCategories', null=True, blank=True)
    name = models.CharField(max_length=150)
    ceiling = models.BigIntegerField(null=True, blank=True)
    icone = models.CharField(max_length=50, default='tag')

    def __str__(self):
        return self.name

    class Meta:
                verbose_name = 'دسته بندی'
                verbose_name_plural = 'دسته بندی ها'


class Month(models.Model):
    year = models.ForeignKey(Year, on_delete=models.CASCADE, null=True, related_name='YearMonths')
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='UserMonth')
    month_number = models.IntegerField(default=1)  # 1 تا 12
    name = models.CharField(max_length=100)  # مثلاً: آذر ۱۴۰۵
    income = models.BigIntegerField(default=0)
    spent = models.BigIntegerField(default=0)
    remainder = models.BigIntegerField(default=0)

    class Meta:
        ordering = ['-year__name', '-month_number']

    def recalculate(self):
        """همگام‌سازی خودکار درآمد، خرج و باقی‌مانده با تراکنش‌های ثبت‌شده"""
        total_inc = self.MonthTran.filter(choice='income').aggregate(total=Sum('cost'))['total'] or 0
        total_exp = self.MonthTran.filter(choice='expense').aggregate(total=Sum('cost'))['total'] or 0
        self.income = total_inc
        self.spent = total_exp
        self.remainder = total_inc - total_exp
        self.save(update_fields=['income', 'spent', 'remainder'])

    def __str__(self):
        return f"{self.user} - {self.name}"
    class Meta:
                verbose_name = 'ماه'
                verbose_name_plural =  'ماه ها'


class Transaction(models.Model):
    CH = [
        ('income', 'درامد'),
        ('expense', 'خرج')
    ]
    month = models.ForeignKey(Month, on_delete=models.CASCADE, related_name='MonthTran')
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='CategoryTran', null=True, blank=True)
    title = models.CharField(max_length=200, default='تراکنش')
    choice = models.CharField(max_length=20, choices=CH)
    cost = models.BigIntegerField(default=0)
    date = models.DateTimeField(auto_now_add=True)
    jalali_date_str = models.CharField(max_length=20, blank=True)
    time_str = models.CharField(max_length=10, blank=True)

    def __str__(self):
        return f"{self.title} - {self.cost}"


    class Meta:
            verbose_name = 'تراکنش'
            verbose_name_plural = 'تراکنش ها'


class UserFinanceProfile(CustomUser):
    class Meta:
        proxy = True
        verbose_name = 'کاربر (گزارش مالی)'
        verbose_name_plural = 'کاربران (گزارش مالی)'