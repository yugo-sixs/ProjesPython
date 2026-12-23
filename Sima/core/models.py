from django.db import models

# Create your models here.
# core/models.py
from datetime import date
from dateutil.relativedelta import relativedelta
from django.db import models
from django.utils import timezone


class EmpresaContratista(models.Model):
    razon_social = models.CharField(max_length=200, unique=True, verbose_name="Empresa o Proveedor")
    rfc = models.CharField(max_length=13, blank=True, verbose_name="RFC")
    contacto_responsable = models.CharField(max_length=150, blank=True, verbose_name="Contacto")
    telefono = models.CharField(max_length=20, blank=True, verbose_name="Teléfono")
    activa = models.BooleanField(default=True)
    fecha_registro = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'empresas_contratistas'
        ordering = ['razon_social']

    def __str__(self):
        return self.razon_social


class Contratista(models.Model):
    empresa = models.ForeignKey(
        EmpresaContratista,
        on_delete=models.PROTECT,
        related_name='trabajadores',
        verbose_name="Empresa a la que pertenece"
    )
    nombre_completo = models.CharField(max_length=200, verbose_name="Nombre completo")
    numero_seguro_social = models.CharField(
        max_length=15,
        unique=True,
        verbose_name="Número de Seguro Social (NSS)"
    )
    puesto_especialidad = models.CharField(
        max_length=120,
        blank=True,
        verbose_name="Especialidad / Oficio"
    )
    foto = models.ImageField(
        upload_to='contratistas/fotos/',
        blank=True,
        null=True,
        verbose_name="Fotografía del trabajador"
    )

    # Control de acceso a planta (se actualiza al aprobar el curso de seguridad SIMA)
    fecha_ultimo_curso_induccion = models.DateField(
        blank=True,
        null=True,
        verbose_name="Fecha último curso SIMA"
    )
    fecha_vencimiento_credencial = models.DateField(
        blank=True,
        null=True,
        db_index=True,
        verbose_name="Vigencia de credencial (6 meses)"
    )

    # Trazabilidad con el usuario de SQLite que lo dio de alta
    registrado_por_usuario_id = models.IntegerField(db_index=True)
    activo = models.BooleanField(default=True)
    fecha_registro = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'contratistas'
        ordering = ['nombre_completo']

    def __str__(self):
        return f"{self.nombre_completo} ({self.empresa.razon_social})"

    @property
    def total_cursos_sima(self):
        """Cuenta cuántos cursos impartidos por SIMA ha tomado este contratista."""
        return self.cursos_tomados.count()

    @property
    def dias_restantes_credencial(self):
        """Calcula los días faltantes para que venza su acceso a planta."""
        if not self.fecha_vencimiento_credencial:
            return None
        return (self.fecha_vencimiento_credencial - timezone.localdate()).days

    @property
    def estatus_acceso_planta(self):
        """Retorna el estado de la credencial para alertas visuales."""
        dias = self.dias_restantes_credencial
        if dias is None:
            return "SIN CURSO"
        if dias < 0:
            return "VENCIDA"
        if dias <= 15:
            return "POR VENCER"
        return "VIGENTE"


class CursoSima(models.Model):
    nombre = models.CharField(max_length=200, unique=True, verbose_name="Nombre del curso SIMA")
    descripcion = models.TextField(blank=True)
    es_induccion_acceso = models.BooleanField(
        default=True,
        verbose_name="Otorga credencial de acceso por 6 meses"
    )
    meses_vigencia = models.PositiveSmallIntegerField(
        default=6,
        verbose_name="Meses de vigencia"
    )

    class Meta:
        db_table = 'catalogo_cursos_sima'

    def __str__(self):
        return self.nombre


class HistorialCursoContratista(models.Model):
    contratista = models.ForeignKey(
        Contratista,
        on_delete=models.CASCADE,
        related_name='cursos_tomados'
    )
    curso = models.ForeignKey(
        CursoSima,
        on_delete=models.PROTECT,
        related_name='asistencias'
    )
    fecha_imparticion = models.DateField(default=date.today, verbose_name="Fecha en que tomó el curso")
    fecha_vencimiento = models.DateField(blank=True, editable=False, verbose_name="Vence el")
    calificacion = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)
    instructor = models.CharField(max_length=150, blank=True)
    registrado_por_usuario_id = models.IntegerField()

    class Meta:
        db_table = 'historial_cursos_contratista'
        ordering = ['-fecha_imparticion']

    def save(self, *args, **kwargs):
        # Calcula automáticamente +6 meses (o los meses configurados en el curso)
        self.fecha_vencimiento = self.fecha_imparticion + relativedelta(months=self.curso.meses_vigencia)
        super().save(*args, **kwargs)

        # Si el curso otorga acceso a planta, actualiza la vigencia en la ficha del contratista
        if self.curso.es_induccion_acceso:
            if (
                not self.contratista.fecha_vencimiento_credencial
                or self.fecha_vencimiento > self.contratista.fecha_vencimiento_credencial
            ):
                self.contratista.fecha_ultimo_curso_induccion = self.fecha_imparticion
                self.contratista.fecha_vencimiento_credencial = self.fecha_vencimiento
                self.contratista.save(
                    update_fields=['fecha_ultimo_curso_induccion', 'fecha_vencimiento_credencial']
                )

    def __str__(self):
        return f"{self.contratista.nombre_completo} - {self.curso.nombre} ({self.fecha_imparticion})"


class CertificacionDC3(models.Model):
    ESPECIALIDADES = [
        ('ALTURAS', 'DC-3 Trabajos en Alturas (NOM-009)'),
        ('CONFINADOS', 'DC-3 Espacios Confinados (NOM-033)'),
        ('ELECTRICO', 'DC-3 Riesgos Eléctricos / LOTO (NOM-029)'),
        ('CORTE_SOLDADURA', 'DC-3 Corte y Soldadura (NOM-027)'),
        ('QUIMICOS', 'DC-3 Manejo de Sustancias Químicas (NOM-005)'),
        ('MONTACARGAS', 'DC-3 Operación de Montacargas / Maquinaria'),
        ('OTRA', 'Otra Certificación Especializada'),
    ]

    contratista = models.ForeignKey(
        Contratista,
        on_delete=models.CASCADE,
        related_name='certificaciones_dc3'
    )
    especialidad = models.CharField(
        max_length=30,
        choices=ESPECIALIDADES,
        verbose_name="Tipo de Certificación DC-3"
    )
    descripcion_especifica = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Detalle o nombre exacto del DC-3"
    )
    folio_dc3 = models.CharField(max_length=80, blank=True, verbose_name="Folio / Registro STPS")
    fecha_emision = models.DateField(verbose_name="Fecha de expedición")
    fecha_vencimiento = models.DateField(blank=True, null=True, verbose_name="Fecha de vencimiento (si aplica)")
    documento_imagen = models.FileField(
        upload_to='contratistas/dc3/',
        verbose_name="Imagen o PDF del documento DC-3"
    )
    registrado_por_usuario_id = models.IntegerField()
    fecha_subida = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'certificaciones_dc3'
        ordering = ['-fecha_emision']

    def __str__(self):
        return f"{self.get_especialidad_display()} - {self.contratista.nombre_completo}"