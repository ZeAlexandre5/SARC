from django import forms
from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import Usuario, Reserva, Sala, Computador, DiaBloqueado, Projeto, AnotacaoProjeto, ArquivoProjeto, SalaGenérica, ReservaSalaGenérica

# ==========================
# FORMULÁRIO DE USUÁRIO
# ==========================
class UsuarioForm(forms.ModelForm):
    password = forms.CharField(label='Senha', widget=forms.PasswordInput(attrs={'class':'form-control'}), required=True)

    class Meta:
        model = Usuario
        fields = ['matricula', 'nome', 'email', 'password', 'tipo_usuario']

    def save(self, commit=True):
        user = super().save(commit=False)
        pwd = self.cleaned_data.get('password')
        if pwd:
            user.set_password(pwd)
        if commit:
            user.save()
        return user


# ==========================
# FORMULÁRIO DE LOGIN
# ==========================
class LoginForm(forms.Form):
    matricula = forms.CharField(
        max_length=20,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    senha = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control'})
    )

    def clean(self):
        cleaned = super().clean()
        matricula = cleaned.get('matricula')
        senha = cleaned.get('senha')

        if matricula and senha:
            # IMPORTANTE → mudar username para matricula
            user = authenticate(matricula=matricula, password=senha)

            if user is None:
                raise forms.ValidationError("Matrícula ou senha inválidos.")

            self.user = user

        return cleaned


# ==========================
# FORMULÁRIO DE SALA
# ==========================
class SalaForm(forms.ModelForm):
    class Meta:
        model = Sala
        fields = ['nome', 'capacidade']


# ==========================
# FORMULÁRIO DE COMPUTADOR
# ==========================
class ComputadorForm(forms.ModelForm):
    class Meta:
        model = Computador
        fields = ['sala', 'numero', 'estado']


# ==========================
# FORMULÁRIO DE RESERVA (ALUNO)
# ==========================
class ReservaForm(forms.ModelForm):
    TIME_CHOICES = [
        ('07:00:00', '07:00 - 08:30'),
        ('08:50:00', '08:50 - 10:20'),
        ('10:30:00', '10:30 - 12:00'),
        ('13:00:00', '13:00 - 14:30'),
        ('14:50:00', '14:50 - 16:20'),
        ('16:30:00', '16:30 - 18:00'),
    ]

    horario = forms.TimeField(
        widget=forms.Select(choices=TIME_CHOICES),
        label="Horário"
    )

    computador = forms.ModelChoiceField(
        queryset=Computador.objects.none(),
        required=False,
        widget=forms.HiddenInput(),
        label="Computador"
    )

    sala = forms.ModelChoiceField(
        queryset=Sala.objects.all(),
        required=False,
        widget=forms.HiddenInput(),
        label="Sala"
    )

    class Meta:
        model = Reserva
        fields = ['data', 'horario', 'sala', 'computador', 'motivo']
        widgets = {
            'data': forms.DateInput(attrs={'class': 'form-control', 'autocomplete': 'off'}),
            'motivo': forms.Textarea(attrs={'rows': 3, 'class': 'form-control', 'placeholder': 'Digite o motivo da reserva...'}),
        }
        labels = {
            'data': 'Data da Reserva:',
            'motivo': 'Motivo da Reserva:',
        }

    def __init__(self, *args, sala=None, **kwargs):
        super().__init__(*args, **kwargs)

        if sala:
            self.fields['sala'].initial = sala
            self.fields['computador'].queryset = Computador.objects.filter(sala=sala)
        else:
            self.fields['computador'].queryset = Computador.objects.all()

        # Mantém a data recebida da tela de salas
        if self.initial.get("data"):
            self.fields["data"].initial = self.initial["data"]

    def clean(self):
        cleaned_data = super().clean()
        sala = cleaned_data.get('sala') or self.fields['sala'].initial
        computador = cleaned_data.get('computador')
        data = cleaned_data.get('data')
        horario = cleaned_data.get('horario')

        # Impedir reserva para data passada
        if data:
            hoje = timezone.localdate()
            if data < hoje:
                raise ValidationError("Não é possível reservar para dias no passado.")
        if data.weekday() in [5, 6]:
            raise ValidationError("Não é possível reservar aos sábados e domingos.")
        if not sala:
            raise ValidationError("Sala não especificada.")

        if computador and computador.sala != sala:
            raise ValidationError("Computador selecionado não pertence à sala.")

        if data and horario:
            conflito = Reserva.objects.filter(sala=sala, data=data, horario=horario)
            if computador:
                conflito = conflito.filter(computador=computador)
            if self.instance and self.instance.pk:
                conflito = conflito.exclude(pk=self.instance.pk)
            if conflito.exists():
                raise ValidationError("Já existe uma reserva para esta sala e horário.")

        if DiaBloqueado.objects.filter(data=data).exists():
            raise ValidationError("Não é possível reservar para esta data, pois está bloqueada.")
        return cleaned_data


# ==========================
# FORMULÁRIO DE RESERVA (PROFESSOR)
# ==========================
class ProfessorReservaForm(forms.ModelForm):
    TIME_CHOICES = [
        ('07:00:00', '07:00 - 08:30'),
        ('08:50:00', '08:50 - 10:20'),
        ('10:30:00', '10:30 - 12:00'),
        ('13:00:00', '13:00 - 14:30'),
        ('14:50:00', '14:50 - 16:20'),
        ('16:30:00', '16:30 - 18:00'),
    ]

    horario = forms.TimeField(
        widget=forms.Select(choices=TIME_CHOICES),
        label="Horário"
    )

    sala = forms.ModelChoiceField(
        queryset=Sala.objects.all(),
        required=True,
        label="Sala",
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    class Meta:
        model = Reserva
        fields = ['data', 'horario', 'sala', 'motivo']
        widgets = {
            'data': forms.DateInput(attrs={'class': 'form-control', 'autocomplete': 'off'}),
            'motivo': forms.Textarea(attrs={'rows': 3, 'class': 'form-control', 'placeholder': 'Motivo da reserva'}),
        }
        labels = {
            'data': 'Data da Reserva:',
            'motivo': 'Motivo da Reserva:',
        }

    def clean(self):
        cleaned_data = super().clean()
        sala = cleaned_data.get('sala')
        data = cleaned_data.get('data')
        horario = cleaned_data.get('horario')

        # Impedir reserva para data passada
        if data:
            hoje = timezone.localdate()
            if data < hoje:
                raise ValidationError("Não é possível reservar para dias no passado.")
            if data.weekday() in [5, 6]:  # sábado ou domingo
                raise ValidationError("Não é possível reservar para fins de semana.")

        if data and horario and sala:
            conflito = Reserva.objects.filter(
                sala=sala,
                data=data,
                horario=horario
            ).exclude(pk=self.instance.pk if self.instance else None)

            if conflito.exists():
                raise ValidationError("Já existe uma reserva para esta sala e horário.")

        return cleaned_data


# ==========================
# FORMULÁRIOS DE CRIAÇÃO (SALA E COMPUTADOR)
# ==========================
class SalaCreateForm(forms.ModelForm):
    class Meta:
        model = Sala
        fields = ['nome', 'capacidade', 'tipo', 'descricao']
        widgets = {
            'nome': forms.TextInput(attrs={'class': 'form-control'}),
            'capacidade': forms.NumberInput(attrs={'class': 'form-control'}),
            'tipo': forms.Select(attrs={'class': 'form-select', 'id': 'id_tipo_sala'}),
            'descricao': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Descrição da sala...'}),
        }
        labels = {
            'nome': 'Nome da Sala',
            'capacidade': 'Capacidade',
            'tipo': 'Tipo de Sala',
            'descricao': 'Descrição',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['tipo'].required = False
        self.fields['tipo'].initial = 'laboratorio_informatica'
    
    def clean(self):
        cleaned_data = super().clean()
        tipo = cleaned_data.get('tipo') or 'laboratorio_informatica'
        descricao = cleaned_data.get('descricao')
        cleaned_data['tipo'] = tipo
        
        # Se o tipo é 'outro', descrição é obrigatória
        if tipo == 'outro' and not descricao:
            raise ValidationError("A descrição é obrigatória quando o tipo de sala é 'Outro'.")
        
        return cleaned_data


class ComputadorCreateForm(forms.Form):
    numero = forms.CharField(
        max_length=10,
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )



class DiaBloqueadoForm(forms.ModelForm):
    class Meta:
        model = DiaBloqueado
        fields = ['data', 'motivo']
        widgets = {
            'data': forms.DateInput(attrs={'class': 'form-control', 'autocomplete': 'off'}),
            'motivo': forms.Textarea(attrs={'rows': 3, 'class': 'form-control', 'placeholder': 'Motivo do bloqueio...'}),
        }


class ProjetoForm(forms.ModelForm):
    class Meta:
        model = Projeto
        fields = ['titulo', 'descricao', 'data_inicio', 'data_limite', 'participantes']
        widgets = {
            'titulo': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ex.: Aplicativo de biblioteca'}),
            'descricao': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Descreva o objetivo do projeto...'}),
            'data_inicio': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'data_limite': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'participantes': forms.SelectMultiple(attrs={'class': 'form-select', 'size': 6}),
        }
        labels = {
            'titulo': 'Nome do projeto', 'descricao': 'Descrição', 'data_inicio': 'Data de início',
            'data_limite': 'Data limite de entrega', 'participantes': 'Participantes',
        }

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        # O criador é incluído pela view mesmo que não selecione outros usuários.
        self.fields['participantes'].required = False
        self.fields['participantes'].queryset = Usuario.objects.order_by('nome', 'matricula')
        self.fields['participantes'].label_from_instance = lambda usuario_obj: (
            f"{usuario_obj.nome or 'Sem nome'} ({usuario_obj.matricula or 'Sem matrícula'})"
        )

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('data_inicio') and cleaned_data.get('data_limite') and cleaned_data['data_limite'] < cleaned_data['data_inicio']:
            self.add_error('data_limite', 'A data limite deve ser posterior ou igual à data de início.')
        return cleaned_data


class AnotacaoProjetoForm(forms.ModelForm):
    class Meta:
        model = AnotacaoProjeto
        fields = ['conteudo']
        widgets = {'conteudo': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': 'Registre uma atualização, ideia ou atividade...'})}
        labels = {'conteudo': 'Nova anotação'}


class ArquivoProjetoForm(forms.ModelForm):
    class Meta:
        model = ArquivoProjeto
        fields = ['arquivo']
        widgets = {'arquivo': forms.ClearableFileInput(attrs={'class': 'form-control'})}
        labels = {'arquivo': 'Arquivo'}


# ==========================
# FORMULÁRIOS DE SALAS GENÉRICAS
# ==========================
class SalaGenéricaForm(forms.ModelForm):
    """Formulário para criação/edição de salas genéricas pelo bolsista"""
    class Meta:
        model = SalaGenérica
        fields = ['nome', 'capacidade', 'tipo', 'descricao', 'ativa']
        widgets = {
            'nome': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ex.: Sala de aula 101'}),
            'capacidade': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'tipo': forms.Select(attrs={'class': 'form-select'}),
            'descricao': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Descrição da sala...'}),
            'ativa': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
        labels = {
            'nome': 'Nome da Sala',
            'capacidade': 'Capacidade Máxima de Alunos',
            'tipo': 'Tipo de Sala',
            'descricao': 'Descrição',
            'ativa': 'Ativa',
        }

    def clean(self):
        cleaned_data = super().clean()
        tipo = cleaned_data.get('tipo')
        descricao = cleaned_data.get('descricao')
        
        # Se tipo é 'outro', descricao é obrigatória
        if tipo == 'outro' and not descricao:
            raise ValidationError("A descrição é obrigatória quando o tipo de sala é 'Outro'.")
        
        return cleaned_data


class ReservaSalaGenéricaForm(forms.ModelForm):
    """Formulário para reserva de salas genéricas por professores"""
    
    TIME_CHOICES = [
        ('07:00:00', '07:00 - 08:30'),
        ('08:50:00', '08:50 - 10:20'),
        ('10:30:00', '10:30 - 12:00'),
        ('13:00:00', '13:00 - 14:30'),
        ('14:50:00', '14:50 - 16:20'),
        ('16:30:00', '16:30 - 18:00'),
    ]

    horario = forms.TimeField(
        widget=forms.Select(choices=TIME_CHOICES),
        label="Horário"
    )

    sala = forms.ModelChoiceField(
        queryset=Sala.objects.filter(tipo__in=['sala_aula', 'outro']).order_by('nome'),
        required=True,
        label="Sala",
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_sala_generica'})
    )

    class Meta:
        model = ReservaSalaGenérica
        fields = ['sala', 'data', 'horario', 'numero_alunos', 'motivo', 'anexo']
        widgets = {
            'data': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'numero_alunos': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'motivo': forms.Textarea(attrs={'rows': 3, 'class': 'form-control', 'placeholder': 'Motivo da reserva...'}),
            'anexo': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }
        labels = {
            'data': 'Data da Reserva',
            'numero_alunos': 'Número de Alunos',
            'motivo': 'Motivo/Disciplina',
        }

    def __init__(self, *args, sala_selecionada=None, **kwargs):
        super().__init__(*args, **kwargs)
        if sala_selecionada:
            self.fields['sala'].initial = sala_selecionada
            self.fields['sala'].widget = forms.HiddenInput()
            self.fields['sala'].required = True

    def clean(self):
        cleaned_data = super().clean()
        data = cleaned_data.get('data')
        horario = cleaned_data.get('horario')
        sala = cleaned_data.get('sala')
        numero_alunos = cleaned_data.get('numero_alunos')

        if data:
            hoje = timezone.localdate()
            if data < hoje:
                raise ValidationError("Não é possível reservar para datas no passado.")
            if data.weekday() in [5, 6]:
                raise ValidationError("Não é possível reservar para fins de semana.")

        if sala and data and horario:
            conflito = ReservaSalaGenérica.objects.filter(
                sala=sala,
                data=data,
                horario=horario
            )
            if self.instance and self.instance.pk:
                conflito = conflito.exclude(pk=self.instance.pk)
            
            if conflito.exists():
                raise ValidationError("Já existe uma reserva para esta sala e horário.")

        if sala and numero_alunos and numero_alunos > sala.capacidade:
            raise ValidationError(
                f"Número de alunos ({numero_alunos}) excede a capacidade da sala ({sala.capacidade})."
            )

        if data and DiaBloqueado.objects.filter(data=data).exists():
            raise ValidationError("Não é possível reservar para esta data, pois está bloqueada.")

        return cleaned_data
