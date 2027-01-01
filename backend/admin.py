"""Restricted operations: no raw identity, accounting or balance editors."""
import csv

from django import forms
from django.contrib import admin, messages
from django.contrib.admin.views.main import IncorrectLookupParameters
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponse, HttpResponseRedirect
from django.middleware.csrf import get_token
from django.urls import path
from django.utils import timezone
from django.utils.html import format_html, format_html_join

from .consultations import purge_record, sales_access, update_sales
from .models import Consultation, ConsultationAudit
from .models import AccountDeletionRequest, InvoiceRequest
from .models import RegistrationAttribution
from .account import update_deletion_request, require_sensitive, update_invoice_request
from .commerce.models import BillingIssue, ServiceRefund, CreditRefund
from .models import AuditEvent, BillingAccount
from .models import StoreDemandSignup, StoreLaunchNotice, StoreWorkflow, StoreWorkflowAudit


def sensitive_admin(request):
    try:
        require_sensitive(request)
    except ValueError:
        return HttpResponse('请先在个人设置中完成设备确认。 / Confirm your device in account settings.',status=403)
    return None


@admin.register(ServiceRefund, CreditRefund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ('id', 'amount_minor', 'review_status', 'created_at')
    actions = ('approve_requests',)

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_approve_permission(self, request):
        return request.user.has_perm('commerce.change_'+self.model._meta.model_name)

    @admin.display(description='处理状态')
    def review_status(self, obj):
        return obj.status if isinstance(obj, ServiceRefund) else obj.review_state if obj.state == 'reserved' else obj.state

    @admin.action(description='确认例外申请符合退款规则（尚未退款到账）', permissions=('approve',))
    def approve_requests(self, request, queryset):
        import hashlib
        from .commerce.refunds import approve_credit_refund, approve_service_refund
        try:
            with transaction.atomic():
                refused = sensitive_admin(request)
                if refused:
                    return refused
                if not self.has_approve_permission(request):
                    return HttpResponse('无权审核退款。', status=403)
                rows = list(queryset)
                account_ids = [row.account_id if isinstance(row, ServiceRefund) else row.payment.order.account_id for row in rows]
                list(BillingAccount.objects.select_for_update().filter(pk__in=account_ids).order_by('pk'))
                approved = 0
                for row in rows:
                    if isinstance(row, ServiceRefund):
                        if row.status != 'review':
                            continue
                        approve_service_refund(row.account, row.pk, request.user,
                            evidence_hash=hashlib.sha256(f'{request.request_id}:{row.pk}'.encode()).hexdigest())
                    else:
                        row = CreditRefund.objects.select_for_update().select_related('payment__order__account').get(pk=row.pk)
                        if row.state != 'reserved' or row.review_state != 'review':
                            continue
                        approve_credit_refund(row.payment.order.account, row.pk, request.user)
                    approved += 1
        except ValueError as exc:
            if str(exc) in ('SEPARATION_OF_DUTIES_VIOLATION', 'FORBIDDEN'):
                return HttpResponse('禁止自提自审退款或无权审核退款。', status=403)
            raise
        self.message_user(request, f'已审核{approved}笔；实际退款仍须渠道确认。', messages.SUCCESS)

# A sales console must not turn into an identity/permissions editor.
for model in (get_user_model(), Group):
    if admin.site.is_registered(model):
        admin.site.unregister(model)


class ConsultationForm(forms.ModelForm):
    edit_version = forms.IntegerField(widget=forms.HiddenInput)

    class Meta:
        model = Consultation
        fields = ('owner', 'status', 'notes')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['edit_version'].initial = self.instance.version
        users = get_user_model().objects.filter(is_active=True, is_staff=True)
        self.fields['owner'].queryset = users.filter(pk__in=[user.pk for user in users
                                                           if sales_access(user)])
        self.fields['notes'].max_length = 4000


class AccountDeletionForm(forms.ModelForm):
    class Meta:
        model = AccountDeletionRequest
        fields = ('status', 'progress_message', 'delay_reason', 'expected_completion_at')


@admin.register(AccountDeletionRequest)
class AccountDeletionAdmin(admin.ModelAdmin):
    form = AccountDeletionForm
    list_display = ('id', 'user_id', 'status', 'created_at', 'first_response_due_at', 'completion_due_at')
    readonly_fields = ('id', 'user', 'policy_version', 'blockers', 'created_at', 'first_response_due_at',
        'completion_due_at', 'first_responded_at', 'completed_at', 'retain_until')
    fields = readonly_fields + ('status', 'progress_message', 'delay_reason', 'expected_completion_at')
    actions = None

    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_staff and request.user.has_perm('backend.manage_account_deletion')

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_change_permission(self, request, obj=None):
        return self.has_module_permission(request) and (obj is None or obj.status != 'completed')

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        require_sensitive(request)
        update_deletion_request(obj.pk, actor=request.user, status=obj.status,
            progress_message=obj.progress_message, delay_reason=obj.delay_reason,
            expected_completion_at=obj.expected_completion_at)

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        if request.method=='POST':
            denied=sensitive_admin(request)
            if denied is not None:
                return denied
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except ValidationError as exc:
            self.message_user(request, str(exc), level=messages.ERROR)
            return HttpResponseRedirect(request.path)

    def log_change(self, request, obj, message):
        # Dedicated audit stores action keys, never reviewer free text.
        pass


@admin.register(Consultation)
class ConsultationAdmin(admin.ModelAdmin):
    form = ConsultationForm
    list_display = ('id', 'company', 'status', 'owner', 'created_at', 'completed_at', 'purged_at')
    list_filter = ('status', 'purged_at')
    list_per_page = 30
    ordering = ('-created_at',)
    readonly_fields = ('id', 'company', 'phone', 'email', 'question', 'created_at',
                       'updated_at', 'completed_at', 'purge_at', 'purged_at')
    fields = readonly_fields + ('owner', 'status', 'notes', 'edit_version')
    actions = ('purge_personal_information',)

    def has_module_permission(self, request):
        return sales_access(request.user)

    def has_view_permission(self, request, obj=None):
        return sales_access(request.user)

    def has_change_permission(self, request, obj=None):
        return sales_access(request.user) and (obj is None or not obj.purged_at)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        require_sensitive(request)
        update_sales(obj.pk, actor=request.user, version=form.cleaned_data['edit_version'],
            owner_id=obj.owner_id, status=obj.status, notes=obj.notes,
            request_id=getattr(request, 'request_id', None))

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        try:
            with transaction.atomic():
                if request.method=='POST':
                    denied=sensitive_admin(request)
                    if denied is not None:
                        return denied
                return super().changeform_view(request, object_id, form_url, extra_context)
        except ValidationError as exc:
            self.message_user(request, str(exc), level=messages.ERROR)
            return HttpResponseRedirect(request.path)

    def get_actions(self, request):
        actions = super().get_actions(request)
        if not sales_access(request.user, 'purge_consultation'):
            actions.pop('purge_personal_information', None)
        return actions

    @admin.action(description='提前清除所选申请的个人信息（需要确认）')
    def purge_personal_information(self, request, queryset):
        if not sales_access(request.user, 'purge_consultation'):
            return HttpResponse(status=403)
        denied=sensitive_admin(request)
        if denied is not None:
            return denied
        if request.POST.get('confirm_purge') != 'yes':
            selected = format_html_join('', '<input type="hidden" name="_selected_action" value="{}">',
                                       ((str(item.pk),) for item in queryset))
            return HttpResponse(format_html(
                '<!doctype html><html lang="zh"><meta charset="utf-8"><title>确认清除个人信息</title>'
                '<h1>确认清除个人信息</h1><p>将清除所选 {} 项申请的公司、联系方式、问题全文和备注。'
                '操作不可恢复，处理历史仅保留无原文审计。</p><form method="post">'
                '<input type="hidden" name="csrfmiddlewaretoken" value="{}">{}'
                '<input type="hidden" name="action" value="purge_personal_information">'
                '<button name="confirm_purge" value="yes">确认清除</button></form></html>',
                queryset.count(), get_token(request), selected))
        with transaction.atomic():
            require_sensitive(request)
            count = sum(purge_record(pk, actor=request.user) for pk in queryset.values_list('pk', flat=True))
        self.message_user(request, f'已清除 {count} 项申请的个人信息。')

    def log_change(self, request, obj, message):
        # Dedicated audit above intentionally excludes free-text/admin representations.
        pass


@admin.register(ConsultationAudit)
class ConsultationAuditAdmin(admin.ModelAdmin):
    list_display = ('consultation_id', 'actor_id', 'action', 'created_at')
    readonly_fields = ('consultation', 'actor', 'action', 'request_id', 'created_at')

    def has_module_permission(self, request):
        return sales_access(request.user)

    def has_view_permission(self, request, obj=None):
        return sales_access(request.user)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RegistrationAttribution)
class RegistrationAttributionAdmin(admin.ModelAdmin):
    list_display = ('user_number', 'invitation_code_text', 'blogger', 'registration_time')
    readonly_fields = list_display
    fields = list_display
    list_filter = ('invitation_code__code', 'invitation_code__blogger', ('registered_at', admin.DateFieldListFilter))
    list_per_page = 30
    ordering = ('-registered_at', '-pk')
    actions = None
    change_list_template = 'admin/backend/registrationattribution/change_list.html'

    @admin.display(description='用户编号')
    def user_number(self, obj):
        return obj.user_id

    @admin.display(description='邀请码')
    def invitation_code_text(self, obj):
        return obj.invitation_code_id

    @admin.display(description='对应博主')
    def blogger(self, obj):
        return obj.invitation_code.blogger

    @admin.display(description='注册时间')
    def registration_time(self, obj):
        return obj.registered_at

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('invitation_code')

    def has_module_permission(self, request):
        return (request.user.is_active and request.user.is_staff and
                request.user.has_perm('backend.view_registration_attribution'))

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        if request.method not in ('GET', 'HEAD'):
            return HttpResponse(status=405)
        return super().changelist_view(request, extra_context={**(extra_context or {}),
            'can_export_attributions': self.has_module_permission(request) and
                request.user.has_perm('backend.export_registration_attribution')})

    def get_urls(self):
        return [path('export/', self.admin_site.admin_view(self.export_csv),
                     name='backend_registrationattribution_export')] + super().get_urls()

    def export_csv(self, request):
        if not self.has_module_permission(request) or not request.user.has_perm('backend.export_registration_attribution'):
            return HttpResponse(status=403)
        if request.method not in ('GET', 'HEAD'):
            return HttpResponse(status=405)
        denied=sensitive_admin(request)
        if denied is not None:
            return denied
        # Unknown/duplicate parameters must not turn a failed filter into a full export.
        allowed = {'invitation_code__code', 'invitation_code__code__exact',
            'invitation_code__blogger', 'invitation_code__blogger__exact',
            'registered_at__gte', 'registered_at__lt', 'p', 'o', '_facets'}
        if any(key not in allowed or len(request.GET.getlist(key)) != 1 for key in request.GET):
            return HttpResponse(status=400)
        try:
            records = self.get_changelist_instance(request).queryset
        except (IncorrectLookupParameters, ValidationError, ValueError):
            return HttpResponse(status=400)
        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="registration-attributions.csv"'
        response['Cache-Control'] = 'no-store'
        response.write('\ufeff')
        writer = csv.writer(response)
        writer.writerow(['用户编号', '邀请码', '对应博主', '注册时间'])
        for record in records.iterator(chunk_size=500):
            blogger = record.invitation_code.blogger
            if blogger.lstrip().startswith(('=', '+', '-', '@', '\t', '\r', '\n')):
                blogger = "'" + blogger
            writer.writerow([record.user_id, record.invitation_code_id, blogger,
                             timezone.localtime(record.registered_at).isoformat()])
        return response


class InvoiceRequestForm(forms.ModelForm):
    invoice_action=forms.ChoiceField(choices=[('accept','受理'),('needs_information','等待补充'),
        ('record_issued','记录财务已开具'),('send','发送已批准发票通知')])

    class Meta:
        model=InvoiceRequest
        fields=('invoice_reference',)


@admin.register(InvoiceRequest)
class InvoiceRequestAdmin(admin.ModelAdmin):
    form=InvoiceRequestForm
    list_display=('id','status','created_at','updated_at')
    readonly_fields=('id','account','order','created_by','recipient_email','title','tax_number',
        'status','created_at','updated_at','handled_by')
    fields=readonly_fields+('invoice_reference','invoice_action')
    actions=None

    def has_module_permission(self,request):
        return request.user.is_active and request.user.is_staff and request.user.has_perm('backend.manage_invoice')

    def has_view_permission(self,request,obj=None):
        return self.has_module_permission(request)

    def has_change_permission(self,request,obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self,request):
        return False

    def has_delete_permission(self,request,obj=None):
        return False

    def save_model(self,request,obj,form,change):
        update_invoice_request(request,obj.pk,action=form.cleaned_data['invoice_action'],
            invoice_reference=form.cleaned_data.get('invoice_reference',''))

    def log_change(self,request,obj,message):
        pass  # InvoiceAudit stores keys only; no customer/finance free text.

    def changeform_view(self,request,object_id=None,form_url='',extra_context=None):
        if request.method=='POST':
            denied=sensitive_admin(request)
            if denied is not None:
                return denied
        try:
            return super().changeform_view(request,object_id,form_url,extra_context)
        except ValueError as exc:
            self.message_user(request,str(exc),level=messages.ERROR)
            return HttpResponseRedirect(request.path)



class _StoreReadOnlyAdmin(admin.ModelAdmin):
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StoreWorkflow)
class StoreWorkflowAdmin(_StoreReadOnlyAdmin):
    list_display = ('slug', 'status', 'status_changed_at', 'created_at')
    readonly_fields = ('slug', 'status', 'name_zh', 'name_en', 'status_changed_at', 'created_at')


@admin.register(StoreWorkflowAudit)
class StoreWorkflowAuditAdmin(_StoreReadOnlyAdmin):
    list_display = ('workflow_id', 'from_status', 'to_status', 'operator', 'created_at')
    readonly_fields = ('workflow', 'from_status', 'to_status', 'operator', 'reason', 'created_at')


@admin.register(StoreDemandSignup)
class StoreDemandSignupAdmin(_StoreReadOnlyAdmin):
    list_display = ('id', 'workflow_id', 'user_id', 'account_id', 'notify', 'created_at')
    readonly_fields = ('id', 'workflow', 'user', 'account', 'notify', 'created_at')


class BillingIssueForm(forms.ModelForm):
    state = forms.ChoiceField(
        choices=[('open', '待排查'), ('in_review', '排查中'), ('resolved', '已核查关单')],
        label='处置状态',
    )
    triage_note = forms.CharField(
        required=False,
        max_length=500,
        label='排查备注',
        widget=forms.Textarea(attrs={'rows': 3}),
        help_text='仅记录脱敏排查结论（限500字），不改写任何账务或外部流水原值；关单时必填。',
    )

    class Meta:
        model = BillingIssue
        fields = ('state',)

    def clean_triage_note(self):
        note = (self.cleaned_data.get('triage_note') or '').strip()
        if any((ord(ch) < 32 and ch not in ('\n', '\r', '\t')) or ord(ch) == 127 for ch in note):
            raise ValidationError('排查备注包含非法控制字符。')
        return note

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('state') == 'resolved' and not cleaned.get('triage_note'):
            raise ValidationError('关单前请填写排查备注。')
        return cleaned


@admin.register(BillingIssue)
class BillingIssueAdmin(admin.ModelAdmin):
    form = BillingIssueForm
    list_display = ('id', 'account_id', 'code', 'object_type', 'object_id', 'state', 'first_seen_at', 'last_seen_at')
    list_filter = ('state', 'code', 'object_type')
    list_per_page = 30
    ordering = ('-last_seen_at', '-first_seen_at')
    readonly_fields = ('id', 'account', 'code', 'object_type', 'object_id', 'first_seen_at', 'last_seen_at')
    fields = readonly_fields + ('state', 'triage_note')
    actions = ('mark_in_review', 'resolve_issues')

    def has_module_permission(self, request):
        return (
            request.user.is_active
            and request.user.is_staff
            and (
                request.user.has_perm('commerce.view_billingissue')
                or request.user.has_perm('commerce.change_billingissue')
            )
        )

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_change_permission(self, request, obj=None):
        return (
            request.user.is_active
            and request.user.is_staff
            and request.user.has_perm('commerce.change_billingissue')
        )

    def has_triage_permission(self, request):
        return self.has_change_permission(request)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        if not self.has_triage_permission(request):
            actions.pop('mark_in_review', None)
            actions.pop('resolve_issues', None)
        return actions

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        if request.method == 'POST':
            denied = sensitive_admin(request)
            if denied is not None:
                return denied
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except ValidationError as exc:
            self.message_user(request, str(exc), level=messages.ERROR)
            return HttpResponseRedirect(request.path)

    def save_model(self, request, obj, form, change):
        require_sensitive(request)
        if not self.has_change_permission(request, obj):
            raise ValidationError('无权处置账务异常。')
        new_state = form.cleaned_data['state']
        if new_state not in ('open', 'in_review', 'resolved'):
            raise ValidationError('无效的处置状态。')
        triage_note = form.cleaned_data.get('triage_note', '')
        with transaction.atomic():
            BillingAccount.objects.select_for_update().get(pk=obj.account_id)
            locked = BillingIssue.objects.select_for_update().get(pk=obj.pk)
            prev_state = locked.state
            locked.state = new_state
            locked.save(update_fields=['state'])
            obj.state = new_state
            AuditEvent.objects.create(
                actor=request.user,
                account=locked.account,
                action=f'billing_issue.{new_state}',
                request_id=locked.pk,
            )
        obj._triage_log_message = f'state:{prev_state}->{new_state}; note:{triage_note}' if triage_note else f'state:{prev_state}->{new_state}'

    def log_change(self, request, obj, message):
        summary = getattr(obj, '_triage_log_message', None) or message
        return super().log_change(request, obj, summary)

    def _bulk_transition(self, request, queryset, *, target_state, allowed_from, success_label):
        refused = sensitive_admin(request)
        if refused is not None:
            return refused
        if not self.has_triage_permission(request):
            return HttpResponse('无权处置账务异常。', status=403)
        with transaction.atomic():
            require_sensitive(request)
            rows = list(queryset.select_related('account'))
            account_ids = sorted({row.account_id for row in rows})
            list(BillingAccount.objects.select_for_update().filter(pk__in=account_ids).order_by('pk'))
            updated = 0
            for row in rows:
                locked = BillingIssue.objects.select_for_update().select_related('account').get(pk=row.pk)
                if locked.state not in allowed_from:
                    continue
                prev_state = locked.state
                locked.state = target_state
                locked.save(update_fields=['state'])
                AuditEvent.objects.create(
                    actor=request.user,
                    account=locked.account,
                    action=f'billing_issue.{target_state}',
                    request_id=locked.pk,
                )
                locked._triage_log_message = f'bulk:{prev_state}->{target_state}'
                self.log_change(request, locked, locked._triage_log_message)
                updated += 1
        self.message_user(request, f'{success_label}{updated}条账务异常并已写入审计日志。', messages.SUCCESS)
        return None

    @admin.action(description='标记为排查中（记录审计）', permissions=('triage',))
    def mark_in_review(self, request, queryset):
        return self._bulk_transition(
            request,
            queryset,
            target_state='in_review',
            allowed_from=('open',),
            success_label='已标记排查中',
        )

    @admin.action(description='核查关单（标记已解决并记录审计）', permissions=('triage',))
    def resolve_issues(self, request, queryset):
        return self._bulk_transition(
            request,
            queryset,
            target_state='resolved',
            allowed_from=('open', 'in_review'),
            success_label='已核查关单',
        )


@admin.register(StoreLaunchNotice)
class StoreLaunchNoticeAdmin(_StoreReadOnlyAdmin):
    list_display = ('id', 'signup_id', 'channel', 'state', 'attempts', 'sent_at')
    readonly_fields = ('id', 'signup', 'channel', 'state', 'failure_reason', 'attempts',
                       'provider_reference', 'sent_at', 'created_at', 'updated_at')