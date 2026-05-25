# Improvements (MVP Review)

## Top 10 pontos fracos encontrados
1. Webhooks aceitavam payloads muito soltos (validacao fraca por canal).
2. Sem idempotencia: retries do provedor poderiam duplicar mensagens.
3. Clients externos eram stubs sem timeout/retry padrao.
4. Ausencia de rate limit simples por contact_id.
5. Endpoints admin nao tinham detalhes de conversas/mensagens.
6. Frontend sem loading, toasts e validacao de formularios.
7. Tester de webhook sem request/response visiveis.
8. Health endpoint sem versao e readiness com pouco contexto.
9. Exportacao/operacao admin sem facilidades (CSV/JSON).
10. Observabilidade limitada a logs sem granularidade por operacao admin.

## Melhorias P0
- Validacao mais forte de payloads (WhatsApp/Evolution e Instagram oficial).
- Idempotencia basica por `external_message_id`.
- Timeouts + retries com httpx nos clients.
- Erros tipados por integracao (EvolutionSendError, InstagramSendError).
- Rate limit simples por contact_id (in-memory + TTL).
- UX admin: loading, toasts, validacao e feedback claro.
- Conversas com detalhes (ultima mensagem, status e thread).
- Webhook tester com request/response e copiar payload.

## Melhorias P1
- Pause/Resume automacao por conversa.
- Mensagem manual via admin (envia via canal e registra no DB).
- Exportacao de conversas (CSV/JSON simples).
- Health com versionamento.
- Filtros no admin (status/canal) e persistencia de API base e company.

## Melhorias P2 (sugestoes)
- Idempotencia por constraint no banco (unique por company/channel/external_message_id).
- Outbox + retries assincronos para envio de mensagens.
- RBAC e auth real com tokens por tenant.
- Auditoria de alteracoes em templates e settings.
- Tracing distribuido e metricas (latencia por canal).

## Quick wins
- Botao copiar payload do webhook tester.
- Toasts de sucesso/erro.
- Salvamento automatico de API base e company id.
- Exportacao CSV para suporte.

## Riscos
- Rate limit in-memory nao funciona bem em multi-instancia.
- Idempotencia sem constraint pode falhar em concorrencia pesada.
- Stubs de integracao podem mascarar erros reais se nao configurados.
- Export CSV com dados sensiveis precisa controle de acesso.
