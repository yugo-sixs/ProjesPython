from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone as django_timezone

from attendance.models import Attendance, AttendanceRecord, Employee, WorkSchedule, WorkScheduleDay


class AttendanceReportEmployeeFilterTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.rh_user = user_model.objects.create_user(
            username="attendance_report_rh",
            password="secret123",
            is_staff=True,
        )
        self.employee = Employee.objects.create(
            user=user_model.objects.create_user(username="report_employee", password="secret123"),
            employee_number="EMP-REPORT",
            first_name="Ana",
            last_name="Reporte",
        )
        self.other_employee = Employee.objects.create(
            user=user_model.objects.create_user(username="other_report_employee", password="secret123"),
            employee_number="EMP-OTHER",
            first_name="Luis",
            last_name="Otro",
        )
        inactive_user = user_model.objects.create_user(username="inactive_report_employee", password="secret123")
        self.inactive_employee = Employee.objects.create(
            user=inactive_user,
            employee_number="EMP-INACTIVE",
            first_name="Eva",
            last_name="Inactiva",
            status=Employee.Status.INACTIVE,
        )
        schedule = WorkSchedule.objects.create(name="Matutina")
        schedule_day = WorkScheduleDay.objects.create(
            schedule=schedule,
            weekday=WorkScheduleDay.Weekday.MONDAY,
            start_time=time(8, 0),
            end_time=time(16, 0),
        )
        self.employee_attendance = Attendance.objects.create(
            employee=self.employee,
            date=date(2026, 12, 21),
            schedule_day=schedule_day,
            check_in_time=time(8, 5),
            check_out_time=time(16, 0),
            status=Attendance.Status.ON_TIME,
            total_hours="9.00",
            overtime_hours="1.00",
            overtime_authorized=True,
            overtime_authorized_by=self.rh_user,
            notes="Entrada registrada",
        )
        AttendanceRecord.objects.create(
            attendance=self.employee_attendance,
            employee=self.employee,
            record_type=AttendanceRecord.RecordType.CHECK_IN,
            device_date=date(2026, 12, 21),
            device_time=time(8, 5),
            device_datetime=datetime(2026, 12, 21, 8, 5, tzinfo=timezone.utc),
            latitude="19.43260000",
            longitude="-99.13320000",
            employee_photo="attendance/employee/face.jpg",
            environment_photo="attendance/environment/place.jpg",
        )
        self.other_attendance = Attendance.objects.create(
            employee=self.other_employee,
            date=date(2026, 12, 21),
            status=Attendance.Status.ABSENT,
            total_hours="7.00",
        )
        self.client.force_login(self.rh_user)

    def test_report_requires_employee_for_upper_table_and_keeps_all_attendances_below(self):
        response = self.client.get("/rh/reportes/asistencias/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["asistencias_por_empleado"].exists())
        self.assertEqual(
            list(response.context["asistencias_todas"]),
            [self.employee_attendance, self.other_attendance],
        )
        self.assertContains(response, "Seleccione un empleado para consultar sus asistencias")
        self.assertNotContains(response, "EMP-INACTIVE")
        self.assertIsNone(response.context["summary"])
        self.assertEqual(response.context["weekly_summary"], [])
        self.assertNotContains(response, "Horas trabajadas por semana")

    def test_selected_employee_filters_only_upper_table(self):
        response = self.client.get(
            "/rh/reportes/asistencias/",
            {"empleado": self.employee.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["asistencias_por_empleado"]),
            [self.employee_attendance],
        )
        self.assertEqual(
            list(response.context["asistencias_todas"]),
            [self.employee_attendance, self.other_attendance],
        )
        self.assertContains(response, "Matutina")
        self.assertContains(response, "Entrada registrada")
        self.assertContains(response, "Limpiar filtro")
        self.assertContains(response, "Lat: 19.4326")
        self.assertContains(response, "Long: -99.1332")
        self.assertContains(response, "/media/attendance/employee/face.jpg")
        self.assertContains(response, "/media/attendance/environment/place.jpg")
        self.assertEqual(response.context["summary"]["total"], 1)
        self.assertEqual(response.context["summary"]["puntuales"], 1)
        self.assertEqual(len(response.context["weekly_summary"]), 1)
        self.assertEqual(
            response.context["weekly_summary"][0]["counted_hours"],
            Decimal("9.00"),
        )

    def test_attendance_without_capture_data_displays_placeholders(self):
        response = self.client.get(
            "/rh/reportes/asistencias/",
            {"empleado": self.other_employee.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sin ubicación")
        self.assertContains(response, "Sin imagen")

    def test_all_employee_table_shows_only_attendances_from_today(self):
        user_model = get_user_model()
        employee = Employee.objects.create(
            user=user_model.objects.create_user(username="today_report_employee", password="secret123"),
            employee_number="EMP-TODAY",
            first_name="Hoy",
            last_name="Reporte",
        )
        today = django_timezone.localdate()
        today_attendance = Attendance.objects.create(employee=employee, date=today)
        Attendance.objects.create(employee=employee, date=today - timedelta(days=1))

        response = self.client.get("/rh/reportes/asistencias/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["attendances"]), [today_attendance])
        self.assertNotContains(response, "No hay registros de asistencia de hoy.")
