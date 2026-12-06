import csv
import io
from collections import defaultdict
from datetime import date, datetime
from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone

from gatepasses.models import GatePassApplication
from security.models import GateExitRecord, GateReturnRecord
from security.services import get_ist_day_bounds


def _sanitize_csv_cell(value) -> str:
    """Prevent CSV formula injection in spreadsheet software."""
    if value is None:
        return ''
    text = str(value)
    if text and text[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + text
    return text


def _format_ist(dt: datetime | None) -> str:
    if dt is None:
        return ''
    return timezone.localtime(dt).strftime('%Y-%m-%d %H:%M:%S IST')


def _parse_date_param(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError:
        return None


def _apply_common_filters(qs, params, *, dt_field: str):
    start_date = _parse_date_param(params.get('start_date'))
    end_date = _parse_date_param(params.get('end_date'))
    if start_date:
        start_dt, _ = get_ist_day_bounds(start_date)
        qs = qs.filter(**{f'{dt_field}__gte': start_dt})
    if end_date:
        _, end_dt = get_ist_day_bounds(end_date)
        qs = qs.filter(**{f'{dt_field}__lt': end_dt})

    if params.get('department'):
        qs = qs.filter(student__department__iexact=params['department'].strip())
    if params.get('section'):
        qs = qs.filter(student__section__iexact=params['section'].strip())
    if params.get('academic_year'):
        try:
            qs = qs.filter(student__academic_year=int(params['academic_year']))
        except ValueError:
            pass
    if params.get('register_number'):
        qs = qs.filter(student__register_number__iexact=params['register_number'].strip())
    if params.get('student_id'):
        try:
            qs = qs.filter(student_id=int(params['student_id']))
        except ValueError:
            pass
    return qs


def build_hod_analytics(params=None) -> dict:
    params = params or {}
    exits_qs = _apply_common_filters(
        GateExitRecord.objects.select_related('application', 'student'),
        params,
        dt_field='actual_exit_datetime',
    )
    returns_qs = _apply_common_filters(
        GateReturnRecord.objects.select_related('application', 'student'),
        params,
        dt_field='actual_return_datetime',
    )

    daily_exits_map = defaultdict(int)
    monthly_exits_map = defaultdict(int)
    for actual_exit_dt in exits_qs.values_list('actual_exit_datetime', flat=True):
        local_dt = timezone.localtime(actual_exit_dt)
        daily_exits_map[local_dt.strftime('%Y-%m-%d')] += 1
        monthly_exits_map[local_dt.strftime('%Y-%m')] += 1

    daily_returns_map = defaultdict(int)
    monthly_returns_map = defaultdict(int)
    monthly_late_map = defaultdict(int)
    total_returns = 0
    late_returns = 0
    for ret in returns_qs.values('actual_return_datetime', 'is_late'):
        total_returns += 1
        local_dt = timezone.localtime(ret['actual_return_datetime'])
        day_key = local_dt.strftime('%Y-%m-%d')
        month_key = local_dt.strftime('%Y-%m')
        daily_returns_map[day_key] += 1
        monthly_returns_map[month_key] += 1
        if ret['is_late']:
            late_returns += 1
            monthly_late_map[month_key] += 1

    all_months = sorted(set(monthly_exits_map.keys()) | set(monthly_returns_map.keys()))
    monthly_statistics = [
        {
            'month': month,
            'exits': monthly_exits_map[month],
            'returns': monthly_returns_map[month],
            'late_returns': monthly_late_map[month],
        }
        for month in all_months
    ]

    section_stats = list(
        GatePassApplication.objects.values('student__department', 'student__section')
        .annotate(
            total_applications=Count('id'),
            approved=Count('id', filter=Q(status__in=[GatePassApplication.Status.APPROVED, GatePassApplication.Status.COMPLETED])),
            pending=Count('id', filter=Q(status=GatePassApplication.Status.PENDING)),
            rejected=Count('id', filter=Q(status=GatePassApplication.Status.REJECTED)),
        )
        .order_by('student__department', 'student__section')
    )

    year_stats = list(
        GatePassApplication.objects.values('student__academic_year')
        .annotate(
            total_applications=Count('id'),
            approved=Count('id', filter=Q(status__in=[GatePassApplication.Status.APPROVED, GatePassApplication.Status.COMPLETED])),
            pending=Count('id', filter=Q(status=GatePassApplication.Status.PENDING)),
            rejected=Count('id', filter=Q(status=GatePassApplication.Status.REJECTED)),
        )
        .order_by('student__academic_year')
    )

    student_records = list(
        GatePassApplication.objects.values(
            'student_id',
            'student__full_name',
            'student__register_number',
            'student__department',
            'student__section',
            'student__academic_year',
        )
        .annotate(
            total_applications=Count('id'),
            approved_count=Count('id', filter=Q(status__in=[GatePassApplication.Status.APPROVED, GatePassApplication.Status.COMPLETED])),
            completed_count=Count('id', filter=Q(status=GatePassApplication.Status.COMPLETED)),
            rejected_count=Count('id', filter=Q(status=GatePassApplication.Status.REJECTED)),
            pending_count=Count('id', filter=Q(status=GatePassApplication.Status.PENDING)),
        )
        .order_by('-total_applications', 'student__register_number')[:50]
    )

    on_time_returns = total_returns - late_returns
    late_rate = round((late_returns / total_returns) * 100, 2) if total_returns else 0.0

    pending_apps = GatePassApplication.objects.filter(status=GatePassApplication.Status.PENDING)
    pending_by_dept = list(
        pending_apps.values('student__department').annotate(count=Count('id')).order_by('-count')
    )

    return {
        'daily_exits': [
            {'date': d, 'count': daily_exits_map[d]} for d in sorted(daily_exits_map.keys())
        ],
        'daily_returns': [
            {'date': d, 'count': daily_returns_map[d]} for d in sorted(daily_returns_map.keys())
        ],
        'monthly_statistics': monthly_statistics,
        'section_wise_statistics': section_stats,
        'academic_year_statistics': year_stats,
        'student_wise_records': student_records,
        'late_return_statistics': {
            'total_returns': total_returns,
            'late_returns': late_returns,
            'on_time_returns': on_time_returns,
            'late_percentage': late_rate,
        },
        'pending_application_statistics': {
            'total_pending': pending_apps.count(),
            'by_department': pending_by_dept,
        },
    }


def _csv_response(*, filename: str, headers: list[str], rows: list[list]) -> HttpResponse:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_sanitize_csv_cell(col) for col in row])

    response = HttpResponse(buffer.getvalue(), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


COMMON_CSV_HEADERS = [
    'Student Name',
    'Register Number',
    'Department',
    'Section',
    'Application Number',
    'Reason',
    'Actual Exit Date & Time',
    'Actual Return Date & Time',
    'Return Method',
    'On-Time / Late Status',
]


def export_exit_records_csv(params=None) -> HttpResponse:
    params = params or {}
    exits = _apply_common_filters(
        GateExitRecord.objects.select_related(
            'application', 'application__return_record', 'student'
        ).order_by('-actual_exit_datetime'),
        params,
        dt_field='actual_exit_datetime',
    )

    rows = []
    for ex in exits:
        app = ex.application
        ret = getattr(app, 'return_record', None)
        late_status = (
            'LATE' if (ret and ret.is_late)
            else ('ON_TIME' if ret else 'OUTSIDE')
        )
        rows.append([
            ex.student.full_name,
            ex.student.register_number,
            ex.student.department,
            ex.student.section,
            app.application_number,
            app.reason,
            _format_ist(ex.actual_exit_datetime),
            _format_ist(ret.actual_return_datetime) if ret else '',
            ret.return_method if ret else '',
            late_status,
        ])

    return _csv_response(
        filename='gate_exit_records.csv',
        headers=COMMON_CSV_HEADERS,
        rows=rows,
    )


def export_return_records_csv(params=None) -> HttpResponse:
    params = params or {}
    returns = _apply_common_filters(
        GateReturnRecord.objects.select_related(
            'application', 'application__exit_record', 'student'
        ).order_by('-actual_return_datetime'),
        params,
        dt_field='actual_return_datetime',
    )

    if params.get('is_late') in ('true', 'True', '1'):
        returns = returns.filter(is_late=True)
    elif params.get('is_late') in ('false', 'False', '0'):
        returns = returns.filter(is_late=False)
    if params.get('return_method'):
        returns = returns.filter(return_method=params['return_method'].strip().upper())

    rows = []
    for ret in returns:
        app = ret.application
        ex = getattr(app, 'exit_record', None)
        rows.append([
            ret.student.full_name,
            ret.student.register_number,
            ret.student.department,
            ret.student.section,
            app.application_number,
            app.reason,
            _format_ist(ex.actual_exit_datetime) if ex else '',
            _format_ist(ret.actual_return_datetime),
            ret.return_method,
            'LATE' if ret.is_late else 'ON_TIME',
        ])

    return _csv_response(
        filename='gate_return_records.csv',
        headers=COMMON_CSV_HEADERS,
        rows=rows,
    )


def export_student_history_csv(params=None) -> HttpResponse:
    params = params or {}
    apps = GatePassApplication.objects.select_related(
        'student', 'exit_record', 'return_record'
    ).order_by('-created_at')

    if params.get('register_number'):
        apps = apps.filter(student__register_number__iexact=params['register_number'].strip())
    if params.get('student_id'):
        try:
            apps = apps.filter(student_id=int(params['student_id']))
        except ValueError:
            pass
    start_date = _parse_date_param(params.get('start_date'))
    end_date = _parse_date_param(params.get('end_date'))
    if start_date:
        apps = apps.filter(departure_date__gte=start_date)
    if end_date:
        apps = apps.filter(departure_date__lte=end_date)

    rows = []
    for app in apps:
        ex = getattr(app, 'exit_record', None)
        ret = getattr(app, 'return_record', None)
        late_status = (
            'LATE' if (ret and ret.is_late)
            else ('ON_TIME' if ret else app.status)
        )
        rows.append([
            app.student.full_name,
            app.student.register_number,
            app.student.department,
            app.student.section,
            app.application_number,
            app.reason,
            _format_ist(ex.actual_exit_datetime) if ex else '',
            _format_ist(ret.actual_return_datetime) if ret else '',
            ret.return_method if ret else '',
            late_status,
        ])

    return _csv_response(
        filename='student_gate_pass_history.csv',
        headers=COMMON_CSV_HEADERS,
        rows=rows,
    )


def export_daily_report_csv(params=None) -> HttpResponse:
    params = dict(params or {})
    if not params.get('start_date') and not params.get('end_date'):
        today_str = timezone.localdate().isoformat()
        params['start_date'] = today_str
        params['end_date'] = today_str
    response = export_exit_records_csv(params)
    response['Content-Disposition'] = 'attachment; filename="daily_gate_report.csv"'
    return response


def export_monthly_report_csv(params=None) -> HttpResponse:
    analytics = build_hod_analytics(params)
    rows = [
        [item['month'], item['exits'], item['returns'], item['late_returns']]
        for item in analytics['monthly_statistics']
    ]
    return _csv_response(
        filename='monthly_gate_report.csv',
        headers=['Month', 'Total Exits', 'Total Returns', 'Late Returns'],
        rows=rows,
    )
