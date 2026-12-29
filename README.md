# oficina-mecanica-serverless

Funções serverless do projeto Oficina Mecânica, executadas no Cloud Functions (gen2, Python 3.15).

Este repositório faz parte de um conjunto de quatro:

| Repositório | Conteúdo |
|---|---|
| [oficina-mecanica-api](https://github.com/alysonGuimaraes/oficina-mecanica-api) | Código da API e manifestos Kubernetes da aplicação |
| [oficina-mecanica-infra](https://github.com/alysonGuimaraes/oficina-mecanica-infra) | Terraform da rede, do GKE, do Artifact Registry, do Cloud SQL e do Gateway |
| [oficina-mecanica-db](https://github.com/alysonGuimaraes/oficina-mecanica-db) | Migrations em SQL, seeds e usuários do banco |
| oficina-mecanica-serverless | Este repositório |

## Funções

### `auth_customer`: autenticação de cliente por CPF

O API Gateway encaminha `POST /auth/cliente` para esta função.

**Contrato**

| Situação | Resposta |
|---|---|
| Cliente ativo, com CPF válido | `200` com `access_token` (JWT HS256), `token_type: Bearer` e `expires_in` |
| CPF com dígitos verificadores inválidos, inexistente ou de cliente inativo | `401` com `{"error": "invalid_credentials"}`, igual nos três casos |
| Corpo sem o campo `cpf` em texto, ou JSON inválido | `400` |
| Método diferente de `POST` | `405` |

O token de cliente tem `iss` igual à URL da função, `aud: autogarage-customer`, `role: CUSTOMER` e `sub` com o identificador do cliente. A API valida esse token pelo par issuer e audience. A função assina só com a chave de cliente, que não permite emitir token de funcionário.

**Dados e acesso**

- Consulta a tabela `customers` com o usuário `autogarage_customer_auth`, por CPF, filtrando `DocumentType = 1` (CPF) e `Status = 1` (ativo).
- A chave JWT e a senha do banco vêm do Secret Manager. O ambiente guarda só os nomes dos recursos.
- Nenhum CPF é gravado em log nem devolvido na resposta.

**Configuração (variáveis de ambiente)**

| Variável | Obrigatória | Descrição |
|---|---|---|
| `CUSTOMER_TOKEN_ISSUER` | sim | URL da função, usada como `iss` |
| `CUSTOMER_JWT_KEY_SECRET` | sim | Recurso do Secret Manager com a chave de assinatura (`env://NOME` só para teste local) |
| `DB_HOST` | sim | IP privado do Cloud SQL |
| `DB_PASSWORD_SECRET` | sim | Recurso do Secret Manager com a senha do usuário do banco (`env://NOME` só para teste local) |
| `CUSTOMER_TOKEN_TTL_MINUTES` | não (padrão 60) | Validade do token |
| `DB_PORT` | não (padrão 5432) | Porta do banco |
| `DB_NAME` | não (padrão `autogarage`) | Nome do banco |
| `DB_USER` | não (padrão `autogarage_customer_auth`) | Usuário do banco |

### `auth_employee`: autenticação de funcionário por e-mail e senha

Substitui o `POST /auth/login` da API, que fica depreciado durante a transição. A API valida o token emitido aqui e não emite mais tokens de funcionário depois do corte.

| Item | Valor |
|---|---|
| Entrada | `POST` com JSON `{"email": "...", "password": "..."}` |
| Sucesso | `200` com `access_token`, `token_type` = `Bearer` e `expires_in` (segundos) |
| Falha | `401` com `{"error": "invalid_credentials"}`, igual para senha errada, e-mail inexistente e funcionário inativo |
| Corpo inválido | `400` com `{"error": "invalid_request"}` |
| Método diferente de `POST` | `405` |

O token traz `iss` (a URL da própria função), `aud = autogarage-api`, `sub` (id do funcionário), `email`, `role` (`MECHANIC`, `ATTENDANT` ou `ADMIN`), `iat`, `exp` e `jti`. A senha é conferida com SHA-512 de (senha + pepper), o mesmo algoritmo da API. O e-mail é comparado sem diferenciar maiúsculas.

**Dados:** lê a tabela `employees` com o usuário `autogarage_employee_auth`, que tem `SELECT` só nessa tabela.

**Configuração:**

| Variável | Obrigatória | Descrição |
|---|---|---|
| `EMPLOYEE_TOKEN_ISSUER` | sim | URL da própria função (vira o `iss` do token) |
| `EMPLOYEE_JWT_KEY_SECRET` | sim | Recurso do Secret Manager com a chave de assinatura de funcionário |
| `PASSWORD_PEPPER_SECRET` | sim | Recurso do Secret Manager com o pepper das senhas, o mesmo valor que a API lê. Em produção: `projects/<projeto>/secrets/autogarage-password-pepper/versions/latest` |
| `DB_HOST` | sim | Endereço do Cloud SQL |
| `DB_PASSWORD_SECRET` | sim | Recurso do Secret Manager com a senha de `autogarage_employee_auth` |
| `EMPLOYEE_TOKEN_TTL_MINUTES` | não (padrão 15) | Validade do token |
| `DB_PORT`, `DB_NAME`, `DB_USER` | não | Padrões: `5432`, `autogarage`, `autogarage_employee_auth` |

A entrada da função é `auth_employee`. Os segredos aceitam o formato `env://NOME` apenas para teste local, como na `auth_customer`.

### `send_notifications`: envio das notificações da outbox

Lê a tabela `outbox` da API, envia cada mensagem pendente pela API do Brevo e registra o resultado. Quem chama é o Cloud Scheduler, com identidade de serviço. A função não tem acesso público.

| Item | Valor |
|---|---|
| Entrada | `POST` sem corpo. Cada chamada processa um lote |
| Sucesso | `200` com `{"claimed", "sent", "failed"}` |
| Método diferente de `POST` | `405` |

**Fluxo do lote**

1. Reserva até `OUTBOX_BATCH_SIZE` linhas com `Sent = false`, `Attempts < OUTBOX_MAX_ATTEMPTS` e `NextAttemptAt <= now()`, com `FOR UPDATE SKIP LOCKED`. Cada linha reservada recebe um lease de `OUTBOX_LEASE_SECONDS` em `NextAttemptAt`.
2. Envia cada linha com `POST https://api.brevo.com/v3/smtp/email` (timeout de 5 s).
3. Aceito pelo Brevo: `Sent = true` e `SentAt`.
4. Falha: `Attempts` sobe, `LastError` recebe a causa e `NextAttemptAt` avança em 2, 4, 8... minutos, até uma hora. Depois de `OUTBOX_MAX_ATTEMPTS` tentativas, a linha para de ser reservada e fica com `Sent = false`.

**Entrega pelo menos uma vez.** Se a função cair depois do envio aceito e antes de gravar `Sent = true`, a linha volta quando o lease expira e a mensagem é enviada de novo.

**Dados e acesso**

- Conecta como `autogarage_notifier`, que só lê e atualiza `outbox` (sem inserção). A senha vem do Secret Manager (`autogarage-db-notifier-password`).
- A chave do Brevo é variável de ambiente (`BREVO_API_KEY`), preenchida no deploy a partir do secret do GitHub `EMAIL_SENDER_API_KEY`, como era na API. Ela não aparece em log nem em mensagem de erro.
- Nenhum destinatário, título ou corpo vai para log ou para `LastError`. Erros inesperados guardam só o nome do tipo da exceção.

**Configuração (variáveis de ambiente)**

| Variável | Obrigatória | Descrição |
|---|---|---|
| `DB_HOST` | sim | IP privado do Cloud SQL |
| `DB_PASSWORD_SECRET` | sim | Recurso do Secret Manager com a senha de `autogarage_notifier` (`env://NOME` só para teste local) |
| `BREVO_API_KEY` | sim | Chave da API do Brevo. Não pode conter vírgula, porque o deploy a passa em `--set-env-vars` |
| `BREVO_FROM_EMAIL` | sim | Remetente verificado no Brevo |
| `BREVO_FROM_NAME` | não (padrão `AutoGarage`) | Nome do remetente |
| `OUTBOX_BATCH_SIZE` | não (padrão 20) | Linhas por chamada |
| `OUTBOX_MAX_ATTEMPTS` | não (padrão 5) | Tentativas antes de parar de reservar a linha |
| `OUTBOX_LEASE_SECONDS` | não (padrão 300) | Tempo que uma linha reservada fica fora de nova reserva |
| `DB_PORT` | não (padrão 5432) | Porta do banco |
| `DB_NAME` | não (padrão `autogarage`) | Nome do banco |
| `DB_USER` | não (padrão `autogarage_notifier`) | Usuário do banco |

**Saída para a internet.** O Brevo é público, então a função usa `--egress-settings=all-traffic` pelo VPC Access Connector e precisa de Cloud NAT na sub-rede do connector. O timeout é de 300 s.

### Estrutura

```
main.py                         pontos de entrada (auth_customer e auth_employee) e montagem das dependências
src/common/                     leitura de segredos e emissão de JWT, compartilhadas
src/auth_employee/              autenticação de funcionário (credenciais, consulta, caso de uso, HTTP)
src/auth_customer/
├── cpf.py                      formato e dígitos verificadores do CPF
├── tokens.py                   emissão do JWT de cliente
├── customers.py                consulta do cliente ativo pelo CPF (PostgreSQL)
├── service.py                  caso de uso: validar CPF, consultar, emitir token
├── http.py                     contrato HTTP (status e corpo)
├── config.py                   configuração a partir do ambiente
└── secrets.py                  leitura de segredos do Secret Manager
tests/unit/                     regras de CPF, token, caso de uso e HTTP (sem banco)
tests/integration/              consulta real contra PostgreSQL 15 com as migrations do repositório de banco
```

### Testes

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt   # Windows; em Linux/macOS: .venv/bin/pip
.venv/Scripts/python -m pytest                       # Windows; em Linux/macOS: .venv/bin/python -m pytest
```

Os testes de integração sobem um PostgreSQL 15 com o Testcontainers, por isso precisam de Docker. Eles leem as migrations de `DB_MIGRATIONS_DIR`, que por padrão é `../oficina-mecanica-db/migrations`. Se a pasta não existir, esses testes são pulados.

### Testar localmente

Pré-requisitos: Docker (para o banco e para a função). Para os testes automatizados também é preciso Python 3.15.

#### 1. Docker compose (recomendado)

O `docker-compose.yml` sobe o banco e as duas funções juntas: `auth_customer` em `http://localhost:8080` e `auth_employee` em `http://localhost:8081`. Todas usam o mesmo banco, como no compose da API. O banco é construído a partir do repositório `oficina-mecanica-db`, com o schema e os dados de teste. A função usa o `Dockerfile` (a mesma versão de Python do runtime). Não é usado no deploy.

```powershell
$env:DB_REPO_CONTEXT = "../oficina-mecanica-db"
docker compose up --build -d
```

Em Git Bash: `DB_REPO_CONTEXT=../oficina-mecanica-db docker compose up --build -d`.

- Sem `DB_REPO_CONTEXT`, o banco é construído da branch `main` do GitHub. Isso só funciona depois que o `Dockerfile` do repositório de banco estiver na `main`.
- Para testar outra branch do banco: `DB_REPO_CONTEXT=https://github.com/alysonGuimaraes/oficina-mecanica-db.git#feat/local-seed-initdb`.

Confira se subiu. O `db` deve estar `healthy`, e o log deve mostrar `local seed applied`:

```powershell
docker compose ps
docker compose logs db | Select-String "local seed applied"
```

A primeira execução demora, porque constrói as imagens. O banco não publica porta no host.

Login de funcionário, na função `auth_employee` (porta 8081):

```bash
curl -i -X POST http://localhost:8081/ -H "Content-Type: application/json" -d '{"email":"mecanico@autogarage.local","password":"Teste@123"}'
```

Resposta esperada: `200` com `access_token`. Os casos de erro do login de funcionário estão na seção 3.

Chamada de teste, com `curl` (Git Bash, Linux ou macOS):

```bash
curl -i -X POST http://localhost:8080/ -H "Content-Type: application/json" -d '{"cpf":"529.982.247-25"}'
```

| Caso | Requisição | Resultado esperado |
|---|---|---|
| Cliente ativo | `{"cpf":"529.982.247-25"}` | `200` com `access_token` |
| Dígitos verificadores errados | `{"cpf":"529.982.247-26"}` | `401` `invalid_credentials` |
| CPF inexistente | `{"cpf":"123.456.789-09"}` | `401` `invalid_credentials` |
| Cliente inativo | `{"cpf":"390.533.447-05"}` (depois do passo abaixo) | `401` `invalid_credentials` |
| Corpo sem `cpf` | `{}` | `400` `invalid_request` |
| Método `GET` | `curl -i http://localhost:8080/` | `405` `method_not_allowed` |

Clientes do seed local: `52998224725` (ativo), `39053344705` e `11144477735`. Para o caso de cliente inativo, desative o `39053344705` no banco do compose:

```bash
docker compose exec -T db psql -U postgres -d autogarage -c "UPDATE customers SET \"Status\" = 0 WHERE \"Document\" = '39053344705';"
```

Para alterar dados de forma interativa: `docker compose exec db psql -U postgres -d autogarage`. Para reiniciar com dados novos: `docker compose down` seguido de `docker compose up --build -d`.

Para encerrar: `docker compose down`. Isso apaga o banco, porque ele fica em `tmpfs`.

Para conferir o token, decodifique-o com a chave local (`CUSTOMER_JWT_KEY` precisa estar definida no ambiente, com o mesmo valor do compose: `chave-local-de-teste-com-pelo-menos-32-caracteres`):

```powershell
$env:TOKEN = "<access_token retornado>"
.\.venv\Scripts\python -c "import jwt, os; print(jwt.decode(os.environ['TOKEN'], os.environ['CUSTOMER_JWT_KEY'], algorithms=['HS256'], audience='autogarage-customer', issuer='http://localhost:8080'))"
```

#### 2. Testes automatizados

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest tests/unit
.\.venv\Scripts\python -m pytest tests/integration
```

Em Linux ou macOS: `python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`, depois `.venv/bin/python -m pytest tests/unit`.

Os testes unitários não precisam de Docker nem de banco. Os de integração sobem um PostgreSQL 15 com as migrations de `DB_MIGRATIONS_DIR` (padrão `../oficina-mecanica-db/migrations`) e precisam do Docker em execução.

#### 3. Execução direta, sem compose

Use se preferir rodar a função na máquina, fora de container.

Banco local, a partir da imagem do repositório `oficina-mecanica-db`:

```powershell
docker build -t autogarage-db-local ..\oficina-mecanica-db
docker run -d --name autogarage-db-func -p 5433:5432 `
  -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=autogarage `
  -e LOCAL_SEED_PEPPER=compose-test-pepper -e LOCAL_SEED_TEST_PASSWORD=Teste@123 `
  -e LOCAL_SEED_ADMIN_EMAIL=admin@autogarage.local -e LOCAL_SEED_ADMIN_PASSWORD=Admin@123456 `
  autogarage-db-local
```

A porta 5433 do host é usada de propósito: se você tem um PostgreSQL instalado na máquina, ele já ocupa a 5432, e a conexão iria para ele, não para o container.

Função, com os segredos vindos de variáveis de ambiente no formato `env://NOME`. Esse formato só existe para teste local. Na nuvem, a função usa nomes de recursos do Secret Manager:

```powershell
$env:CUSTOMER_TOKEN_ISSUER = "http://localhost:8080"
$env:CUSTOMER_JWT_KEY_SECRET = "env://CUSTOMER_JWT_KEY"
$env:CUSTOMER_JWT_KEY = "chave-local-de-teste-com-pelo-menos-32-caracteres"
$env:DB_HOST = "localhost"
$env:DB_PORT = "5433"
$env:DB_USER = "postgres"
$env:DB_PASSWORD_SECRET = "env://DB_PASSWORD"
$env:DB_PASSWORD = "postgres"
.\.venv\Scripts\python -m functions_framework --target auth_customer --port 8080 --debug
```

Os casos da tabela do passo 1 valem igual. A imagem local não cria o usuário `autogarage_customer_auth`, então a função é testada com `postgres`. Para desativar o cliente inativo: `docker exec autogarage-db-func psql -U postgres -d autogarage -c "UPDATE customers SET \"Status\" = 0 WHERE \"Document\" = '39053344705';"`.

**Login de funcionário (`auth_employee`)**

O compose já sobe a função de funcionário (passo 1). Para rodar fora do compose, use o mesmo banco do passo acima e rode `auth_employee` na porta 8081, em outro terminal:

```powershell
$env:EMPLOYEE_TOKEN_ISSUER = "http://localhost:8081"
$env:EMPLOYEE_JWT_KEY_SECRET = "env://EMPLOYEE_JWT_KEY"
$env:EMPLOYEE_JWT_KEY = "chave-local-funcionario-com-pelo-menos-32-bytes"
$env:PASSWORD_PEPPER_SECRET = "env://PASSWORD_PEPPER"
$env:PASSWORD_PEPPER = "compose-test-pepper"
$env:DB_HOST = "localhost"
$env:DB_PORT = "5433"
$env:DB_USER = "postgres"
$env:DB_PASSWORD_SECRET = "env://DB_PASSWORD"
$env:DB_PASSWORD = "postgres"
.\.venv\Scripts\python -m functions_framework --target auth_employee --port 8081 --debug
```

`PASSWORD_PEPPER` precisa ser o mesmo valor de `LOCAL_SEED_PEPPER` do banco (`compose-test-pepper`). Se for diferente, nenhuma senha do seed é aceita.

Login com o mecânico de teste:

```bash
curl -i -X POST http://localhost:8081/ -H "Content-Type: application/json" -d '{"email":"mecanico@autogarage.local","password":"Teste@123"}'
```

Resposta esperada: `200` com `access_token`, `token_type` = `Bearer` e `expires_in` = 900. Para guardar só o token, em Git Bash com `jq` instalado: `TOKEN=$(curl -s -X POST http://localhost:8081/ -H "Content-Type: application/json" -d '{"email":"mecanico@autogarage.local","password":"Teste@123"}' | jq -r .access_token)`.

| Caso | Corpo | Resultado esperado |
|---|---|---|
| Mecânico ativo | `{"email":"mecanico@autogarage.local","password":"Teste@123"}` | `200` com `access_token` |
| Senha errada | `{"email":"mecanico@autogarage.local","password":"errada"}` | `401` `invalid_credentials` |
| Funcionário inativo | `{"email":"atendente.inativo@autogarage.local","password":"Teste@123"}` | `401` `invalid_credentials` |
| E-mail inexistente | `{"email":"ninguem@autogarage.local","password":"Teste@123"}` | `401` `invalid_credentials` |
| Sem `password` | `{"email":"mecanico@autogarage.local"}` | `400` `invalid_request` |
| Método `GET` | `curl -i http://localhost:8081/` | `405` `method_not_allowed` |

As senhas são de teste local e não valem em nenhum outro ambiente.

Para encerrar: `docker rm -f autogarage-db-func`.

### Deploy

O deploy é feito pelo workflow `deploy-functions.yml` (acionamento manual, escolhendo `auth-customer`, `auth-employee` ou `send-notifications`). Ele roda os testes unitários, implanta a função na região `GCP_REGION` e, nas funções de autenticação, grava a URL da própria função em `CUSTOMER_TOKEN_ISSUER` ou `EMPLOYEE_TOKEN_ISSUER`.

Pré-requisitos, já criados pelos repositórios de infra e de banco:

- a conta de serviço `auth-customer` ou `auth-employee`, o VPC Access Connector `autogarage-connector` e as permissões de `secretAccessor` nos secrets da chave e do pepper (infra);
- os secrets de senha dos usuários `autogarage_customer_auth`, `autogarage_employee_auth` e `autogarage_notifier` (banco);
- para `send-notifications`: a conta de serviço `send-notifications`, o secret `autogarage-db-notifier-password` com acesso da conta, o Cloud NAT na sub-rede do connector e os secrets do GitHub `EMAIL_SENDER_API_KEY` e a variável `EMAIL_SENDER_FROM_EMAIL` (infra e configuração do GitHub).

Depois do deploy, a função de cliente só é chamada pelo Gateway, com token de identidade. Sem acesso público.

### Pendências desta função

- **Permissão do usuário somente leitura:** o `grants.sql` do repositório de banco dá `SELECT` em todas as tabelas. A permissão deve ser restringida a `customers`. Corrigir antes do deploy.
- **Agendamento:** o Cloud Scheduler que chama `send-notifications` a cada minuto ainda não existe. Entra no Terraform do infra, junto com a conta de serviço da função.

## Licença

MIT. Veja [LICENSE](LICENSE).
