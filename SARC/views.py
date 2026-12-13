from django.shortcuts import render, redirect, get_object_or_404
from datetime import datetime, timedelta, date
from django.utils import timezone
from .models import Reserva, Sala, Computador, Usuario, DiaBloqueado, Notificacao, Projeto, SalaGenérica, ReservaSalaGenérica
from .forms import UsuarioForm, LoginForm, ReservaForm, ProfessorReservaForm, SalaCreateForm, ComputadorCreateForm, DiaBloqueadoForm, ProjetoForm, AnotacaoProjetoForm, ArquivoProjetoForm, SalaGenéricaForm, ReservaSalaGenéricaForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, HttpResponseBadRequest
from django.views.decorators.http import require_POST
from django.contrib.auth import login as auth_login
from django.db import models
from django.db.models import Count, Sum


# helper: atualiza automaticamente reservas pendentes para 'ausente' após 24h do horário agendado
def _auto_mark_absent():
    now = timezone.now()
    cutoff = now - timedelta(hours=24)
    pendentes = Reserva.objects.filter(presenca='pendente')
    for r in pendentes:
        try:
            scheduled = datetime.combine(r.data, r.horario)
            if timezone.is_naive(scheduled):
                scheduled = timezone.make_aware(scheduled, timezone.get_current_timezone())
        except Exception:
            continue
        if scheduled < cutoff:
            r.presenca = 'ausente'
            r.save(update_fields=['presenca'])

def cadastro(request):
    if request.method == 'POST':
        form = UsuarioForm(request.POST)
        if form.is_valid():
            form.save()
            return render(request, "SARC/cadastro.html", {'form': form, 'success': True})
    else:
        form = UsuarioForm()
    return render(request, "SARC/cadastro.html", {'form': form})


def login(request):
    erro = None
    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            usuario = form.user

            # LOGIN REAL DO DJANGO
            auth_login(request, usuario)

            # redireciona conforme tipo
            if usuario.tipo_usuario == 'bolsista':
                return redirect('dashboard_bolsista')

            return redirect('reservas')
        else:
            erro = "Matrícula ou senha inválidos."
    else:
        form = LoginForm()

    return render(request, "SARC/login.html", {'form': form, 'erro': erro})

# Create your views here.

def index(request):
    return render(request,"SARC/index.html")


@login_required
def projetos(request):
    projetos_usuario = Projeto.objects.filter(participantes=request.user).prefetch_related('participantes').distinct()
    return render(request, 'SARC/projetos.html', {'projetos': projetos_usuario})


@login_required
def novo_projeto(request):
    if request.method == 'POST':
        form = ProjetoForm(request.POST, usuario=request.user)
        if form.is_valid():
            projeto = form.save(commit=False)
            projeto.criado_por = request.user
            projeto.save()
            projeto.participantes.set(list(form.cleaned_data['participantes']) + [request.user])
            messages.success(request, f'Projeto #{projeto.id_projeto} criado com sucesso.')
            return redirect('detalhe_projeto', id_projeto=projeto.id_projeto)
    else:
        form = ProjetoForm(usuario=request.user, initial={'participantes': [request.user.pk]})
    return render(request, 'SARC/novo_projeto.html', {'form': form})


@login_required
def detalhe_projeto(request, id_projeto):
    projeto = get_object_or_404(
        Projeto.objects.prefetch_related('participantes', 'anotacoes__autor', 'arquivos__enviado_por'),
        id_projeto=id_projeto,
    )
    if not projeto.participantes.filter(pk=request.user.pk).exists():
        messages.error(request, 'Você não tem permissão para acessar este projeto.')
        return redirect('projetos')

    anotacao_form = AnotacaoProjetoForm()
    arquivo_form = ArquivoProjetoForm()
    if request.method == 'POST':
        acao = request.POST.get('acao')
        if acao == 'anotar':
            anotacao_form = AnotacaoProjetoForm(request.POST)
            if anotacao_form.is_valid():
                anotacao = anotacao_form.save(commit=False)
                anotacao.projeto = projeto
                anotacao.autor = request.user
                anotacao.save()
                messages.success(request, 'Anotação adicionada ao projeto.')
                return redirect('detalhe_projeto', id_projeto=projeto.id_projeto)
        elif acao == 'enviar_arquivo':
            arquivo_form = ArquivoProjetoForm(request.POST, request.FILES)
            if arquivo_form.is_valid():
                arquivo = arquivo_form.save(commit=False)
                arquivo.projeto = projeto
                arquivo.enviado_por = request.user
                arquivo.save()
                messages.success(request, 'Arquivo armazenado no projeto.')
                return redirect('detalhe_projeto', id_projeto=projeto.id_projeto)
        else:
            return HttpResponseBadRequest('Ação de projeto inválida.')

    return render(request, 'SARC/detalhe_projeto.html', {
        'projeto': projeto,
        'anotacao_form': anotacao_form,
        'arquivo_form': arquivo_form,
    })

@login_required
def reserva(request):
    # atualiza ausências antes de listar
    _auto_mark_absent()

    usuario = request.user
    if not request.user.is_authenticated:
        return redirect('login')

    try:
       usuario = request.user
    except Usuario.DoesNotExist:
        return redirect('login')

    # bolsista e professor veem salas genéricas + suas próprias reservas
    # aluno vê apenas suas próprias reservas de laboratório
    if usuario.tipo_usuario == 'bolsista':
        # Bolsista vê todas as reservas de laboratório
        reservas_laboratorio = Reserva.objects.all().order_by('-data', '-horario')
        # e todas as reservas de salas genéricas
        reservas_genericas = ReservaSalaGenérica.objects.select_related('professor', 'sala').order_by('-data', '-horario')
    elif usuario.tipo_usuario == 'professor':
        # Professor vê suas próprias reservas de laboratório
        reservas_laboratorio = Reserva.objects.filter(usuario=usuario).order_by('-data', '-horario')
        # e todas as reservas de salas genéricas (para gerenciar suas reservas)
        reservas_genericas = ReservaSalaGenérica.objects.filter(professor=usuario).select_related('sala').order_by('-data', '-horario')
    else:
        # Aluno vê apenas suas próprias reservas de laboratório
        reservas_laboratorio = Reserva.objects.filter(usuario=usuario).order_by('-data', '-horario')
        reservas_genericas = ReservaSalaGenérica.objects.none()

    # Filtro por tipo de sala (apenas para professor e bolsista)
    tipo_filtro = request.GET.get('tipo_sala', '')
    if tipo_filtro and usuario.tipo_usuario in ['professor', 'bolsista']:
        if tipo_filtro == 'laboratorio':
            reservas_genericas = reservas_genericas.none()
        elif tipo_filtro == 'generica':
            reservas_laboratorio = reservas_laboratorio.none()

    context = {
        'reservas': reservas_laboratorio,
        'reservas_genericas': reservas_genericas,
        'usuario': usuario,
        'tipo_filtro': tipo_filtro,
        'tipo_usuario': usuario.tipo_usuario,
        'total_reservas': reservas_laboratorio.count() + reservas_genericas.count(),
    }
    return render(request, "SARC/reservas.html", context)

@login_required
def salas(request):
    today = date.today()

    salas = Sala.objects.filter(tipo='laboratorio_informatica').order_by('nome')
    reservas = Reserva.objects.filter(data=today)

    total_computadores = 0
    total_vagas = 0

    for sala in salas:
        total_computadores += sala.computador_set.count()
        total_vagas += sala.capacidade or 0

    context = {
        'salas': salas,
        'reservas': reservas,
        'total_computadores': total_computadores,
        'total_vagas': total_vagas,
        'tipo_usuario': request.user.tipo_usuario,
    }

    return render(request, "SARC/salas.html", context)


@login_required
def salas_genericas(request):
    """Lista apenas salas de aula e outros espaços para professores."""
    salas = Sala.objects.filter(tipo__in=['sala_aula', 'outro']).order_by('nome')

    hoje = date.today()
    salas_com_reservas_hoje = Reserva.objects.filter(
        sala__in=salas,
        data=hoje
    ).values_list('sala_id', flat=True).distinct()

    for sala in salas:
        sala.reservas_hoje = Reserva.objects.filter(sala=sala, data=hoje).count()
        sala.status_hoje = 'ocupada' if sala.id_sala in salas_com_reservas_hoje else 'disponível'

    context = {
        'salas': salas,
        'total_salas': salas.count(),
        'salas_ocupadas_hoje': len(salas_com_reservas_hoje),
        'tipo_usuario': request.user.tipo_usuario,
    }
    return render(request, 'SARC/salas_genericas.html', context)


@login_required
def gerenciar_salas_genericas(request):
    """Bolsista gerencia todas as salas em uma única página."""
    usuario = request.user

    if usuario.tipo_usuario != 'bolsista':
        messages.error(request, 'Apenas bolsistas podem acessar esta página.')
        return redirect('salas')

    salas = Sala.objects.all().order_by('nome')
    for sala in salas:
        sala.total_reservas = Reserva.objects.filter(sala=sala).count()

    total_salas = salas.count()
    total_reservas = Reserva.objects.count()
    reservas_hoje = Reserva.objects.filter(data=date.today()).count()

    if request.method == 'POST':
        form = SalaCreateForm(request.POST)
        if form.is_valid():
            sala = form.save(commit=False)
            sala.save()
            messages.success(request, f'Sala "{sala.nome}" criada com sucesso!')
            return redirect('gerenciar_salas_genericas')
    else:
        form = SalaCreateForm()

    context = {
        'form': form,
        'salas': salas,
        'total_salas': total_salas,
        'salas_ativas': total_salas,
        'total_reservas': total_reservas,
        'reservas_hoje': reservas_hoje,
    }
    return render(request, 'SARC/gerenciar_salas_genericas.html', context)


@login_required
def reservar_sala(request, id_sala=None):
    sala = None
    if id_sala is not None:
        sala = get_object_or_404(Sala, id_sala=id_sala)
    else:
        salas = Sala.objects.all()
        if salas.exists():
            sala = salas.first()
        else:
            messages.error(request, 'Nenhuma sala cadastrada no sistema.')
            return redirect('salas')

    usuario = request.user
    if not request.user.is_authenticated:
        messages.error(request, 'Você precisa fazer login para reservar.')
        return redirect('login')
    try:
        usuario = request.user
    except Usuario.DoesNotExist:
        messages.error(request, 'Sessão expirada. Faça login novamente.')
        return redirect('login')

    tipo_usuario = usuario.tipo_usuario
    data_previa = request.GET.get('data')

    if request.method == 'POST':
        print("DEBUG - Dados do POST:", request.POST)
        data = request.POST.copy()  # mutável

        # Professores não escolhem computador nem precisam preencher motivo:
        if tipo_usuario == 'professor':
            # garantir motivo mínimo para o form
            if not data.get('motivo'):
                data['motivo'] = 'Reserva de sala (Professor)'
            # garantir computador vazio
            data['computador'] = ''

        # Bolsista pode bloquear sala: checkbox name="bloquear"
        if tipo_usuario == 'bolsista' and data.get('bloquear') == 'on':
            # marca como bloqueio caso não haja motivo
            if not data.get('motivo'):
                data['motivo'] = 'Bloqueio de sala (Bolsista)'
            data['computador'] = ''  # bloqueio sem computador

        form = ReservaForm(data, sala=sala)

        if form.is_valid():
            reserva = form.save(commit=False)
            reserva.usuario = usuario

            # assegurar sala se vier pela URL
            if not reserva.sala and sala:
                reserva.sala = sala

            # forçar comportamento: professores/bolsistas sem computador
            if tipo_usuario in ['professor', 'bolsista']:
                reserva.computador = None

            print(f"DEBUG - Salvando reserva:")
            print(f"  Usuário: {reserva.usuario.nome}")
            print(f"  Data: {reserva.data}")
            print(f"  Horário: {reserva.horario}")
            print(f"  Sala: {reserva.sala.nome if reserva.sala else 'None'}")
            print(f"  Computador: {reserva.computador.numero if reserva.computador else 'None'}")
            print(f"  Motivo: {reserva.motivo}")

            try:
                reserva.save()
                messages.success(request, f'Reserva realizada com sucesso!')
                return redirect('reservas')
            except Exception as e:
                messages.error(request, f'Erro ao salvar reserva: {str(e)}')
        else:
            print("DEBUG - Erros do formulário:", form.errors)
            messages.error(request, 'Erro no formulário. Verifique os dados.')
    else:
        initial = {'sala': sala}
        if data_previa:
            from datetime import datetime
            try:
                initial['data'] = datetime.strptime(data_previa, '%Y-%m-%d').date()
            except ValueError:
                try:
                    initial['data'] = datetime.strptime(data_previa, '%d/%m/%Y').date()
                except ValueError:
                    initial['data'] = data_previa
        form = ReservaForm(initial=initial, sala=sala)

    salas = Sala.objects.all().prefetch_related('computador_set')
    computadores = Computador.objects.all()
    if sala:
        computadores = computadores.filter(sala=sala)

    context = {
        'sala': sala,
        'salas': salas,
        'computadores': computadores,
        'form': form,
        'tipo_usuario': tipo_usuario,  # necessário no template
    }
    return render(request, "SARC/reservar_sala.html", context)

@login_required
def editar_reserva(request, id_reserva):
    reserva = get_object_or_404(Reserva, id_reserva=id_reserva)

    # bloquear acesso se usuário não logado (usa sua sessão)
    usuario = request.user
    if not request.user.is_authenticated or reserva.usuario != request.user:
        return redirect('login')

    if request.method == 'POST':
        form = ReservaForm(request.POST, instance=reserva, sala=reserva.sala)
        if form.is_valid():
            form.save()
            return redirect('reservas')
    else:
        form = ReservaForm(instance=reserva, sala=reserva.sala)

    computadores = Computador.objects.filter(sala=reserva.sala)
    context = {
        'reserva': reserva,
        'computadores': computadores,
        'form': form,
    }
    return render(request, "SARC/editar_reserva.html", context)

@login_required
def cancelar_reserva(request, id_reserva):
    reserva = get_object_or_404(Reserva, id_reserva=id_reserva)

    # bloquear acesso se usuário não logado (usa sua sessão)
    usuario = request.user
    if not usuario.is_authenticated or reserva.usuario != usuario:
        return redirect('login')

    if request.method == 'POST':
        reserva.delete()
        return redirect('reservas')

    context = {
        'reserva': reserva,
    }
    return render(request, "SARC/cancelar_reserva.html", context)

@login_required
def dashboard_bolsista(request):
    usuario = request.user

    # Verificar se é bolsista
    if usuario.tipo_usuario != 'bolsista':
        return redirect('reservas')

    hoje = date.today()

    # =========================
    # BASE DAS RESERVAS (FILTRO)
    # =========================
    reservas_qs = Reserva.objects.select_related('sala', 'usuario')

    # ===== FILTROS VIA GET =====
    data_filtro = request.GET.get('data')
    sala_filtro = request.GET.get('sala')
    status_filtro = request.GET.get('status')

    if data_filtro:
        reservas_qs = reservas_qs.filter(data=data_filtro)

    if sala_filtro:
        reservas_qs = reservas_qs.filter(sala_id=sala_filtro)

    if status_filtro:
        reservas_qs = reservas_qs.filter(presenca=status_filtro)

    # =========================
    # RESERVAS RECENTES (TOP 10)
    # =========================
    reservas = reservas_qs.order_by('-data', '-horario')[:10]

    # =========================
    # ESTATÍSTICAS (GERAIS)
    # =========================
    total_reservas = Reserva.objects.count()
    reservas_hoje = Reserva.objects.filter(data=hoje).count()

    # Salas ocupadas hoje
    salas_ocupadas = Reserva.objects.filter(data=hoje)\
        .values('sala').distinct().count()

    # Salas bloqueadas (regra atual sua)
    salas_bloqueadas = Reserva.objects.filter(
        data=hoje,
        usuario__tipo_usuario='bolsista',
        motivo__icontains='bloqueio'
    ).count()

    # =========================
    # STATUS DAS SALAS (HOJE)
    # =========================
    salas = Sala.objects.all()
    for sala in salas:
        if Reserva.objects.filter(sala=sala, data=hoje).exists():
            sala.status = 'ocupada'
        else:
            sala.status = 'disponivel'

    # =========================
    # CONTEXT
    # =========================
    context = {
        'total_reservas': total_reservas,
        'reservas_hoje': reservas_hoje,
        'salas_ocupadas': salas_ocupadas,
        'salas_bloqueadas': salas_bloqueadas,
        'reservas': reservas,
        'salas': salas,
        'hoje': hoje,
    }

    return render(request, "SARC/dashboard_bolsista.html", context)

@login_required
def marcar_presenca(request, id_reserva):
    if request.method != 'POST':
        return redirect('reservas')

    usuario = request.user
    if not request.user.is_authenticated:
        messages.error(request, 'Faça login para registrar presença.')
        return redirect('login')

    usuario = request.user
    reserva = get_object_or_404(Reserva, id_reserva=id_reserva)

    # autorização: bolsista pode marcar qualquer; usuário normal só marcar suas reservas
    if usuario.tipo_usuario != 'bolsista' and reserva.usuario != usuario:

        messages.error(request, 'Você não tem permissão para marcar presença nesta reserva.')
        return redirect('reservas')

    # auto-update ausências (por segurança)
    _auto_mark_absent()

    if reserva.presenca == 'presente':
        messages.info(request, 'Presença já registrada.')
        return redirect('reservas')

    # impedir marcar presença se já expirou (mais de 24h)
    try:
        scheduled = datetime.combine(reserva.data, reserva.horario)
        if timezone.is_naive(scheduled):
            scheduled = timezone.make_aware(scheduled, timezone.get_current_timezone())
    except Exception:
        scheduled = None

    now = timezone.now()
    if scheduled and scheduled + timedelta(hours=24) < now:
        messages.error(request, 'Prazo para registrar presença expirado; status ficou como falta.')
        return redirect('reservas')

    reserva.presenca = 'presente'
    reserva.save(update_fields=['presenca'])
    messages.success(request, 'Presença registrada com sucesso.')
    return redirect('reservas')

def check_availability(request):
    """
    GET params: sala_id (int), date (YYYY-MM-DD), horario (HH:MM:SS or HH:MM)
    Retorna JSON: { "reserved_all": bool, "reserved": [id_computador,...] }
    """
    sala_id = request.GET.get('sala_id')
    date_str = request.GET.get('date')
    horario = request.GET.get('horario')

    if not sala_id or not date_str or not horario:
        return JsonResponse({'error': 'missing parameters'}, status=400)

    try:
        # data no formato ISO 'YYYY-MM-DD'
        from datetime import datetime
        data = datetime.strptime(date_str, '%Y-%m-%d').date()
    except Exception:
        return JsonResponse({'error': 'invalid date'}, status=400)

    # normalizar horario para HH:MM:SS se necessário
    if len(horario) == 5:
        horario = horario + ':00'

    # buscar reservas nessa sala/data/horario
    reservas = Reserva.objects.filter(sala_id=sala_id, data=data, horario=horario)
    reserved_all = reservas.filter(computador__isnull=True).exists()
    reserved_ids = list(reservas.exclude(computador__isnull=True).values_list('computador_id', flat=True))

    return JsonResponse({'reserved_all': reserved_all, 'reserved': reserved_ids})

@require_POST
@login_required
def bloquear_sala(request):
    """Bloquear sala — usado pelo bolsista. Recebe sala_id, date, horario, motivo via POST (AJAX)."""
    usuario = request.user
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'login_required'}, status=401)
    usuario = request.user
    if usuario.tipo_usuario != 'bolsista':
        return JsonResponse({'error': 'forbidden'}, status=403)

    sala_id = request.POST.get('sala_id') or request.POST.get('sala')
    date_str = request.POST.get('data') or request.POST.get('date')
    horario = request.POST.get('horario')
    motivo = request.POST.get('motivo') or 'Bloqueio de sala (Bolsista)'

    if not sala_id or not date_str or not horario:
        return JsonResponse({'error': 'missing_parameters'}, status=400)

    try:
        d = datetime.strptime(date_str, '%Y-%m-%d').date()
    except Exception:
        return JsonResponse({'error': 'invalid_date'}, status=400)

    if len(horario) == 5:
        horario = horario + ':00'

    # não duplicar bloqueio
    conflito = Reserva.objects.filter(sala_id=sala_id, data=d, horario=horario)
    if conflito.filter(computador__isnull=True).exists():
        return JsonResponse({'error': 'already_blocked'}, status=409)

    # criar reserva sem computador indicando bloqueio
    reserva = Reserva(
        usuario=usuario,
        data=d,
        horario=horario,
        sala_id=sala_id,
        computador=None,
        motivo=motivo
    )
    reserva.save()
    return JsonResponse({'success': True, 'id_reserva': reserva.id_reserva})


@require_POST
@login_required
def desbloquear_sala(request):
    """Desbloquear sala — remove reserva de bloqueio (bolsista) para sala/data/horário."""
    usuario = request.user
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'login_required'}, status=401)
    usuario = request.user
    if usuario.tipo_usuario != 'bolsista':
        return JsonResponse({'error': 'forbidden'}, status=403)

    sala_id = request.POST.get('sala_id')
    date_str = request.POST.get('data')
    horario = request.POST.get('horario')

    if not sala_id or not date_str or not horario:
        return JsonResponse({'error': 'missing_parameters'}, status=400)

    try:
        d = datetime.strptime(date_str, '%Y-%m-%d').date()
    except Exception:
        return JsonResponse({'error': 'invalid_date'}, status=400)

    if len(horario) == 5:
        horario = horario + ':00'

    bloqueios = Reserva.objects.filter(
        sala_id=sala_id, data=d, horario=horario, computador__isnull=True,
        usuario__tipo_usuario='bolsista'
    )
    if not bloqueios.exists():
        return JsonResponse({'error': 'no_block_found'}, status=404)

    count = bloqueios.count()
    bloqueios.delete()
    return JsonResponse({'success': True, 'deleted': count})


@require_POST
@login_required
def editar_reserva_ajax(request):
    """Editar reserva via AJAX — bolsista pode editar qualquer; usuário pode editar a sua."""
    usuario = request.user
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'login_required'}, status=401)
    usuario = request.user

    try:
        payload = request.POST
        reserva_id = payload.get('id') or payload.get('id_reserva')
        reserva = Reserva.objects.get(id_reserva=reserva_id)
    except Exception:
        return JsonResponse({'error': 'invalid_reserva'}, status=400)

    # permissão
    if usuario.tipo_usuario != 'bolsista' and reserva.usuario != usuario:
        return JsonResponse({'error': 'forbidden'}, status=403)

    # aplicar alterações permitidas
    data_str = payload.get('data')
    horario = payload.get('horario')
    motivo = payload.get('motivo')

    if data_str:
        try:
            reserva.data = datetime.strptime(data_str, '%Y-%m-%d').date()
        except Exception:
            return JsonResponse({'error': 'invalid_date'}, status=400)
    if horario:
        reserva.horario = horario if len(horario) == 8 else horario + ':00'
    if motivo is not None:
        reserva.motivo = motivo

    reserva.save()
    return JsonResponse({'success': True, 'id_reserva': reserva.id_reserva})


@require_POST
@login_required
def cancelar_reserva_ajax(request):
    """Cancelar reserva via AJAX."""
    usuario = request.user
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'login_required'}, status=401)
    usuario = request.user


    reserva_id = request.POST.get('id') or request.POST.get('id_reserva')
    try:
        reserva = Reserva.objects.get(id_reserva=reserva_id)
    except Reserva.DoesNotExist:
        return JsonResponse({'error': 'not_found'}, status=404)

    if usuario.tipo_usuario != 'bolsista' and reserva.usuario != usuario:
        return JsonResponse({'error': 'forbidden'}, status=403)

    reserva.delete()
    return JsonResponse({'success': True})

@require_POST
@login_required
def criar_sala(request):
    # somente bolsistas podem criar salas
    if getattr(request.user, 'tipo_usuario', '') != 'bolsista':
        return JsonResponse({'error': 'forbidden'}, status=403)

    form = SalaCreateForm(request.POST)
    if not form.is_valid():
        return JsonResponse({'error': 'invalid_data', 'errors': form.errors}, status=400)

    data = form.cleaned_data
    nome = data.get('nome')
    capacidade = data.get('capacidade')
    tipo = data.get('tipo') or 'laboratorio_informatica'
    descricao = data.get('descricao')

    # montar kwargs de criação incluindo campos obrigatórios do modelo
    create_kwargs = {}
    if 'nome' in {f.name for f in Sala._meta.get_fields() if hasattr(f, 'name')}:
        create_kwargs['nome'] = nome

    if 'capacidade' in {f.name for f in Sala._meta.get_fields() if hasattr(f, 'name')}:
        field = Sala._meta.get_field('capacidade')
        if capacidade is not None and capacidade != '':
            create_kwargs['capacidade'] = capacidade
        else:
            if not getattr(field, 'null', False):
                create_kwargs['capacidade'] = 0
            else:
                create_kwargs['capacidade'] = None

    if 'tipo' in {f.name for f in Sala._meta.get_fields() if hasattr(f, 'name')}:
        create_kwargs['tipo'] = tipo

    if 'descricao' in {f.name for f in Sala._meta.get_fields() if hasattr(f, 'name')} and descricao:
        create_kwargs['descricao'] = descricao

    try:
        sala = Sala.objects.create(**create_kwargs)
        computadores = []
        if sala.tipo == 'laboratorio_informatica':
            computadores = [
                {'id': computador.id_computador, 'numero': computador.numero, 'estado': computador.estado}
                for computador in sala.criar_computadores_automaticos()
            ]
    except Exception as e:
        return JsonResponse({'error': 'db_error', 'detail': str(e)}, status=500)

    return JsonResponse({
        'success': True,
        'sala': {
            'id': getattr(sala, 'id', getattr(sala, 'id_sala', None)),
            'nome': getattr(sala, 'nome', nome),
            'capacidade': getattr(sala, 'capacidade', capacidade),
            'tipo': getattr(sala, 'tipo', tipo),
        },
        'computadores': computadores,
    })


@require_POST
@login_required
def criar_computador(request):
    if getattr(request.user, 'tipo_usuario', '') != 'bolsista':
        return JsonResponse({'error': 'forbidden'}, status=403)

    form = ComputadorCreateForm(request.POST)
    if not form.is_valid():
        return JsonResponse({'error': 'invalid_data', 'errors': form.errors}, status=400)

    numero = form.cleaned_data['numero']
    sala_id = request.POST.get("sala_id")  # vindo via AJAX ou fetch na requisição

    # localizar sala
    sala = Sala.objects.filter(pk=sala_id).first()
    if not sala:
        sala = Sala.objects.filter(id_sala=sala_id).first()
    if not sala:
        return JsonResponse({'error': 'sala_not_found'}, status=404)

    try:
        computador = Computador.objects.create(
            sala=sala,
            numero=numero,
            estado="Disponível"
        )
    except Exception as e:
        return JsonResponse({'error': 'db_error', 'detail': str(e)}, status=500)

    return JsonResponse({
        'success': True,
        'computador': {
            'id': computador.id_computador,
            'numero': computador.numero
        }
    })




@login_required
def editar_sala(request, sala_id):
    # só bolsista pode editar/criar computadores
    if getattr(request.user, 'tipo_usuario', '') != 'bolsista':
        return redirect('salas')

    # localizar sala corretamente
    sala = Sala.objects.filter(pk=sala_id).first()
    if not sala:
        sala = Sala.objects.filter(id_sala=sala_id).first()
    if not sala:
        return redirect('salas')

    erro = None

    # Ação de adicionar computador
    if request.method == 'POST':
        form = ComputadorCreateForm(request.POST)

        if form.is_valid():
            # ← AQUI (1)
            numero = form.cleaned_data['numero']

            try:
                # ← AQUI (2) CRIA O COMPUTADOR
                Computador.objects.create(
                    sala=sala,
                    numero=numero,
                    estado="Disponível"
                )

                return redirect('editar_sala', sala_id=sala_id)

            except Exception as e:
                erro = str(e)

        else:
            erro = "Dados inválidos."

    else:
        form = ComputadorCreateForm()

    computadores = Computador.objects.filter(sala=sala)

    return render(request, 'SARC/editar_sala.html', {
        'sala': sala,
        'form': form,
        'erro': erro,
        'computadores': computadores
    })

@login_required
def remover_computador(request, computador_id):
    # Correção do campo id para id_computador de acordo com o seu models.py
    computador = get_object_or_404(Computador, id_computador=computador_id)
    sala_id = computador.sala.id_sala

    if request.method == "POST":
        computador.delete()

    return redirect('editar_sala', sala_id=sala_id)

@login_required
def notificacoes(request):
    usuario = request.user
    
    if request.method == 'POST':
        if usuario.tipo_usuario == 'bolsista':
            destinatario_id = request.POST.get('destinatario')
            mensagem_texto = request.POST.get('mensagem')
            
            if destinatario_id and mensagem_texto:
                notificacao_pendente = Notificacao.objects.filter(
                    remetente_id=destinatario_id, 
                    resposta__isnull=True
                ).order_by('data_envio').first()
                
                if notificacao_pendente:
                    notificacao_pendente.resposta = mensagem_texto
                    notificacao_pendente.data_resposta = timezone.now()
                    notificacao_pendente.lida = False
                    notificacao_pendente.save()
                    messages.success(request, f'Resposta enviada para {notificacao_pendente.remetente.nome} com sucesso!')
                else:
                    destinatario = get_object_or_404(Usuario, pk=destinatario_id)
                    Notificacao.objects.create(
                        remetente=destinatario, 
                        mensagem=f"[Iniciada pelo Bolsista {usuario.nome}]: {mensagem_texto}",
                        resposta=f"Mensagem enviada por: {usuario.nome}", 
                        data_resposta=timezone.now(),
                        lida=False 
                    )
                    messages.success(request, f'Mensagem enviada para {destinatario.nome} com sucesso!')
            else:
                messages.error(request, 'Selecione um aluno e digite uma mensagem.')
        else:
            mensagem_texto = request.POST.get('mensagem')
            if mensagem_texto:
                Notificacao.objects.create(remetente=usuario, mensagem=mensagem_texto, lida=False)
                messages.success(request, 'Sua mensagem foi enviada ao administrador com sucesso!')
            else:
                messages.error(request, 'A mensagem não pode estar vazia.')
        return redirect('notificacoes')

    alunos = None
    if usuario.tipo_usuario == 'bolsista':
        notificacoes_lista = Notificacao.objects.all().order_by('-data_envio')
        alunos = Usuario.objects.filter(tipo_usuario__in=['aluno', 'professor']).order_by('nome')
    else:
        notificacoes_lista = Notificacao.objects.filter(remetente=usuario).order_by('-data_envio')
        try:
            Notificacao.objects.filter(remetente=usuario, resposta__isnull=False, lida=False).update(lida=True)
        except Exception:
            pass

    return render(request, "SARC/notificacoes.html", {
        'notificacoes': notificacoes_lista,
        'alunos': alunos
    })

@login_required
def gerenciar_calendario(request):

    if request.user.tipo_usuario != 'bolsista':
        return redirect('salas')

    if request.method == 'POST':

        form = DiaBloqueadoForm(request.POST)

        if form.is_valid():

            bloqueio = form.save(commit=False)

            bloqueio.criado_por = request.user

            bloqueio.save()

            messages.success(
                request,
                'Data bloqueada com sucesso!'
            )

            return redirect('gerenciar_calendario')

    else:
        form = DiaBloqueadoForm()

    datas = DiaBloqueado.objects.order_by('data')

    return render(
        request,
        'SARC/gerenciar_calendario.html',
        {
            'form': form,
            'datas': datas
        }
    )

@login_required
def remover_bloqueio(request, bloqueio_id):
    if request.user.tipo_usuario != 'bolsista':
        return redirect('salas')

    bloqueio = DiaBloqueado.objects.get(bloqueio_id=bloqueio_id)

    bloqueio.delete()

    messages.success(
        request,
        'Data removida com sucesso.'
    )

    return redirect('gerenciar_calendario')

def datas_bloqueadas(request):
    datas = list(DiaBloqueado.objects.values_list('data', flat=True))

    datas = [d.strftime('%Y-%m-%d') for d in datas]

    return JsonResponse(datas, safe=False)


# ===================================================
# VIEWS DE SALAS GENÉRICAS (Laboratórios não-computacionais)
# ===================================================

@login_required
def salas_genericas(request):
    """Lista apenas salas de aula e outros espaços para professores."""
    salas = Sala.objects.filter(tipo__in=['sala_aula', 'outro']).order_by('nome')

    hoje = date.today()
    salas_com_reservas_hoje = Reserva.objects.filter(
        sala__in=salas,
        data=hoje
    ).values_list('sala_id', flat=True).distinct()

    for sala in salas:
        sala.reservas_hoje = Reserva.objects.filter(sala=sala, data=hoje).count()
        sala.status_hoje = 'ocupada' if sala.id_sala in salas_com_reservas_hoje else 'disponível'

    context = {
        'salas': salas,
        'total_salas': salas.count(),
        'salas_ocupadas_hoje': len(salas_com_reservas_hoje),
        'tipo_usuario': request.user.tipo_usuario,
    }
    return render(request, 'SARC/salas_genericas.html', context)


@login_required
def reservar_sala_generica(request, id_sala=None):
    """Permite que professores reservem salas genéricas."""
    usuario = request.user

    if usuario.tipo_usuario != 'professor':
        messages.error(request, 'Apenas professores podem reservar salas genéricas.')
        return redirect('salas_genericas')

    sala = None
    if id_sala:
        sala = get_object_or_404(Sala, id_sala=id_sala, tipo__in=['sala_aula', 'outro'])

    if request.method == 'POST':
        form = ReservaSalaGenéricaForm(request.POST, request.FILES, sala_selecionada=sala)
        if form.is_valid():
            reserva = form.save(commit=False)
            reserva.professor = usuario
            reserva.save()
            messages.success(request, f'Sala "{reserva.sala.nome}" reservada com sucesso!')
            return redirect('minhas_reservas_salas_genericas')
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f'{field}: {error}')
    else:
        initial = {}
        if sala:
            initial['sala'] = sala
        form = ReservaSalaGenéricaForm(initial=initial, sala_selecionada=sala)

    salas = Sala.objects.filter(tipo__in=['sala_aula', 'outro'])

    context = {
        'form': form,
        'salas': salas,
        'sala_selecionada': sala,
    }
    return render(request, 'SARC/reservar_sala_generica.html', context)


@login_required
def minhas_reservas_salas_genericas(request):
    """Mostra as reservas de salas genéricas do professor logado."""
    usuario = request.user

    if usuario.tipo_usuario != 'professor':
        messages.error(request, 'Você não tem acesso a esta página.')
        return redirect('salas_genericas')

    reservas = ReservaSalaGenérica.objects.filter(
        professor=usuario
    ).select_related('sala').order_by('-data', '-horario')

    context = {
        'reservas': reservas,
        'total_reservas': reservas.count(),
    }
    return render(request, 'SARC/minhas_reservas_salas_genericas.html', context)


@login_required
def editar_reserva_sala_generica(request, id_reserva):
    """Permite que o professor edite sua reserva de sala genérica."""
    usuario = request.user
    reserva = get_object_or_404(ReservaSalaGenérica, id_reserva_generica=id_reserva)

    if usuario.tipo_usuario != 'bolsista' and reserva.professor != usuario:
        messages.error(request, 'Você não tem permissão para editar esta reserva.')
        return redirect('minhas_reservas_salas_genericas')

    if request.method == 'POST':
        form = ReservaSalaGenéricaForm(request.POST, request.FILES, instance=reserva)
        if form.is_valid():
            form.save()
            messages.success(request, 'Reserva atualizada com sucesso!')
            if usuario.tipo_usuario == 'bolsista':
                return redirect('gerenciar_salas_genericas')
            else:
                return redirect('minhas_reservas_salas_genericas')
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f'{field}: {error}')
    else:
        form = ReservaSalaGenéricaForm(instance=reserva)

    context = {
        'form': form,
        'reserva': reserva,
        'is_editar': True,
    }
    return render(request, 'SARC/reservar_sala_generica.html', context)


@login_required
def cancelar_reserva_sala_generica(request, id_reserva):
    """Cancela uma reserva de sala genérica."""
    usuario = request.user
    reserva = get_object_or_404(ReservaSalaGenérica, id_reserva_generica=id_reserva)

    if usuario.tipo_usuario != 'bolsista' and reserva.professor != usuario:
        messages.error(request, 'Você não tem permissão para cancelar esta reserva.')
        return redirect('minhas_reservas_salas_genericas')

    if request.method == 'POST':
        reserva.delete()
        messages.success(request, 'Reserva cancelada com sucesso!')
        if usuario.tipo_usuario == 'bolsista':
            return redirect('gerenciar_salas_genericas')
        else:
            return redirect('minhas_reservas_salas_genericas')

    context = {'reserva': reserva}
    return render(request, 'SARC/cancelar_reserva_sala_generica.html', context)


@login_required
def editar_sala_generica(request, id_sala):
    """Edita uma sala genérica (bolsista)"""
    usuario = request.user

    if usuario.tipo_usuario != 'bolsista':
        messages.error(request, 'Apenas bolsistas podem editar salas.')
        return redirect('salas_genericas')

    sala = get_object_or_404(SalaGenérica, id_sala_generica=id_sala)

    if request.method == 'POST':
        form = SalaGenéricaForm(request.POST, instance=sala)
        if form.is_valid():
            form.save()
            messages.success(request, f'Sala "{sala.nome}" atualizada com sucesso!')
            return redirect('gerenciar_salas_genericas')
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f'{field}: {error}')
    else:
        form = SalaGenéricaForm(instance=sala)

    reservas = sala.reservas.select_related('professor').order_by('-data', '-horario')[:10]

    context = {
        'form': form,
        'sala': sala,
        'reservas': reservas,
    }
    return render(request, 'SARC/editar_sala_generica.html', context)


@login_required
def deletar_sala_generica(request, id_sala):
    """Deletar uma sala genérica (bolsista)"""
    usuario = request.user

    if usuario.tipo_usuario != 'bolsista':
        return JsonResponse({'error': 'forbidden'}, status=403)

    sala = get_object_or_404(SalaGenérica, id_sala_generica=id_sala)

    if request.method == 'POST':
        nome_sala = sala.nome
        sala.delete()
        messages.success(request, f'Sala "{nome_sala}" deletada com sucesso!')
        return redirect('gerenciar_salas_genericas')

    context = {'sala': sala}
    return render(request, 'SARC/deletar_sala_generica.html', context)


@login_required
def marcar_presenca_sala_generica(request, id_reserva):
    """Marca presença em uma reserva de sala genérica"""
    if request.method != 'POST':
        return redirect('minhas_reservas_salas_genericas')

    usuario = request.user
    reserva = get_object_or_404(ReservaSalaGenérica, id_reserva_generica=id_reserva)

    if usuario.tipo_usuario != 'bolsista' and reserva.professor != usuario:
        messages.error(request, 'Você não tem permissão para marcar presença nesta reserva.')
        return redirect('minhas_reservas_salas_genericas')

    try:
        scheduled = datetime.combine(reserva.data, reserva.horario)
        if timezone.is_naive(scheduled):
            scheduled = timezone.make_aware(scheduled, timezone.get_current_timezone())
    except Exception:
        scheduled = None

    now = timezone.now()
    if scheduled and scheduled + timedelta(hours=24) < now:
        messages.error(request, 'Prazo para registrar presença expirado.')
        return redirect('minhas_reservas_salas_genericas')

    if reserva.presenca == 'presente':
        messages.info(request, 'Presença já registrada.')
    else:
        reserva.presenca = 'presente'
        reserva.save(update_fields=['presenca'])
        messages.success(request, 'Presença registrada com sucesso!')

    return redirect('minhas_reservas_salas_genericas')
