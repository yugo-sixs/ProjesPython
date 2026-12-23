import re
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.db.models import Prefetch
from django.http import HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Attendance, AttendanceRecord, Department, Employee, EmployeeSchedule, Justification, Position, WorkSchedule, WorkScheduleDay
from .permissions import IsEmployee, IsHumanResources
from .serializers import (
    AttendanceCaptureSerializer,
    AttendanceSerializer,
    EmployeeSerializer,
    EmployeeScheduleSerializer,
    JustificationSerializer,
    WorkScheduleSerializer,
)
from .services import register_attendance_record


WEEKDAYS = [
    (WorkScheduleDay.Weekday.MONDAY, "Lunes"),
    (WorkScheduleDay.Weekday.TUESDAY, "Martes"),
    (WorkScheduleDay.Weekday.WEDNESDAY, "Miércoles"),
    (WorkScheduleDay.Weekday.THURSDAY, "Jueves"),
    (WorkScheduleDay.Weekday.FRIDAY, "Viernes"),
    (WorkScheduleDay.Weekday.SATURDAY, "Sábado"),
    (WorkScheduleDay.Weekday.SUNDAY, "Domingo"),
]


def build_next_employee_number(role_type="WORKER"):
    """
    Genera el próximo número de empleado según el tipo de rol.
    - WORKER: EMP-XXX
    - RH: RH-XXX
    """
    prefix = "RH" if role_type == "RH" else "EMP"
    
    # Filtrar solo los números que comienzan con el prefijo actual
    values = Employee.objects.filter(employee_number__startswith=prefix).values_list("employee_number", flat=True)
    numeric_values = []
    for value in values:
        match = re.search(r"(\d+)$", str(value))
        if match:
            numeric_values.append(int(match.group(1)))

    next_number = max(numeric_values) + 1 if numeric_values else 1
    return f"{prefix}-{next_number:03d}"


def build_unique_username(first_name, last_name):
    User = get_user_model()
    first = re.sub(r"[^a-z0-9]+", "", first_name.lower()) or "empleado"
    last_initial = re.sub(r"[^a-z0-9]+", "", last_name[:1].lower()) if last_name else ""
    username = f"{first}.{last_initial}" if last_initial else first
    candidate_username = username
    counter = 1
    while User.objects.filter(username=candidate_username).exists():
        candidate_username = f"{username}{counter}"
        counter += 1
    return candidate_username


def welcome_view(request):
    return render(request, "welcome.html")


def logout_view(request):
    logout(request)
    return redirect("home")


def rh_login_view(request):
    if request.user.is_authenticated:
        if request.user.is_superuser:
            return redirect("rh-admin-dashboard")
        if request.user.is_staff and not request.user.is_superuser:
            return redirect("rh-dashboard")
        if hasattr(request.user, "employee"):
            return redirect("rh-my-attendance")
        return redirect("rh-dashboard")

    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            if user.is_superuser:
                return redirect("rh-admin-dashboard")
            if user.is_staff and not user.is_superuser:
                return redirect("rh-dashboard")
            if hasattr(user, "employee"):
                return redirect("rh-my-attendance")
            return redirect("rh-dashboard")
    else:
        form = AuthenticationForm(request)

    return render(request, "login.html", {"form": form})


@login_required(login_url="rh-login")
def rh_admin_dashboard_view(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a este panel")

    return render(request, "admin_dashboard.html")


@login_required(login_url="rh-login")
def rh_dashboard_view(request):
    if request.user.is_superuser:
        return redirect("rh-admin-dashboard")
    if not request.user.is_staff:
        return HttpResponseForbidden("No tienes acceso a este panel")

    total_employees = Employee.objects.count()
    active_schedules = WorkSchedule.objects.filter(active=True).count()
    total_attendances = Attendance.objects.count()
    recent_attendances = Attendance.objects.select_related("employee").order_by("-date")[:8]

    return render(
        request,
        "dashboard.html",
        {
            "total_employees": total_employees,
            "active_schedules": active_schedules,
            "total_attendances": total_attendances,
            "recent_attendances": recent_attendances,
        },
    )


@login_required(login_url="rh-login")
def rh_my_attendance_view(request):
    if request.user.is_superuser or request.user.is_staff:
        return HttpResponseForbidden("Esta vista es solo para trabajadores")

    employee = getattr(request.user, "employee", None)
    return render(
        request,
        "my_attendance.html",
        {
            "employee_name": str(employee) if employee else request.user.username,
            "employee_number": employee.employee_number if employee else "N/A",
        },
    )


@login_required(login_url="rh-login")
def rh_employees_view(request):
    if not request.user.is_superuser and not request.user.is_staff:
        return HttpResponseForbidden("No tienes acceso a esta vista")

    def render_employee_page(employee_to_edit=None, form_data=None, form_error=""):
        employee_username = (
            employee_to_edit.user.username
            if employee_to_edit and employee_to_edit.user_id
            else ""
        )
        active_schedule = (
            employee_to_edit.schedule_assignments.filter(active=True).select_related("schedule").first()
            if employee_to_edit
            else None
        )
        employees = Employee.objects.prefetch_related("schedule_assignments__schedule").order_by(
            "first_name",
            "last_name",
        )
        schedules = WorkSchedule.objects.filter(active=True).order_by("name")
        departments = Department.objects.filter(active=True).order_by("name")
        positions = Position.objects.filter(active=True).order_by("name")
        role_type_context = employee_to_edit.role_type if employee_to_edit else Employee.RoleType.WORKER

        if form_data:
            employee_number_value = form_data.get("employee_number", "")
            employee_username = form_data.get("username", "")
            selected_role_type = form_data.get("role_type", Employee.RoleType.WORKER)
            selected_status = form_data.get("status", Employee.Status.ACTIVE)
            department_value = form_data.get("department") or form_data.get("department_old", "")
            position_value = form_data.get("position") or form_data.get("position_old", "")
            selected_schedule_id = form_data.get("schedule_id", "")
            schedule_start_date_value = form_data.get("schedule_start_date", "")
        else:
            employee_number_value = (
                employee_to_edit.employee_number if employee_to_edit else build_next_employee_number(role_type_context)
            )
            selected_role_type = role_type_context
            selected_status = employee_to_edit.status if employee_to_edit else Employee.Status.ACTIVE
            department_value = employee_to_edit.department if employee_to_edit else ""
            position_value = employee_to_edit.position if employee_to_edit else ""
            selected_schedule_id = active_schedule.schedule_id if active_schedule else ""
            schedule_start_date_value = active_schedule.start_date if active_schedule else ""

        return render(
            request,
            "employees.html",
            {
                "employees": employees,
                "employee_to_edit": employee_to_edit,
                "employee_username": employee_username,
                "employee_number_value": employee_number_value,
                "selected_role_type": selected_role_type,
                "selected_status": selected_status,
                "department_value": department_value,
                "position_value": position_value,
                "selected_schedule_id": selected_schedule_id,
                "schedule_start_date_value": schedule_start_date_value,
                "form_data": form_data,
                "form_error": form_error,
                "next_employee_number": build_next_employee_number(role_type_context),
                "next_rh_number": build_next_employee_number("RH"),
                "next_worker_number": build_next_employee_number("WORKER"),
                "active_schedule": active_schedule,
                "schedules": schedules,
                "departments": departments,
                "positions": positions,
            },
        )

    def render_username_error(employee_to_edit, message):
        submitted_fields = (
            "employee_id",
            "employee_number",
            "role_type",
            "status",
            "first_name",
            "last_name",
            "username",
            "department",
            "department_old",
            "department_custom",
            "position",
            "position_old",
            "position_custom",
            "schedule_id",
            "schedule_start_date",
        )
        form_data = {field: request.POST.get(field, "") for field in submitted_fields}
        return render_employee_page(
            employee_to_edit,
            form_data=form_data,
            form_error=message,
        )

    if request.method == "POST":
        employee_id = request.POST.get("employee_id")
        employee = Employee.objects.get(pk=employee_id) if employee_id else None
        if employee is None:
            employee = Employee()

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "").strip()
        User = get_user_model()
        existing_user = None
        conflicting_users = User.objects.filter(username__iexact=username) if username else User.objects.none()
        if employee.user_id:
            conflicting_users = conflicting_users.exclude(pk=employee.user_id)
        existing_user = conflicting_users.first()
        if existing_user:
            employee_to_edit = employee if employee_id else None
            if employee_id:
                return render_username_error(
                    employee_to_edit,
                    "Ese nombre de usuario ya pertenece a otra cuenta.",
                )
            if existing_user.is_superuser:
                return render_username_error(
                    None,
                    "No se puede vincular una cuenta superusuario como empleado.",
                )
            if Employee.objects.filter(user_id=existing_user.pk).exists():
                return render_username_error(
                    None,
                    "Ese usuario ya está asociado a otro empleado.",
                )

        # Obtener el rol_type antes de asignarlo
        role_type = request.POST.get("role_type", Employee.RoleType.WORKER)
        
        # Capturar el número de empleado del formulario
        employee_number = request.POST.get("employee_number", "").strip()
        
        # Si es un empleado nuevo y no tiene número, generar uno según el rol
        # Si el usuario envió un número, usarlo; si no, generar uno
        if not employee.employee_number:
            employee.employee_number = employee_number or build_next_employee_number(role_type)

        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        employee.first_name = first_name
        employee.last_name = last_name
        
        # Manejar departamento: puede venir del select o del input personalizado
        department_name = request.POST.get("department", "") or request.POST.get("department_custom", "")
        department_name = department_name.strip()
        if department_name:
            # Si no existe, crear el departamento
            department_obj, created = Department.objects.get_or_create(
                name=department_name,
                defaults={"active": True}
            )
            employee.department = department_name
        else:
            employee.department = ""
        
        # Manejar puesto: puede venir del select o del input personalizado
        position_name = request.POST.get("position", "") or request.POST.get("position_custom", "")
        position_name = position_name.strip()
        if position_name:
            # Si no existe, crear el puesto
            position_obj, created = Position.objects.get_or_create(
                name=position_name,
                defaults={"active": True}
            )
            employee.position = position_name
        else:
            employee.position = ""
        
        status_value = request.POST.get("status", Employee.Status.ACTIVE)
        schedule_id = request.POST.get("schedule_id")
        schedule_start_date = request.POST.get("schedule_start_date") or timezone.localdate()

        employee.role_type = role_type
        employee.status = status_value

        if not employee.user_id:
            if existing_user:
                user = existing_user
                if password:
                    user.set_password(password)
            else:
                username_value = username or build_unique_username(first_name, last_name)
                user = User.objects.create_user(username=username_value, password=password or "empleado123")
            user.is_staff = role_type in (
                Employee.RoleType.RH,
                Employee.RoleType.MANAGER,
                Employee.RoleType.SUPERVISOR,
            )
            user.is_superuser = False
            user.save(update_fields=["is_staff", "is_superuser"])
            employee.user = user
        else:
            username_value = username or employee.user.username
            employee.user.username = username_value
            if password:
                employee.user.set_password(password)
            employee.user.is_staff = role_type in (
                Employee.RoleType.RH,
                Employee.RoleType.MANAGER,
                Employee.RoleType.SUPERVISOR,
            )
            employee.user.is_superuser = False
            employee.user.save()

        employee.save()

        if schedule_id and role_type == Employee.RoleType.WORKER:
            schedule = get_object_or_404(WorkSchedule, pk=schedule_id)
            EmployeeSchedule.objects.filter(employee=employee, active=True).update(active=False)
            EmployeeSchedule.objects.create(
                employee=employee,
                schedule=schedule,
                start_date=schedule_start_date,
                active=True,
            )

        return redirect("rh-employees")

    editing_id = request.GET.get("edit")
    employee_to_edit = get_object_or_404(Employee, pk=editing_id) if editing_id else None
    return render_employee_page(employee_to_edit)


def parse_decimal(value, default):
    try:
        return Decimal(value)
    except (InvalidOperation, TypeError):
        return Decimal(default)


def build_schedule_day_rows(schedule=None):
    existing_days = {}
    if schedule:
        existing_days = {day.weekday: day for day in schedule.days.all()}

    rows = []
    for weekday, label in WEEKDAYS:
        day = existing_days.get(weekday)
        rows.append(
            {
                "weekday": int(weekday),
                "label": label,
                "start_time": day.start_time.strftime("%H:%M") if day else "08:00",
                "end_time": day.end_time.strftime("%H:%M") if day else "17:00",
                "tolerance_minutes": day.tolerance_minutes if day else 10,
                "regular_hours": day.regular_hours if day else Decimal("8.00"),
                "food_break_minutes": day.food_break_minutes if day else 60,
                "is_rest_day": day.is_rest_day if day else weekday in (6, 7),
            }
        )
    return rows


def build_weekly_attendance_summary(queryset):
    summaries = {}
    for attendance in queryset:
        week_start = attendance.date - timedelta(days=attendance.date.weekday())
        key = (week_start, attendance.employee_id)
        if key not in summaries:
            summaries[key] = {
                "week_start": week_start,
                "week_end": week_start + timedelta(days=6),
                "employee": attendance.employee,
                "counted_hours": Decimal("0.00"),
                "authorized_overtime_hours": Decimal("0.00"),
                "unauthorized_overtime_hours": Decimal("0.00"),
            }

        overtime = attendance.overtime_hours or Decimal("0.00")
        regular_hours = max(
            Decimal("0.00"),
            (attendance.total_hours or Decimal("0.00")) - overtime,
        )
        summary = summaries[key]
        summary["counted_hours"] += regular_hours
        if attendance.overtime_authorized:
            summary["counted_hours"] += overtime
            summary["authorized_overtime_hours"] += overtime
        else:
            summary["unauthorized_overtime_hours"] += overtime

    return sorted(
        summaries.values(),
        key=lambda item: (item["week_start"], item["employee"].employee_number),
        reverse=True,
    )


def can_manage_overtime(user):
    return user.is_superuser or Employee.objects.filter(
        user_id=user.pk,
        role_type=Employee.RoleType.RH,
    ).exists()


def save_schedule_days(schedule, post_data):
    for weekday, _label in WEEKDAYS:
        prefix = f"day_{int(weekday)}"
        is_rest_day = post_data.get(f"{prefix}_is_rest_day") == "on"
        start_time = post_data.get(f"{prefix}_start_time") or "00:00"
        end_time = post_data.get(f"{prefix}_end_time") or "00:00"
        tolerance = int(post_data.get(f"{prefix}_tolerance_minutes") or 10)
        regular_hours = parse_decimal(post_data.get(f"{prefix}_regular_hours"), "8.00")
        food_break_minutes = int(post_data.get(f"{prefix}_food_break_minutes") or 60)

        WorkScheduleDay.objects.update_or_create(
            schedule=schedule,
            weekday=weekday,
            defaults={
                "start_time": start_time,
                "end_time": end_time,
                "tolerance_minutes": tolerance,
                "regular_hours": regular_hours,
                "food_break_minutes": food_break_minutes,
                "is_rest_day": is_rest_day,
            },
        )


@login_required(login_url="rh-login")
def rh_schedules_view(request):
    if not request.user.is_superuser and not request.user.is_staff:
        return HttpResponseForbidden("No tienes acceso a esta vista")

    if request.method == "POST":
        schedule_id = request.POST.get("schedule_id")
        schedule = WorkSchedule.objects.get(pk=schedule_id) if schedule_id else None
        if schedule is None:
            schedule = WorkSchedule()
        schedule.name = request.POST.get("name", "").strip()
        schedule.description = request.POST.get("description", "").strip()
        schedule.active = request.POST.get("active") == "on"
        schedule.save()
        save_schedule_days(schedule, request.POST)
        return redirect("rh-schedules")

    editing_id = request.GET.get("edit")
    schedule_to_edit = get_object_or_404(WorkSchedule, pk=editing_id) if editing_id else None
    schedules = WorkSchedule.objects.prefetch_related("days").order_by("name")
    return render(
        request,
        "schedules.html",
        {
            "schedules": schedules,
            "schedule_to_edit": schedule_to_edit,
            "schedule_day_rows": build_schedule_day_rows(schedule_to_edit),
        },
    )


@login_required(login_url="rh-login")
def rh_attendance_report_view(request):
    if not request.user.is_superuser and not request.user.is_staff:
        return HttpResponseForbidden("No tienes acceso a esta vista")

    puede_autorizar_horas_extra = can_manage_overtime(request.user)
    if request.method == "POST":
        if not puede_autorizar_horas_extra:
            return HttpResponseForbidden("Solo RH y superadministradores pueden autorizar horas extra")

        action = request.POST.get("action")
        attendance_id = request.POST.get("attendance_id")
        attendance = get_object_or_404(Attendance, pk=attendance_id)

        if action not in ("authorize", "revoke"):
            return HttpResponseBadRequest("Acción de autorización inválida")
        if attendance.overtime_hours <= Decimal("0.00"):
            return HttpResponseBadRequest("El registro no tiene horas extra")

        if action == "authorize":
            attendance.overtime_authorized = True
            attendance.overtime_authorized_by = request.user
            attendance.overtime_authorized_at = timezone.now()
        else:
            attendance.overtime_authorized = False
            attendance.overtime_authorized_by = None
            attendance.overtime_authorized_at = None
        attendance.save(
            update_fields=[
                "overtime_authorized",
                "overtime_authorized_by",
                "overtime_authorized_at",
                "updated_at",
            ]
        )
        return redirect(request.get_full_path())

    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")

    queryset = Attendance.objects.select_related(
        "employee",
        "schedule_day__schedule",
        "overtime_authorized_by",
    )
    if start_date:
        queryset = queryset.filter(date__gte=start_date)
    if end_date:
        queryset = queryset.filter(date__lte=end_date)

    horas_extra = (
        queryset.filter(overtime_hours__gt=Decimal("0.00")).order_by(
            "overtime_authorized",
            "-date",
            "employee__employee_number",
        )
        if puede_autorizar_horas_extra
        else queryset.none()
    )

    empleados_activos = Employee.objects.filter(status=Employee.Status.ACTIVE).order_by(
        "last_name",
        "first_name",
        "employee_number",
    )
    empleado_id = request.GET.get("empleado")
    empleado_seleccionado = (
        empleados_activos.filter(pk=empleado_id).first()
        if empleado_id and empleado_id.isdecimal()
        else None
    )
    asistencias_por_empleado = queryset.none()
    summary = None
    weekly_summary = []
    if empleado_seleccionado:
        asistencias_empleado = queryset.filter(employee=empleado_seleccionado)
        asistencias_por_empleado = asistencias_empleado.order_by("-date").prefetch_related(
            Prefetch(
                "records",
                queryset=AttendanceRecord.objects.order_by("device_datetime"),
                to_attr="report_records",
            )
        )
        summary = {
            "total": asistencias_empleado.count(),
            "puntuales": asistencias_empleado.filter(status=Attendance.Status.ON_TIME).count(),
            "tolerancias": asistencias_empleado.filter(status=Attendance.Status.TOLERANCE).count(),
            "retardos": asistencias_empleado.filter(status=Attendance.Status.LATE).count(),
            "faltas": asistencias_empleado.filter(status=Attendance.Status.ABSENT).count(),
            "justificados": asistencias_empleado.filter(status=Attendance.Status.JUSTIFIED).count(),
        }
        weekly_summary = build_weekly_attendance_summary(asistencias_empleado)
    asistencias_todas = queryset.order_by("-date")[:50]
    asistencias_hoy = queryset.filter(date=timezone.localdate()).order_by(
        "-date",
        "employee__employee_number",
    )[:50]

    return render(
        request,
        "attendance_report.html",
        {
            "empleados_activos": empleados_activos,
            "empleado_id": str(empleado_seleccionado.pk) if empleado_seleccionado else "",
            "empleado_seleccionado": empleado_seleccionado,
            "asistencias_por_empleado": asistencias_por_empleado,
            "asistencias_todas": asistencias_todas,
            "attendances": asistencias_hoy,
            "summary": summary,
            "weekly_summary": weekly_summary,
            "horas_extra": horas_extra,
            "puede_autorizar_horas_extra": puede_autorizar_horas_extra,
            "start_date": start_date or "",
            "end_date": end_date or "",
        },
    )


class MobileProfileView(APIView):
    permission_classes = [IsEmployee]

    def get(self, request):
        return Response(EmployeeSerializer(request.user.employee).data)


class MobileAttendanceHistoryView(APIView):
    permission_classes = [IsEmployee]

    def get(self, request):
        queryset = (
            Attendance.objects.filter(employee=request.user.employee)
            .prefetch_related("records")
            .select_related("employee")
            .order_by("-date")[:60]
        )
        serializer = AttendanceSerializer(queryset, many=True, context={"request": request})
        return Response(serializer.data)


class MobileCheckInView(APIView):
    permission_classes = [IsEmployee]

    def post(self, request):
        serializer = AttendanceCaptureSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        attendance = register_attendance_record(
            request.user.employee,
            AttendanceRecord.RecordType.CHECK_IN,
            serializer.validated_data,
            request,
        )
        response = AttendanceSerializer(attendance, context={"request": request})
        return Response(response.data, status=status.HTTP_201_CREATED)


class MobileCheckOutView(APIView):
    permission_classes = [IsEmployee]

    def post(self, request):
        serializer = AttendanceCaptureSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        attendance = register_attendance_record(
            request.user.employee,
            AttendanceRecord.RecordType.CHECK_OUT,
            serializer.validated_data,
            request,
        )
        response = AttendanceSerializer(attendance, context={"request": request})
        return Response(response.data, status=status.HTTP_201_CREATED)


class EmployeeViewSet(viewsets.ModelViewSet):
    permission_classes = [IsHumanResources]
    queryset = Employee.objects.select_related("user").all()
    serializer_class = EmployeeSerializer


class WorkScheduleViewSet(viewsets.ModelViewSet):
    permission_classes = [IsHumanResources]
    queryset = WorkSchedule.objects.prefetch_related("days").all()
    serializer_class = WorkScheduleSerializer


class EmployeeScheduleViewSet(viewsets.ModelViewSet):
    permission_classes = [IsHumanResources]
    queryset = EmployeeSchedule.objects.select_related("employee", "schedule").all()
    serializer_class = EmployeeScheduleSerializer

    def perform_create(self, serializer):
        assignment = serializer.save()
        self._deactivate_other_active_assignments(assignment)

    def perform_update(self, serializer):
        assignment = serializer.save()
        self._deactivate_other_active_assignments(assignment)

    @staticmethod
    def _deactivate_other_active_assignments(assignment):
        if assignment.active:
            EmployeeSchedule.objects.filter(employee=assignment.employee, active=True).exclude(pk=assignment.pk).update(active=False)


class AttendanceViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsHumanResources]
    queryset = Attendance.objects.select_related("employee").prefetch_related("records").all()
    serializer_class = AttendanceSerializer

    @action(detail=True, methods=["post"])
    def justify(self, request, pk=None):
        attendance = self.get_object()
        serializer = JustificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(
            attendance=attendance,
            employee=attendance.employee,
            approved_by=request.user,
        )
        attendance.status = serializer.validated_data["justification_type"]
        attendance.modified_by = request.user
        attendance.notes = serializer.validated_data["reason"]
        attendance.save(update_fields=["status", "modified_by", "notes", "updated_at"])
        return Response(AttendanceSerializer(attendance, context={"request": request}).data)


class ReportSummaryView(APIView):
    permission_classes = [IsHumanResources]

    def get(self, request):
        queryset = Attendance.objects.all()
        start_date = request.query_params.get("start_date")
        end_date = request.query_params.get("end_date")
        if start_date:
            queryset = queryset.filter(date__gte=start_date)
        if end_date:
            queryset = queryset.filter(date__lte=end_date)

        return Response(
            {
                "total": queryset.count(),
                "puntuales": queryset.filter(status=Attendance.Status.ON_TIME).count(),
                "tolerancias": queryset.filter(status=Attendance.Status.TOLERANCE).count(),
                "retardos": queryset.filter(status=Attendance.Status.LATE).count(),
                "faltas": queryset.filter(status=Attendance.Status.ABSENT).count(),
                "justificados": queryset.filter(status=Attendance.Status.JUSTIFIED).count(),
            }
        )
