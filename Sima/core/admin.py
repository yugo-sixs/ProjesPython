from django.contrib import admin

# Register your models here.
# core/admin.py
from django.contrib import admin
from django.utils.html import format_html
from .models import (
    EmpresaContratista,
    Contratista,
    CursoSima,
    HistorialCursoContratista,
    CertificacionDC3,
)


class MultiDBModelAdmin(admin.ModelAdmin):
    """Base administrativa para modelos enrutados a la base secundaria 'mysql_data'."""
    using = 'mysql_data'

    def save_model(self, request, obj, form, change):
        if hasattr(obj, 'registrado_por_usuario_id') and not obj.registrado_por_usuario_id:
            obj.registrado_por_usuario_id = request.user.id
        obj.save(using=self.using)

    def delete_model(self, request, obj):
        obj.delete(using=self.using)

    def get_queryset(self, request):
        return super().get_queryset(request).using(self.using)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        return super().formfield_for_foreignkey(db_field, request, using=self.using, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        return super().formfield_for_manytomany(db_field, request, using=self.using, **kwargs)


class MultiDBTabularInline(admin.TabularInline):
    """Base para formularios en línea (inlines) que leen y guardan en 'mysql_data'."""
    using = 'mysql_data'

    def get_queryset(self, request):
        return super().get_queryset(request).using(self.using)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        return super().formfield_for_foreignkey(db_field, request, using=self.using, **kwargs)


class HistorialCursoInline(MultiDBTabularInline):
    model = HistorialCursoContratista
    extra = 1
    fields = ('curso', 'fecha_imparticion', 'fecha_vencimiento', 'calificacion', 'instructor')
    readonly_fields = ('fecha_vencimiento',)


class CertificacionDC3Inline(MultiDBTabularInline):
    model = CertificacionDC3
    extra = 1
    fields = (
        'especialidad',
        'descripcion_especifica',
        'folio_dc3',
        'fecha_emision',
        'fecha_vencimiento',
        'documento_imagen',
        'ver_documento',
    )
    readonly_fields = ('ver_documento',)

    @admin.display(description="Archivo")
    def ver_documento(self, obj):
        if obj.documento_imagen:
            return format_html('<a href="{}" target="_blank">Ver DC-3</a>', obj.documento_imagen.url)
        return "Sin archivo"


@admin.register(EmpresaContratista)
class EmpresaContratistaAdmin(MultiDBModelAdmin):
    list_display = ('razon_social', 'rfc', 'contacto_responsable', 'telefono', 'activa')
    list_filter = ('activa',)
    search_fields = ('razon_social', 'rfc', 'contacto_responsable')


@admin.register(CursoSima)
class CursoSimaAdmin(MultiDBModelAdmin):
    list_display = ('nombre', 'es_induccion_acceso', 'meses_vigencia')
    list_filter = ('es_induccion_acceso',)
    search_fields = ('nombre',)


@admin.register(Contratista)
class ContratistaAdmin(MultiDBModelAdmin):
    list_display = (
        'vista_previa_foto',
        'nombre_completo',
        'numero_seguro_social',
        'empresa',
        'semaforo_vigencia',
        'fecha_vencimiento_credencial',
        'conteo_cursos_sima',
        'activo',
    )
    list_display_links = ('vista_previa_foto', 'nombre_completo')
    list_filter = ('activo', 'empresa', 'fecha_vencimiento_credencial')
    search_fields = ('nombre_completo', 'numero_seguro_social', 'empresa__razon_social', 'puesto_especialidad')
    readonly_fields = (
        'vista_previa_foto_grande',
        'fecha_ultimo_curso_induccion',
        'fecha_vencimiento_credencial',
        'semaforo_vigencia',
        'conteo_cursos_sima',
        'registrado_por_usuario_id',
        'fecha_registro',
    )
    inlines = [HistorialCursoInline, CertificacionDC3Inline]

    fieldsets = (
        ('Datos del Trabajador Contratista', {
            'fields': (
                ('nombre_completo', 'numero_seguro_social'),
                ('empresa', 'puesto_especialidad'),
                ('foto', 'vista_previa_foto_grande'),
                'activo',
            )
        }),
        ('Control de Acceso a Planta (Vigencia 6 Meses)', {
            'fields': (
                ('semaforo_vigencia', 'conteo_cursos_sima'),
                ('fecha_ultimo_curso_induccion', 'fecha_vencimiento_credencial'),
            )
        }),
        ('Auditoría', {
            'classes': ('collapse',),
            'fields': ('registrado_por_usuario_id', 'fecha_registro'),
        }),
    )

    def save_formset(self, request, form, formset, change):
        """Asigna el ID del usuario de SQLite en los cursos y DC-3 agregados dentro de la ficha."""
        instances = formset.save(commit=False)
        for obj in formset.deleted_objects:
            obj.delete(using=self.using)
        for instance in instances:
            if hasattr(instance, 'registrado_por_usuario_id') and not instance.registrado_por_usuario_id:
                instance.registrado_por_usuario_id = request.user.id
            instance.save(using=self.using)
        formset.save_m2m()

    @admin.display(description="Foto")
    def vista_previa_foto(self, obj):
        if obj.foto:
            return format_html(
                '<img src="{}" style="width:42px; height:42px; object-fit:cover; border-radius:50%;" />',
                obj.foto.url
            )
        return "Sin foto"

    @admin.display(description="Vista previa actual")
    def vista_previa_foto_grande(self, obj):
        if obj.foto:
            return format_html(
                '<img src="{}" style="max-width:160px; max-height:160px; border-radius:8px; border:1px solid #ccc;" />',
                obj.foto.url
            )
        return "Aún no se ha cargado fotografía"

    @admin.display(description="Estatus Planta")
    def semaforo_vigencia(self, obj):
        estatus = obj.estatus_acceso_planta
        dias = obj.dias_restantes_credencial
        colores = {
            'VIGENTE': ('#15803d', '#dcfce7', f'VIGENTE ({dias} días)'),
            'POR VENCER': ('#b45309', '#fef3c7', f'POR VENCER ({dias} días)'),
            'VENCIDA': ('#b91c1c', '#fee2e2', f'VENCIDA (hace {abs(dias)} días)'),
            'SIN CURSO': ('#4b5563', '#f3f4f6', 'SIN CURSO SIMA'),
        }
        texto_color, fondo_color, etiqueta = colores.get(estatus, ('#374151', '#f3f4f6', estatus))
        return format_html(
            '<span style="background:{}; color:{}; padding:3px 8px; border-radius:12px; font-weight:bold; font-size:11px;">{}</span>',
            fondo_color, texto_color, etiqueta
        )

    @admin.display(description="Cursos SIMA")
    def conteo_cursos_sima(self, obj):
        return f"{obj.total_cursos_sima} curso(s)"


@admin.register(HistorialCursoContratista)
class HistorialCursoContratistaAdmin(MultiDBModelAdmin):
    list_display = ('contratista', 'curso', 'fecha_imparticion', 'fecha_vencimiento', 'calificacion', 'instructor')
    list_filter = ('curso', 'fecha_imparticion', 'fecha_vencimiento')
    search_fields = ('contratista__nombre_completo', 'contratista__numero_seguro_social', 'instructor')
    readonly_fields = ('fecha_vencimiento', 'registrado_por_usuario_id')


@admin.register(CertificacionDC3)
class CertificacionDC3Admin(MultiDBModelAdmin):
    list_display = ('contratista', 'especialidad', 'folio_dc3', 'fecha_emision', 'fecha_vencimiento', 'enlace_documento')
    list_filter = ('especialidad', 'fecha_emision')
    search_fields = ('contratista__nombre_completo', 'contratista__numero_seguro_social', 'folio_dc3')
    readonly_fields = ('registrado_por_usuario_id', 'fecha_subida')

    @admin.display(description="Evidencia DC-3")
    def enlace_documento(self, obj):
        if obj.documento_imagen:
            return format_html('<a href="{}" target="_blank">Abrir documento</a>', obj.documento_imagen.url)
        return "Sin documento"