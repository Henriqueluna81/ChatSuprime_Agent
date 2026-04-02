# TeleConnect — Evolution API (Infraestrutura Docker)

Este módulo sobe a **Evolution API** com seu banco de dados PostgreSQL e cache Redis,
tudo via Docker Compose. Essa é a camada que conecta o sistema ao WhatsApp.

> **Nota:** O banco PostgreSQL aqui (`evolution-postgres`) é **exclusivo da Evolution API**.
> O banco de negócios do projeto (clientes, faturas, chamados) está no **Supabase**
> e será integrado em uma etapa futura.

---

## Pré-requisitos

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado e **rodando**
- Git (opcional)

---

## Como subir a Evolution API

```bash
# 1. Entrar na pasta do projeto
cd teleconnect

# 2. Antes de subir, abrir .env.evolution e trocar o valor de:
#    AUTHENTICATION_API_KEY=TROQUE_POR_UMA_CHAVE_FORTE_AQUI
#    por uma chave real (pode gerar uma em: https://passwords-generator.org/)

# 3. Subir os containers
docker compose up -d

# 4. Verificar se subiram corretamente
docker ps

# 5. Ver logs da Evolution API
docker logs evolution_api -f
```

---

## Como acessar após subir

| Recurso | URL | Descrição |
|---------|-----|-----------|
| **API** | http://localhost:8080 | Retorna um JSON com informações da versão |
| **Manager** | http://localhost:8080/manager | Interface visual para criar instâncias, conectar WhatsApp e configurar webhooks |

---

## Como criar a primeira instância WhatsApp

1. Acessar http://localhost:8080/manager
2. Inserir a `AUTHENTICATION_API_KEY` definida no `.env.evolution`
3. Clicar em **"Nova Instância"**
4. Dar um nome no formato: `slug-do-provedor` (ex: `netfibra-recife`)
5. Escolher tipo de conexão: **Baileys** (WhatsApp comum, gratuito)
6. Clicar em conectar e escanear o QR Code com o celular

> **Importante:** A Evolution usa a biblioteca **Baileys** por baixo, que funciona como
> um WhatsApp Web simulado. Não é a API oficial do Meta. É gratuita e open-source.

---

## Como parar os containers

```bash
docker compose down
```

## Como parar e apagar todos os dados (reset completo)

```bash
docker compose down -v
# O -v remove os volumes — apaga banco e sessões do WhatsApp
# Só use se quiser começar do zero
```

> ⚠️ **Cuidado com o `-v`!** O volume `evolution_instances` armazena a sessão do
> WhatsApp conectado. Se for deletado, todos os números precisarão escanear
> o QR Code novamente.

---

## Arquitetura dos serviços

```
┌──────────────────────────────────────────────────┐
│                teleconnect_net                   │
│                                                  │
│  ┌──────────────┐                                │
│  │ evolution-api │ ◄── porta 8080 (exposta)      │
│  │  (v2.1.1)    │                                │
│  └──┬───────┬───┘                                │
│     │       │                                    │
│     ▼       ▼                                    │
│  ┌──────┐ ┌───────────────────┐                  │
│  │ Redis│ │ PostgreSQL 16     │                  │
│  │  7   │ │ (exclusivo Evol.) │                  │
│  └──────┘ └───────────────────┘                  │
│  (interno) (interno — sem porta exposta)         │
└──────────────────────────────────────────────────┘
```

---

## Próximos passos (etapas futuras)

- [ ] Agente IA em Python (FastAPI + LangChain) conectado à Evolution via webhook
- [ ] Integração com Supabase (banco de negócios: clientes, faturas, chamados)
- [ ] Dashboard ERP (React + TypeScript + Supabase)
- [ ] Nginx + SSL para produção
