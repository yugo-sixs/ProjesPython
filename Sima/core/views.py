from datetime import date, timedelta
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.shortcuts import redirect, render
from .models import Contratista, HistorialCursoContratista


def registro_usuario(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            usuario = form.save()
            login(request, usuario)
            return redirect('inicio')
    else:
        form = UserCreationForm()

    return render(request, 'registration/registro.html', {'form': form})


@login_required
def tablero_contratistas(request):
    hoy = date.today()
    limite_alerta = hoy + timedelta(days=15)

    contratistas = Contratista.objects.select_related('empresa').prefetch_related(
        'cursos_tomados', 'certificaciones_dc3'
    ).filter(activo=True)

    # Credenciales próximas a vencer (en los siguientes 15 días)
    por_vencer = HistorialCursoContratista.objects.select_related(
        'contratista', 'contratista__empresa', 'curso'
    ).filter(
        fecha_vencimiento__range=[hoy, limite_alerta]
    )

    return render(request, 'core/tablero.html', {
        'contratistas': contratistas,
        'por_vencer': por_vencer,
        'hoy': hoy,
    })