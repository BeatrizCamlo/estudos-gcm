# estudos-gcm

## Portão de segurança com o Wormless

O workflow `.github/workflows/wormless.yml` roda a cada push e pull request na `main` (e manualmente, pela aba Actions). Ele chama a API do [Wormless](https://github.com/wormless-framework/wormless-api) como pipeline de CI/CD (instância 3):

1. pede a triagem do repositório, que lista arquivos suspeitos (`.exe`, `.zip`, `.doc`, `.pdf`, `.sh`, chaves privadas);
2. manda cada arquivo suspeito para o deep-scan;
3. falha o build se algum veredito for `BLOQUEADO`. `REVISAR` só gera um aviso.

O resultado aparece no resumo do job, na aba Actions.

### Configuração

Em **Settings > Secrets and variables > Actions**, aba **Secrets**, cadastre:

| Secret | Valor |
|---|---|
| `WORMLESS_URL` | Endereço público da API, ex.: `https://abc123.ngrok-free.app` |

Não é preciso login. Opcionalmente, cadastre também `WORMLESS_EMAIL` e `WORMLESS_SENHA` de um usuário do Wormless para que as análises apareçam no histórico dele.

A API precisa estar acessível pela internet: os runners do GitHub não alcançam `localhost`. Para testes, exponha a API local com um túnel (ex.: `ngrok http 8080`).

### Limitações

- O repositório precisa ser público: a API clona sem credenciais.
- Em pull request, o Wormless analisa o commit do PR (`refs/pull/N/head`); em push, a branch que recebeu o push. Isso exige a API com suporte ao campo `referencia`; versões antigas ignoram o campo e analisam a branch padrão.
