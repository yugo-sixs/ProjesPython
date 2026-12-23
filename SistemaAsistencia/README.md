# Sistema de control de asistencia

Proyecto para una app móvil de asistencia con:

- Django + Django REST Framework
- MySQL
- JWT para la app móvil
- Panel web RH con autenticación de Django
- Reporte semanal con autorización de horas extra por perfiles RH, Jefe o Supervisor
- Flutter como cliente móvil

## Estructura

```text
backend/            API REST y reglas de negocio Django
frontend/web/       Plantillas del panel RH
frontend/mobile/    Cliente Flutter para Android e iOS
docs/               SQL y documentación técnica
```

## Backend

1. Crear entorno virtual e instalar dependencias:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

2. Configurar variables:

```bash
copy .env.example .env
```

3. Levantar MySQL con Docker o WAMP. Si usas WAMP, revisa que `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD` y `MYSQL_DATABASE` coincidan con tu instalación.

4. Crear tablas y usuario administrador:

```bash
python manage.py migrate
python manage.py createsuperuser
```

5. Ejecutar servidor:

```bash
python manage.py runserver 0.0.0.0:8000
```

Para correr pruebas sin permisos de crear bases temporales en MySQL:

```bash
set DJANGO_TEST_SQLITE=1
python manage.py test attendance
```

6. Entrar al panel:

```text
http://127.0.0.1:8000/
http://127.0.0.1:8000/rh/login/
http://127.0.0.1:8000/admin/
```

7. Generar faltas de un día sin registro:

```bash
python manage.py generate_absences --date 2026-07-09
```

### Producción con Gunicorn y WhiteNoise

Gunicorn se ejecuta en Linux (o dentro de un contenedor); en Windows usa `runserver` para desarrollo. En producción, configura estas variables en el entorno del proveedor, no subas el archivo `.env`:

```text
DJANGO_SECRET_KEY=<clave aleatoria segura>
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=asistencia.example.com
DJANGO_CSRF_TRUSTED_ORIGINS=https://asistencia.example.com
DJANGO_SECURE_COOKIES=1
MYSQL_DATABASE=...
MYSQL_USER=...
MYSQL_PASSWORD=...
MYSQL_HOST=...
MYSQL_PORT=3306
PORT=8000
WEB_CONCURRENCY=3
```

Genera una clave con `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`. `DJANGO_ALLOWED_HOSTS` acepta dominios separados por comas; `DJANGO_CSRF_TRUSTED_ORIGINS` acepta orígenes completos con `https://`.

Desde `backend/`, instala dependencias y prepara la base de datos y los estáticos:

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-3}
```

WhiteNoise sirve archivos estáticos desde `STATIC_ROOT`; no sirve las imágenes subidas por usuarios (`MEDIA_ROOT`), que en producción requieren almacenamiento o un servidor de medios aparte. Usa HTTPS para que las cookies seguras funcionen.

## Credenciales demo

Para crear los usuarios demo en desarrollo local:

```bash
python manage.py create_demo_users
```

| Perfil        | Usuario | Contraseña    |
|---------------|---------|---------------|
| Administrador | `admin` | `admin123456` |
| RH            | `rh`    | `rh123456`    |

Estas credenciales son solo para desarrollo local. Cámbialas antes de usar el sistema en producción.

## Endpoints principales

Autenticación:

```text
POST /api/auth/login/
POST /api/auth/refresh/
```

App móvil:

```text
GET  /api/mobile/me/
POST /api/mobile/asistencia/entrada/
POST /api/mobile/asistencia/salida/
GET  /api/mobile/asistencias/
```

Recursos Humanos:

```text
GET/POST      /api/rh/empleados/
GET/PUT/DEL   /api/rh/empleados/{id}/
GET/POST      /api/rh/horarios/
GET/PUT/DEL   /api/rh/horarios/{id}/
GET/POST      /api/rh/asignaciones-horario/
GET/PUT/DEL   /api/rh/asignaciones-horario/{id}/
GET           /api/rh/asistencias/
POST          /api/rh/asistencias/{id}/justify/
GET           /api/rh/reportes/resumen/
```

## Payload móvil para entrada/salida

Debe enviarse como `multipart/form-data`:

```text
device_datetime=2026-07-09T08:05:00-06:00
latitude=19.432608
longitude=-99.133209
gps_accuracy=8.5
employee_photo=<archivo>
environment_photo=<archivo>
device_id=<identificador del teléfono>
```

## Notas de integridad

- El `.venv`, `.env`, `__pycache__`, `*.pyc`, `media/` y builds de Flutter no deben versionarse.
- El comando `create_demo_users` es solo para desarrollo local porque crea contraseñas conocidas.
- La app Flutter está en `frontend/mobile/`. Si las carpetas `android/` e `ios/` no existieran, ejecuta `flutter create .` desde esa carpeta.
