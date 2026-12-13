# Guia de instalação do SARC

> [Acessar o Manual do Usuário](index.html)

Este guia explica como instalar as dependências e executar o sistema SARC em outro computador, usando Windows, Linux ou macOS.

## Tecnologias necessárias

- Python 3.11
- pip (gerenciador de pacotes do Python)
- Git, para clonar o projeto pelo terminal
- Navegador web

O projeto também pode ser instalado usando o Docker, mas o método recomendado para desenvolvimento é usar um ambiente virtual Python.

## 1. Instalação no Windows

### Instalar o Python

Baixe o Python 3.11 pelo site oficial:

https://www.python.org/downloads/

Durante a instalação, marque a opção **Add python.exe to PATH**. Confirme a instalação no PowerShell:

```powershell
py --version
```

A versão exibida deve ser 3.11.

### Obter o projeto

Baixe o projeto como ZIP pelo GitHub e extraia os arquivos, ou clone o repositório:

```powershell
git clone <URL_DO_REPOSITORIO>
cd SARC
```

Substitua `<URL_DO_REPOSITORIO>` pelo endereço real do repositório no GitHub.

### Criar e ativar o ambiente virtual

```powershell
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
```

Se o PowerShell bloquear a ativação, execute uma vez:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\venv\Scripts\Activate.ps1
```

Quando o ambiente estiver ativo, o terminal mostrará `(venv)` no início da linha.

### Instalar os pacotes

Com o ambiente virtual ativo e dentro da pasta do projeto:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Os principais pacotes instalados são Django, Gunicorn, Pillow e outras dependências necessárias ao projeto.

## 2. Instalação no Linux ou macOS

### Instalar o Python

Use uma distribuição compatível com Python 3.11. Exemplos:

**Ubuntu/Debian:**

```bash
sudo apt update
sudo apt install python3.11 python3.11-venv python3-pip git
```

**macOS com Homebrew:**

```bash
brew install python@3.11 git
```

### Obter o projeto

```bash
git clone <URL_DO_REPOSITORIO>
cd SARC
```

### Criar e ativar o ambiente virtual

```bash
python3.11 -m venv venv
source venv/bin/activate
```

### Instalar os pacotes

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## 3. Preparar o banco de dados

O projeto já utiliza o SQLite por padrão. Não é necessário instalar ou configurar um servidor de banco de dados para o modo de desenvolvimento.

Dentro da pasta do projeto e com o ambiente virtual ativo, execute:

```bash
python manage.py migrate
```

Esse comando cria ou atualiza as tabelas no arquivo `db.sqlite3`.

Opcionalmente, crie um usuário administrador:

```bash
python manage.py createsuperuser
```

Informe nome de usuário, e-mail e senha solicitados.

## 4. Executar o site

Inicie o servidor de desenvolvimento:

```bash
python manage.py runserver
```

Acesse no navegador:

- Site: http://127.0.0.1:8000/
- Administração Django: http://127.0.0.1:8000/admin/

Para encerrar o servidor, pressione `Ctrl+C` no terminal.

## 5. Após cada atualização do projeto

Se os arquivos forem atualizados ou novas dependências forem adicionadas, entre na pasta do projeto, ative o ambiente virtual e execute:

```bash
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py runserver
```

Em Windows, a ativação do ambiente é:

```powershell
.\venv\Scripts\Activate.ps1
```

Em Linux/macOS:

```bash
source venv/bin/activate
```

## 6. Instalação opcional com Docker

É necessário ter Docker Desktop instalado e em execução.

Na pasta do projeto, crie um arquivo chamado `.env` com os dados do banco configurado no `docker-compose.yml`:

```env
POSTGRES_DB=sarc
POSTGRES_USER=sarc
POSTGRES_PASSWORD=troque_esta_senha
DEBUG=True
SECRET_KEY=troque_esta_chave_secreta
```

Depois, construa as imagens e execute os containers:

```bash
docker compose up --build
```

A aplicação ficará disponível em:

- http://localhost/

Para encerrar e remover os containers:

```bash
docker compose down
```

Observação: a configuração atual do Django utiliza SQLite no modo de desenvolvimento. Os containers PostgreSQL e variáveis de banco no `docker-compose.yml` não são usados por `config/settings.py` até o suporte ao PostgreSQL ser configurado nesse arquivo.

## Estrutura principal

- `manage.py`: gerencia o projeto Django.
- `requirements.txt`: lista os pacotes de desenvolvimento.
- `requirements.prod.txt`: inclui os pacotes de produção.
- `db.sqlite3`: banco de dados SQLite.
- `SARC/`: aplicativo principal do sistema.
- `config/`: configurações do projeto Django.
- `templates/`: páginas HTML.
- `media/`: arquivos enviados pelos usuários.
- `static/`: arquivos estáticos, como CSS e imagens.

## Problemas comuns

### `python` não é reconhecido no Windows

Use o launcher do Python:

```powershell
py -3.11 manage.py runserver
```

### `pip` não é reconhecido

Instale o pip pela versão ativa do Python:

```bash
python -m pip install --upgrade pip
```

### Pacote não encontrado ou versão incompatível

Confirme que o ambiente virtual está ativo e execute:

```bash
python -m pip install -r requirements.txt
```

### Porta 8000 já está em uso

Execute o servidor em outra porta:

```bash
python manage.py runserver 8001
```

Então acesse http://127.0.0.1:8001/.
