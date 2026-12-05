"""Analytics aggregation and CSV report generation services."""
import csv
import io
from datetime import date, datetime
from django.db.models import Count, Q
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from gatepasses.models import GatePassApplication
from security.models import GateExitRecord, GateReturnRecord


def _safe_csv_cell(value) -> str:
    """Prevent CSV formula injection while formatting cell values cleanly."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def _format_ist(dt) -> str:
    if not dt:
        return ""
    return timezone.localtime(dt).strftime("%Y-%m-%d %H:%M:%S IST")


def _parse_optional_date(raw: str | None, field_name: str) -> date | None:
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError({field_name: "Date must be in YYYY-MM-DD format."}) from exc


def get_hod_analytics(date_from_str: str | None = None, date_to_str: str | None = None) -> dict:
    """Compute real-time analytics from MySQL records."""
    date_from = _parse_optional_date(date_from_str, "date_from")
    date_to = _parse_optional_date(date_to_str, "date_to")

    apps_qs = GatePassApplication.objects.select_related("student")
    exits_qs = GateExitRecord.objects.select_related("student", "application")
    returns_qs = GateReturnRecord.objects.select_related("student", "application")

    if date_from:
        apps_qs = apps_qs.filter(departure_date__gte=date_from)
        exits_qs = exits_qs.filter(actual_exit_datetime__date__gte=date_from)
        returns_qs = returns_qs.filter(actual_return_datetime__date__gte=date_from)
    if date_to:
        apps_qs = apps_qs.filter(departure_date__lte=date_to)
        exits_qs = exits_qs.filter(actual_exit_datetime__date__lte=date_to)
        returns_qs = returns_qs.filter(actual_return_datetime__date__lte=date_to)

    daily_exits = [
        {"date": str(row["day"]), "count": row["count"]}
        for row in exits_qs.annotate(day=TruncDate("actual_exit_datetime"))
        .values("day")
        .annotate(count=Count("id"))
        .order_by("day")
    ]
    daily_returns = [
        {
            "date": str(row["day"]),
            "count": row["count"],
            "late_count": row["late_count"],
        }
        for row in returns_qs.annotate(day=TruncDate("actual_return_datetime"))
        .values("day")
        .annotate(
            count=Count("id"),
            late_count=Count("id", filter=Q(is_late=True)),
        )
        .order_by("day")
    ]
    monthly_stats = [
        {
            "month": row["month"].strftime("%Y-%m") if row["month"] else "",
            "total_applications": row["total"],
            "approved": row["approved"],
            "rejected": row["rejected"],
            "completed": row["completed"],
            "pending": row["pending"],
        }
        for row in apps_qs.annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(
            total=Count("id"),
            approved=Count("id", filter=Q(status=GatePassApplication.Status.APPROVED)),
            rejected=Count("id", filter=Q(status=GatePassApplication.Status.REJECTED)),
            completed=Count("id", filter=Q(status=GatePassApplication.Status.COMPLETED)),
            pending=Count("id", filter=Q(status=GatePassApplication.Status.PENDING)),
        )
        .order_by("month")
    ]
    section_stats = list(
        apps_qs.values("student__department", "student__section")
        .annotate(
            total_applications=Count("id"),
            approved=Count("id", filter=Q(status=GatePassApplication.Status.APPROVED)),
            completed=Count("id", filter=Q(status=GatePassApplication.Status.COMPLETED)),
            rejected=Count("id", filter=Q(status=GatePassApplication.Status.REJECTED)),
            pending=Count("id", filter=Q(status=GatePassApplication.Status.PENDING)),
        )
        .order_by("student__department", "student__section")
    )
    academic_year_stats = list(
        apps_qs.values("student__academic_year")
        .annotate(
            total_applications=Count("id"),
            approved=Count("id", filter=Q(status=GatePassApplication.Status.APPROVED)),
            completed=Count("id", filter=Q(status=GatePassApplication.Status.COMPLETED)),
            rejected=Count("id", filter=Q(status=GatePassApplication.Status.REJECTED)),
            pending=Count("id", filter=Q(status=GatePassApplication.Status.PENDING)),
        )
        .order_by("student__academic_year")
    )
    student_wise_records = list(
        apps_qs.values("student__id", "student__register_number", "student__full_name", "student__section")
        .annotate(
            total_applications=Count("id"),
            completed=Count("id", filter=Q(status=GatePassApplication.Status.COMPLETED)),
            rejected=Count("id", filter=Q(status=GatePassApplication.Status.REJECTED)),
        )
        .order_by("-total_applications")[:50]
    )

    total_returns = returns_qs.count()
    late_returns = returns_qs.filter(is_late=True).count()
    on_time_returns = total_returns - late_returns
    pending_count = apps_qs.filter(status=GatePassApplication.Status.PENDING).count()

    return {
        "daily_exits": daily_exits,
        "daily_returns": daily_returns,
        "monthly_statistics": monthly_stats,
        "section_wise_statistics": section_stats,
        "academic_year_statistics": academic_year_stats,
        "student_wise_records": student_wise_records,
        "late_return_statistics": {
            "total_returns": total_returns,
            "late_returns": late_returns,
            "on_time_returns": on_time_returns,
            "late_percentage": round((late_returns / total_returns) * 100, 2) if total_returns else 0.0,
        },
        "pending_application_statistics": {
            "total_pending": pending_count,
        },
    }


CSV_HEADERS = [
    "Student Name",
    "Register Number",
    "Department",
    "Section",
    "Application Number",
    "Reason",
    "Actual Exit Date & Time",
    "Actual Return Date & Time",
    "Return Method",
    "Return Punctuality",
]


def _build_gate_csv(applications_qs) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(CSV_HEADERS)

    for app in applications_qs:
        exit_rec = getattr(app, "exit_record", None)
        ret_rec = getattr(app, "return_record", None)
        if ret_rec is None:
            punctuality = "NOT_RETURNED" if exit_rec else "NOT_EXITED"
        else:
            punctuality = "LATE" if ret_rec.is_late else "ON_TIME"

        writer.writerow([
            _safe_csv_cell(app.student.full_name),
            _safe_csv_cell(app.student.register_number),
            _safe_csv_cell(app.student.department),
            _safe_csv_cell(app.student.section),
            _safe_csv_cell(app.application_number),
            _safe_csv_cell(app.reason),
            _safe_csv_cell(_format_ist(exit_rec.actual_exit_datetime) if exit_rec else ""),
            _safe_csv_cell(_format_ist(ret_rec.actual_return_datetime) if ret_rec else ""),
            _safe_csv_cell(ret_rec.return_method if ret_rec else ""),
            _safe_csv_cell(punctuality),
        ])
    return output.getvalue()


def generate_exit_csv(date_from_str: str | None = None, date_to_str: str | None = None) -> str:
    date_from = _parse_optional_date(date_from_str, "date_from")
    date_to = _parse_optional_date(date_to_str, "date_to")

    qs = (
        GatePassApplication.objects.select_related("student", "exit_record", "return_record")
        .filter(exit_record__isnull=False)
        .order_by("-exit_record__actual_exit_datetime")
    )
    if date_from:
        qs = qs.filter(exit_record__actual_exit_datetime__date__gte=date_from)
    if date_to:
        qs = qs.filter(exit_record__actual_exit_datetime__date__lte=date_to)
    return _build_gate_csv(qs)


def generate_return_csv(date_from_str: str | None = None, date_to_str: str | None = None) -> str:
    date_from = _parse_optional_date(date_from_str, "date_from")
    date_to = _parse_optional_date(date_to_str, "date_to")

    qs = (
        GatePassApplication.objects.select_related("student", "exit_record", "return_record")
        .filter(return_record__isnull=False)
        .order_by("-return_record__actual_return_datetime")
    )
    if date_from:
        qs = qs.filter(return_record__actual_return_datetime__date__gte=date_from)
    if date_to:
        qs = qs.filter(return_record__actual_return_datetime__date__lte=date_to)
    return _build_gate_csv(qs)


def generate_student_history_csv(
    student_id: str | None = None,
    register_number: str | None = None,
    date_from_str: str | None = None,
    date_to_str: str | None = None,
) -> str:
    date_from = _parse_optional_date(date_from_str, "date_from")
    date_to = _parse_optional_date(date_to_str, "date_to")

    qs = GatePassApplication.objects.select_related(
        "student", "exit_record", "return_record"
    ).order_by("-created_at")

    if student_id:
        qs = qs.filter(student_id=student_id)
    if register_number:
        qs = qs.filter(student__register_number__iexact=register_number.strip())
    if date_from:
        qs = qs.filter(departure_date__gte=date_from)
    if date_to:
        qs = qs.filter(departure_date__lte=date_to)
    return _build_gate_csv(qs)


def generate_daily_csv(report_date_str: str | None = None) -> str:
    target_date = _parse_optional_date(report_date_str, "date") or timezone.localdate()
    qs = (
        GatePassApplication.objects.select_related("student", "exit_record", "return_record")
        .filter(
            Q(exit_record__actual_exit_datetime__date=target_date)
            | Q(return_record__actual_return_datetime__date=target_date)
            | Q(departure_date=target_date)
        )
        .distinct()
        .order_by("-created_at")
    )
    return _build_gate_csv(qs)


def generate_monthly_csv(year_str: str | None = None, month_str: str | None = None) -> str:
    today = timezone.localdate()
    try:
        year = int(year_str) if year_str else today.year
        month = int(month_str) if month_str else today.month
        if not (1 <= month <= 12):
            raise ValueError
    except ValueError as exc:
        raise ValidationError({"detail": "Invalid year or month parameter."}) from exc

    qs = (
        GatePassApplication.objects.select_related("student", "exit_record", "return_record")
        .filter(departure_date__year=year, departure_date__month=month)
        .order_by("-departure_date", "-created_at")
    )
    return _build_gate_csv(qs)
