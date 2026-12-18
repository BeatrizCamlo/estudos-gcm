"""Portão de segurança do Wormless para a pipeline de CI.

Pede ao Wormless a triagem do repositório e manda cada arquivo suspeito
para o deep-scan. Não precisa de login. A API trata o deep-scan como origem
PIPELINE: os hooks da instância 3 rodam e a decisão vem do VereditoCI.

Sai com código 1 (e falha o job) se algum arquivo for BLOQUEADO ou se a
API não puder ser consultada; REVISAR gera só um aviso.

Variáveis de ambiente:
  WORMLESS_URL     endereço da API, ex.: https://abc.ngrok-free.app
  WORMLESS_EMAIL   (opcional) usuário do Wormless; com ele e a senha, as
  WORMLESS_SENHA   análises ficam no histórico desse usuário
  REPO_URL         URL pública do repositório a analisar
  REFERENCIA       (opcional) branch ou ref a analisar, ex.: refs/pull/12/head;
                   vazia, a API analisa a branch padrão
  GITHUB_STEP_SUMMARY  (opcional) arquivo do resumo do job no GitHub
"""

import json
import os
import sys
import urllib.error
import urllib.request

TIMEOUT_LOGIN = 30
TIMEOUT_TRIAGEM = 120
TIMEOUT_DEEP_SCAN = 300


def obrigatoria(nome):
    valor = os.environ.get(nome, "").strip()
    if not valor:
        print(f"::error::Variável {nome} não configurada. "
              "Cadastre-a em Settings > Secrets and variables > Actions.")
        sys.exit(1)
    return valor


def chamar(base, caminho, corpo, token=None, timeout=60):
    cabecalhos = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        # Evita a página de aviso do ngrok gratuito; outros hosts ignoram.
        "ngrok-skip-browser-warning": "true",
    }
    if token:
        cabecalhos["Authorization"] = f"Bearer {token}"
    requisicao = urllib.request.Request(
        base + caminho,
        data=json.dumps(corpo).encode("utf-8"),
        headers=cabecalhos,
        method="POST",
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=timeout) as resposta:
            return json.loads(resposta.read().decode("utf-8") or "null")
    except urllib.error.HTTPError as erro:
        detalhe = erro.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"{caminho} respondeu HTTP {erro.code}: {detalhe}") from None
    except (urllib.error.URLError, TimeoutError) as erro:
        raise RuntimeError(f"Não foi possível acessar {base}{caminho}: {erro}") from None


def main():
    base = obrigatoria("WORMLESS_URL").rstrip("/")
    email = os.environ.get("WORMLESS_EMAIL", "").strip()
    senha = os.environ.get("WORMLESS_SENHA", "")
    repo = obrigatoria("REPO_URL")
    referencia = os.environ.get("REFERENCIA", "").strip() or None

    try:
        token = None
        if email and senha:
            login = chamar(base, "/auth/login",
                           {"email": email, "password": senha}, timeout=TIMEOUT_LOGIN)
            token = (login or {}).get("token")
            if not token:
                raise RuntimeError("O login não devolveu um token.")

        suspeitos = chamar(base, "/sandbox/repositorio/triagem",
                           {"url": repo, "referencia": referencia},
                           token=token, timeout=TIMEOUT_TRIAGEM) or []
        alvo = referencia or "branch padrão"
        print(f"Triagem de {repo} ({alvo}): {len(suspeitos)} arquivo(s) suspeito(s).")

        resultados = []
        for suspeito in suspeitos:
            caminho = suspeito.get("caminho") or suspeito.get("nome")
            print(f"Deep-scan: {caminho} ({suspeito.get('motivoSuspeita')})")
            analise = chamar(base, "/sandbox/repositorio/deep-scan",
                             {"url": repo, "caminhoArquivo": caminho,
                              "referencia": referencia},
                             token=token, timeout=TIMEOUT_DEEP_SCAN)
            resultados.append((caminho, suspeito.get("motivoSuspeita"), analise))
    except RuntimeError as erro:
        print(f"::error::Wormless: {erro}")
        sys.exit(1)

    bloqueados = 0
    linhas = []
    for caminho, motivo, analise in resultados:
        veredito = analise.get("veredito") or analise.get("status") or "?"
        severidade = analise.get("severidade") or "-"
        justificativa = analise.get("justificativaVeredito") or ""
        print(f"  {caminho}: {veredito} (severidade {severidade}) {justificativa}")
        for achado in analise.get("achados") or []:
            print(f"    - [{achado.get('severidade')}] {achado.get('teste')}: "
                  f"{achado.get('descricao')}")

        if veredito == "BLOQUEADO":
            bloqueados += 1
            print(f"::error file={caminho}::Wormless bloqueou o arquivo: {justificativa}")
        elif veredito == "REVISAR":
            print(f"::warning file={caminho}::Wormless pede revisão: {justificativa}")

        linhas.append(f"| `{caminho}` | {motivo or '-'} | **{veredito}** | {severidade} "
                      f"| {analise.get('analiseId', '-')} |")

    escrever_resumo(resultados, linhas, bloqueados)

    if bloqueados:
        print(f"Wormless bloqueou {bloqueados} arquivo(s). O build foi barrado.")
        sys.exit(1)
    print("Wormless: nenhum arquivo bloqueado.")


def escrever_resumo(resultados, linhas, bloqueados):
    destino = os.environ.get("GITHUB_STEP_SUMMARY")
    if not destino:
        return
    with open(destino, "a", encoding="utf-8") as resumo:
        resumo.write("## Wormless: portão de segurança\n\n")
        if not resultados:
            resumo.write("A triagem não encontrou arquivos suspeitos.\n")
            return
        resumo.write("| Arquivo | Motivo da triagem | Veredito | Severidade | Análise |\n")
        resumo.write("|---|---|---|---|---|\n")
        resumo.write("\n".join(linhas) + "\n\n")
        resumo.write(f"**{bloqueados} bloqueado(s)** de {len(resultados)} analisado(s).\n")


if __name__ == "__main__":
    main()
