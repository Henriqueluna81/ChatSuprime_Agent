# 🚀 TeleConnect — Agente IA WhatsApp para ISPs

Agente inteligente de atendimento ao cliente via WhatsApp para provedores de internet (ISPs).
Recebe mensagens da Evolution API, processa com IA (GPT-4o mini) e responde automaticamente.

## 📋 Arquitetura

```
WhatsApp → Evolution API → Webhook → Pipeline de Segurança → Agente IA → Resposta
```

### Pipeline de Segurança (5 camadas)
1. **Rate Limiter** — Controle de flood por janelas de tempo
2. **Registration Check** — Verifica se o número é de um cliente cadastrado
3. **Guardrails** — Bloqueia prompt injection e linguagem abusiva
4. **Session Timeout** — Reseta sessões inativas (30 min)
5. **PIN Auth** — Autenticação por PIN de 6 dígitos (bcrypt)

### Tools da Clara (Assistente IA)
| Tool | Descrição |
|------|-----------|
| `get_client_info` | Consulta dados do cliente, plano e sinal |
| `get_invoices` | Lista últimas 6 faturas com código PIX |
| `create_repair_ticket` | Abre chamado de reparo com SLA |
| `get_ticket_status` | Consulta status do chamado mais recente |
| `request_trust_unlock` | Solicita desbloqueio por confiança |
| `request_speed_upgrade` | Solicita upgrade de velocidade |
| `request_cancellation` | Registra pedido de cancelamento |

---

## 📁 Estrutura de Pastas

```
agent/
├── main.py                         # FastAPI app: registro de rotas e startup
├── config.py                       # Leitura centralizada de env vars
├── requirements.txt                # Dependências Python
├── Dockerfile                      # Container do agente
├── .env.example                    # Modelo de variáveis de ambiente
├── .gitignore                      # Arquivos ignorados pelo Git
│
├── api/
│   └── webhook.py                  # POST /webhook/messages
│
├── core/
│   ├── database.py                 # Singleton Supabase (service_role)
│   └── evolution_client.py         # Cliente HTTP async p/ Evolution API
│
├── agent/
│   ├── telecom_agent.py            # Agente LangChain (Clara)
│   └── session_manager.py          # Gerência de sessão no Supabase
│
├── security/
│   ├── rate_limiter.py             # Controle de flood
│   ├── registration_check.py      # Verificação de cadastro
│   ├── authenticator.py            # Autenticação PIN (bcrypt)
│   └── guardrails.py               # Prompt injection + abuso
│
├── pipeline/
│   └── message_processor.py        # Orquestra as 5 camadas
│
└── tools/
    ├── client_tools.py             # get_client_info
    ├── invoice_tools.py            # get_invoices
    ├── ticket_tools.py             # create/get tickets
    ├── unlock_tools.py             # desbloqueio de confiança
    ├── upgrade_tools.py            # upgrade de velocidade
    └── cancellation_tools.py       # cancelamento
```

---

## 🐳 Como Rodar com Docker

### 1. Configurar variáveis de ambiente do agente

```bash
cd teleconnect/agent
cp .env.example .env
```

Edite o arquivo `agent/.env` com suas credenciais:

```env
SUPABASE_URL=https://seu-projeto.supabase.co
SUPABASE_SERVICE_KEY=eyJhbGciOiJIUzI1NiIs...
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
EVOLUTION_API_URL=http://evolution_api:8080
EVOLUTION_API_KEY=swD9jHCkSZAsVueg
PORT=8000
ENVIRONMENT=development
```

> **Nota:** A `EVOLUTION_API_KEY` deve ser a mesma configurada no `.env.evolution`
> (campo `AUTHENTICATION_API_KEY`). O `EVOLUTION_API_URL` usa o nome do container
> Docker (`evolution_api`) em vez de `localhost` porque estão na mesma rede Docker.

### 2. Subir todos os containers

```bash
cd teleconnect
docker-compose up -d --build
```

Isso vai subir:
- **evolution_api** na porta `8080`
- **evolution_postgres** (banco interno da Evolution)
- **evolution_redis** (cache da Evolution)
- **teleconnect_agent** na porta `8000`

### 3. Verificar se está rodando

```bash
# Health check do agente
curl http://localhost:8000/health

# Resposta esperada:
# {"status":"ok","service":"teleconnect-agent"}

# Logs do agente
docker logs -f teleconnect_agent
```

---

## 🔗 Configurar Webhook na Evolution API

Após o agente estar rodando, configure o webhook na Evolution API para encaminhar
mensagens para o agente.

### Via API (recomendado)

```bash
curl -X POST "http://localhost:8080/webhook/set/SUA_INSTANCIA" \
  -H "apikey: swD9jHCkSZAsVueg" \
  -H "Content-Type: application/json" \
  -d '{
    "webhook": {
      "enabled": true,
      "url": "http://teleconnect_agent:8000/webhook/messages",
      "webhookByEvents": false,
      "webhookBase64": false,
      "events": ["MESSAGES_UPSERT"]
    }
  }'
```

> **Importante:** A URL do webhook aponta para o nome do container Docker
> (`teleconnect_agent`) porque ambos estão na mesma rede Docker (`teleconnect_net`).

### Verificar webhook configurado

```bash
curl "http://localhost:8080/webhook/find/SUA_INSTANCIA" \
  -H "apikey: swD9jHCkSZAsVueg"
```

---

## 🔧 Desenvolvimento Local (sem Docker)

### 1. Criar ambiente virtual

```bash
cd teleconnect/agent
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux/Mac
```

### 2. Instalar dependências

```bash
pip install -r requirements.txt
```

### 3. Configurar .env

```bash
cp .env.example .env
# Editar .env com suas credenciais
# IMPORTANTE: mude EVOLUTION_API_URL para http://localhost:8080
```

### 4. Rodar

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

---

## 📊 Tabelas do Supabase Utilizadas

| Tabela | Uso |
|--------|-----|
| `providers` | Identificar provedor por slug (instanceName) |
| `clients` | Cadastro de clientes + `auth_setup_done` |
| `contracts` | Contratos ativos (JOIN com plans) |
| `plans` | Planos de internet |
| `invoices` | Faturas e códigos PIX |
| `service_tickets` | Chamados de reparo/upgrade/cancelamento |
| `trust_unlock_requests` | Desbloqueios por confiança |
| `speed_upgrade_requests` | Solicitações de upgrade |
| `cancellation_requests` | Solicitações de cancelamento |
| `whatsapp_conversations` | Sessões de conversa e `session_state` |
| `whatsapp_messages` | Histórico de mensagens |
| `client_auth` | PIN hash (bcrypt) e controle de bloqueio |
| `security_events` | Log de eventos de segurança |
| `rate_limit_log` | Registro de mensagens para rate limiting |

---

## ⚡ Stack Técnica

- **Python 3.12** + **FastAPI** (async nativo)
- **LangChain** + **OpenAI GPT-4o mini** (agente com tools)
- **Supabase** (banco de dados PostgreSQL gerenciado)
- **Evolution API** (gateway WhatsApp)
- **bcrypt** (hash seguro de PINs)
- **loguru** (logs estruturados)
- **httpx** (HTTP client async)
