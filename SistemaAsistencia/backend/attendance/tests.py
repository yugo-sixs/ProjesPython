from datetime import date, time
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from attendance.models import Attendance, Department, Employee, EmployeeSchedule, WorkSchedule, WorkScheduleDay
from attendance.serializers import AttendanceCaptureSerializer
from attendance.services import calculate_worked_hours


class RootUrlTests(SimpleTestCase):
    def test_root_welcome_page_is_available(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sistema de Checado")

    def test_api_root_is_public(self):
        response = self.client.get("/api/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["title"], "API de control de asistencia")
        self.assertIn("rh", response.json()["endpoints"])

    def test_rh_login_page_is_available(self):
        response = self.client.get("/rh/login/")

        self.assertEqual(response.status_code, 200)


class EmployeeManagementTests(TestCase):
    def setUp(self):
        self.User = get_user_model()

    def test_rh_can_create_employee_with_auto_number_and_role(self):
        rh_user = self.User.objects.create_user(username="rh_test", password="secret123", is_staff=True)
        self.client.force_login(rh_user)

        response = self.client.post(
            "/rh/empleados/",
            {
                "first_name": "Carlos",
                "last_name": "Pérez",
                "department": "Ventas",
                "position": "Vendedor",
                "status": "ACTIVO",
                "role_type": "WORKER",
            },
        )

        self.assertEqual(response.status_code, 302)
        employee = Employee.objects.get(first_name="Carlos", last_name="Pérez")
        self.assertEqual(employee.employee_number, "EMP-001")
        self.assertEqual(employee.role_type, "WORKER")

    def test_existing_unlinked_user_is_reused_and_appears_in_employee_list(self):
        rh_user = self.User.objects.create_user(username="rh_duplicate", password="secret123", is_staff=True)
        existing_user = self.User.objects.create_user(username="Saul", password="existing123")
        self.client.force_login(rh_user)

        response = self.client.post(
            "/rh/empleados/",
            {
                "first_name": "Carlos",
                "last_name": "Pérez",
                "username": "saul",
                "department": "Departamento sin crear",
                "position": "Puesto sin crear",
                "status": "ACTIVO",
                "role_type": "WORKER",
            },
        )

        self.assertEqual(response.status_code, 302)
        employee = Employee.objects.get(first_name="Carlos", last_name="Pérez")
        self.assertEqual(employee.user, existing_user)
        self.assertEqual(employee.user.username, "Saul")
        self.assertTrue(existing_user.check_password("existing123"))
        self.assertTrue(Department.objects.filter(name="Departamento sin crear").exists())

        response = self.client.get("/rh/empleados/")
        self.assertContains(response, "Carlos Pérez")

    def test_user_already_linked_to_employee_cannot_be_reused(self):
        rh_user = self.User.objects.create_user(username="rh_duplicate_link", password="secret123", is_staff=True)
        existing_user = self.User.objects.create_user(username="existing_employee_user", password="secret123")
        Employee.objects.create(
            user=existing_user,
            employee_number="EMP-EXISTING",
            first_name="Existing",
            last_name="Employee",
        )
        self.client.force_login(rh_user)

        response = self.client.post(
            "/rh/empleados/",
            {
                "first_name": "Another",
                "last_name": "Employee",
                "username": "existing_employee_user",
                "status": "ACTIVO",
                "role_type": "WORKER",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ese usuario ya está asociado a otro empleado.")
        self.assertEqual(Employee.objects.count(), 1)

    def test_rh_can_create_schedule_days(self):
        rh_user = self.User.objects.create_user(username="rh_schedule", password="secret123", is_staff=True)
        self.client.force_login(rh_user)

        payload = {
            "name": "Matutino",
            "description": "Horario base",
            "active": "on",
        }
        for weekday in range(1, 8):
            payload[f"day_{weekday}_start_time"] = "08:00"
            payload[f"day_{weekday}_end_time"] = "16:00"
            payload[f"day_{weekday}_tolerance_minutes"] = "10"
            payload[f"day_{weekday}_regular_hours"] = "8.00"
            payload[f"day_{weekday}_food_break_minutes"] = "60"
        payload["day_6_is_rest_day"] = "on"
        payload["day_7_is_rest_day"] = "on"

        response = self.client.post("/rh/horarios/", payload)

        self.assertEqual(response.status_code, 302)
        schedule = WorkSchedule.objects.get(name="Matutino")
        self.assertEqual(schedule.days.count(), 7)
        self.assertEqual(WorkScheduleDay.objects.get(schedule=schedule, weekday=1).food_break_minutes, 60)
        self.assertTrue(WorkScheduleDay.objects.get(schedule=schedule, weekday=6).is_rest_day)

    def test_manager_and_supervisor_profiles_can_authorize_overtime(self):
        rh_user = self.User.objects.create_user(username="rh_profiles", password="secret123", is_staff=True)
        self.client.force_login(rh_user)

        for role_type in ("MANAGER", "SUPERVISOR"):
            response = self.client.post(
                "/rh/empleados/",
                {
                    "first_name": role_type.title(),
                    "last_name": "Profile",
                    "department": "Operaciones",
                    "position": role_type.title(),
                    "status": "ACTIVO",
                    "role_type": role_type,
                },
            )
            self.assertEqual(response.status_code, 302)
            employee = Employee.objects.get(first_name=role_type.title())
            self.assertEqual(employee.role_type, role_type)
            self.assertTrue(employee.user.is_staff)

    def test_worked_hours_exclude_food_break(self):
        total, overtime = calculate_worked_hours(
            time(8, 0),
            time(17, 0),
            Decimal("8.00"),
            60,
        )

        self.assertEqual(total, Decimal("8.00"))
        self.assertEqual(overtime, Decimal("0.00"))

    def test_rh_can_assign_schedule_to_employee(self):
        rh_user = self.User.objects.create_user(username="rh_assignment", password="secret123", is_staff=True)
        schedule = WorkSchedule.objects.create(name="Matutino")
        self.client.force_login(rh_user)

        response = self.client.post(
            "/rh/empleados/",
            {
                "first_name": "Ana",
                "last_name": "López",
                "role_type": "WORKER",
                "status": "ACTIVO",
                "schedule_id": schedule.id,
                "schedule_start_date": "2026-08-01",
            },
        )

        self.assertEqual(response.status_code, 302)
        employee = Employee.objects.get(first_name="Ana")
        assignment = EmployeeSchedule.objects.get(employee=employee)
        self.assertEqual(assignment.schedule, schedule)
        self.assertEqual(assignment.start_date.isoformat(), "2026-08-01")


class RoleRedirectTests(TestCase):
    def setUp(self):
        self.User = get_user_model()

    def test_superuser_redirects_to_admin_dashboard(self):
        admin_user = self.User.objects.create_user(username="admin_test", password="secret123", is_superuser=True, is_staff=True)
        Employee.objects.create(user=admin_user, employee_number="ADM-TEST", first_name="Admin", last_name="Test")

        response = self.client.post(
            "/rh/login/",
            {"username": "admin_test", "password": "secret123"},
            follow=False,
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/rh/admin-dashboard/")

    def test_rh_user_redirects_to_rh_dashboard(self):
        rh_user = self.User.objects.create_user(username="rh_test", password="secret123", is_staff=True)
        Employee.objects.create(user=rh_user, employee_number="RH-TEST", first_name="RH", last_name="Test", role_type=Employee.RoleType.RH)

        response = self.client.post(
            "/rh/login/",
            {"username": "rh_test", "password": "secret123"},
            follow=False,
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/rh/dashboard/")

    def test_worker_redirects_to_worker_dashboard(self):
        worker_user = self.User.objects.create_user(username="worker_test", password="secret123")
        Employee.objects.create(user=worker_user, employee_number="EMP-TEST", first_name="Juan", last_name="Test")

        response = self.client.post(
            "/rh/login/",
            {"username": "worker_test", "password": "secret123"},
            follow=False,
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/rh/mi-asistencia/")

    def test_worker_sees_permission_popovers_instead_of_rh_links(self):
        worker_user = self.User.objects.create_user(username="worker_nav", password="secret123")
        Employee.objects.create(user=worker_user, employee_number="EMP-NAV", first_name="Ana", last_name="Nav")
        self.client.force_login(worker_user)

        response = self.client.get("/rh/mi-asistencia/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No tienes permiso para acceder a esta sección.")
        self.assertContains(response, 'class="nav-link permission-tab"')
        self.assertNotContains(response, 'href="/rh/empleados/"')


class OvertimeAuthorizationTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        self.rh_user = self.User.objects.create_user(
            username="rh_authorizer",
            password="secret123",
            is_staff=True,
        )
        Employee.objects.create(
            user=self.rh_user,
            employee_number="RH-AUTH",
            first_name="RH",
            last_name="Authorizer",
            role_type=Employee.RoleType.RH,
        )
        worker_user = self.User.objects.create_user(
            username="worker_overtime",
            password="secret123",
        )
        worker = Employee.objects.create(
            user=worker_user,
            employee_number="EMP-OVERTIME",
            first_name="Worker",
            last_name="Overtime",
        )
        self.attendance = Attendance.objects.create(
            employee=worker,
            date=date(2026, 12, 7),
            check_in_time=time(8, 0),
            check_out_time=time(18, 0),
            total_hours=Decimal("9.00"),
            overtime_hours=Decimal("1.00"),
        )
        self.client.force_login(self.rh_user)

    def test_authorization_records_who_authorized_and_counts_in_weekly_report(self):
        response = self.client.get(
            "/rh/reportes/asistencias/",
            {"empleado": self.attendance.employee_id},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Autorización de horas extra")
        self.assertContains(response, "07/12/2026")
        self.assertContains(response, "1.00")
        self.assertContains(response, "Autorizar")
        self.assertEqual(
            response.context["weekly_summary"][0]["counted_hours"],
            Decimal("8.00"),
        )

        response = self.client.post(
            "/rh/reportes/asistencias/",
            {"attendance_id": self.attendance.id, "action": "authorize"},
        )
        self.assertEqual(response.status_code, 302)

        self.attendance.refresh_from_db()
        self.assertTrue(self.attendance.overtime_authorized)
        self.assertEqual(self.attendance.overtime_authorized_by, self.rh_user)
        self.assertIsNotNone(self.attendance.overtime_authorized_at)

        response = self.client.get(
            "/rh/reportes/asistencias/",
            {"empleado": self.attendance.employee_id},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["weekly_summary"][0]["counted_hours"],
            Decimal("9.00"),
        )
        self.assertContains(response, "Autorizada")
        self.assertContains(response, "Quitar autorización")
        self.assertContains(response, "rh_authorizer")

    def test_overtime_controls_are_restricted_to_rh_and_superusers(self):
        manager_user = self.User.objects.create_user(
            username="manager_overtime",
            password="secret123",
            is_staff=True,
        )
        Employee.objects.create(
            user=manager_user,
            employee_number="EMP-MANAGER-OVERTIME",
            first_name="Manager",
            last_name="Overtime",
            role_type=Employee.RoleType.MANAGER,
        )
        self.client.force_login(manager_user)

        response = self.client.get("/rh/reportes/asistencias/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["puede_autorizar_horas_extra"])
        self.assertNotContains(response, "Autorización de horas extra")

        response = self.client.post(
            "/rh/reportes/asistencias/",
            {"attendance_id": self.attendance.id, "action": "authorize"},
        )
        self.assertEqual(response.status_code, 403)
        self.attendance.refresh_from_db()
        self.assertFalse(self.attendance.overtime_authorized)

        superuser = self.User.objects.create_superuser(
            username="overtime_superuser",
            password="secret123",
        )
        self.client.force_login(superuser)
        response = self.client.get("/rh/reportes/asistencias/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["puede_autorizar_horas_extra"])
        self.assertContains(response, "Autorización de horas extra")


class AttendanceApiValidationTests(TestCase):
    def test_capture_requires_gps_and_employee_photo(self):
        serializer = AttendanceCaptureSerializer(data={"device_datetime": "2026-09-30T08:00:00-06:00"})

        self.assertFalse(serializer.is_valid())
        self.assertIn("latitude", serializer.errors)
        self.assertIn("longitude", serializer.errors)
        self.assertIn("employee_photo", serializer.errors)

    def test_rh_can_assign_schedule_from_api(self):
        user_model = get_user_model()
        rh_user = user_model.objects.create_user(username="rh_api", password="secret123", is_staff=True)
        worker_user = user_model.objects.create_user(username="worker_api", password="secret123")
        employee = Employee.objects.create(user=worker_user, employee_number="EMP-API", first_name="Eva", last_name="Api")
        schedule = WorkSchedule.objects.create(name="API schedule")
        client = APIClient()
        client.force_authenticate(rh_user)

        response = client.post(
            "/api/rh/asignaciones-horario/",
            {"employee_id": employee.id, "schedule_id": schedule.id, "start_date": "2026-09-30", "active": True},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(EmployeeSchedule.objects.get(employee=employee).schedule, schedule)
