# Plano de testes gerado com IA — prompts utilizados

Ferramenta: Claude (Claude Code, modelo Claude Opus), com o repositório aberto como contexto.
Os prompts abaixo foram usados na ordem; o plano resultante está no fim, com o arquivo onde cada teste está.

## Prompt 1 — plano de testes unitários

```text
Você é engenheiro de qualidade de um time de AI Engineering. Contexto: o repositório tem um agente de
atendimento da Quantum Commerce (marketplace) em agente/: atendimento.py (roteador LLM → RAG por palavras
sobre agente/politicas/*.md → especialista LLM), llm.py (provedores openai/bedrock/simulado), app.py
(FastAPI: GET /, POST /chamado, GET /ui) e agent_gate.py (decide se a mudança vai para produção).
A configuração de cada ambiente vem de gitops/<ambiente>/agents.yaml (versão de prompt, temperature/top_p/
max_tokens por sub-agente, feature flags).

Gere um plano de testes UNITÁRIOS em pytest que:
1. não chame nenhum LLM real (use o provedor "simulado" ou monkeypatch em llm.completar);
2. cubra: parsing da saída do roteador (JSON sujo, categoria inválida → "indefinida"), recuperação do
   documento certo, contrato do dicionário devolvido por atender(), a API (saúde, /chamado, /ui),
   o cálculo de taxas por categoria do agent gate, a regra "categoria piora mesmo com média melhor",
   a tolerância de ruído (2 casos a menos não reprova, 3 reprova), e a leitura do agents.yaml (decodificação por sub-agente e flag
   multiagente_ativado);
3. valide os agents.yaml de staging e produção com as regras de policy-as-code (versão explícita,
   um especialista por categoria, temperature em [0,1], top_p em (0,1]).
Devolva uma tabela: caso de teste | o que prova | arquivo de teste. Depois escreva os testes que faltam.
```

## Prompt 2 — plano de eval (testes de comportamento do agente)

```text
Agora o plano de EVAL do mesmo agente, para rodar a cada pull request no GitHub Actions com Ollama
(qwen2.5:3b, CPU, sem custo). Dataset: agente/golden/chamados.csv com colunas chamado, categoria,
documento, trecho (trecho literal da resposta correta), 6 casos por categoria em 6 categorias.

Requisitos:
1. Medir separadamente três camadas: roteamento (categoria), recuperação (documento) e resposta
   (a resposta cita o fato da política). Tudo determinístico, sem LLM-as-judge no caminho bloqueante.
2. Agregar POR CATEGORIA, nunca só a média: proponha pisos por categoria e uma regra de regressão contra
   a baseline de produção que reprove quando uma categoria piora mesmo que a média geral melhore.
3. Considere o ruído do modelo pequeno: o mesmo código oscila até 2 casos por categoria entre execuções.
   Proponha piso e tolerância que não reprovem um PR sem mudança e que peguem a perda de uma categoria.
4. Proponha um caso de regressão DELIBERADA para demonstrar o gate reprovando.
5. Liste o que este eval NÃO pega e como cobrir (ex.: resposta que contradiz a política → juiz opcional).
Formato: promptfooconfig.yaml + limites.yaml + justificativa curta de cada limite.
```

## Prompt 3 — revisão do plano

```text
Revise o plano de testes unitários e de eval acima como um revisor cético. Aponte: casos que passam por
acaso, asserções que não provam o que dizem, dependência de rede escondida, e limiares que reprovariam
um PR sem mudança. Sugira só correções que mudam o resultado.
```

## Plano resultante

### Unitários (`pytest agente/tests`, rodam no job "Lint e testes unitários")

| Caso | O que prova | Arquivo |
|---|---|---|
| saída do roteador com texto em volta do JSON | o parser extrai a categoria mesmo com lixo | `test_atendimento.py` |
| categoria fora da lista | vira `indefinida`, nunca uma categoria inventada | `test_atendimento.py` |
| recuperação por categoria | o RAG devolve a política certa | `test_atendimento.py` |
| contrato de `atender()` | devolve categoria, documento, resposta, versão e modelo | `test_atendimento.py` |
| `GET /` e `POST /chamado` | API de produção responde (provedor simulado) | `test_app.py` |
| `GET /ui` | o front é servido e chama `./chamado` | `test_app.py` |
| taxas por categoria | o gate calcula acerto por categoria × camada | `test_agent_gate.py` |
| regressão de uma categoria com média melhor | o gate reprova | `test_agent_gate.py` |
| 2 casos a menos × 3 casos a menos | ruído não reprova; perda real reprova | `test_agent_gate.py` |
| erro de execução do LLM | conta como reprovado, não como acerto | `test_agent_gate.py` |
| decodificação por sub-agente | roteador e especialista usam `temperature`/`top_p`/`max_tokens` do `agents.yaml` | `test_gitops_config.py` |
| `multiagente_ativado: false` | o chamado vai para um humano | `test_gitops_config.py` |
| `agents.yaml` de staging e prod | passam na policy-as-code | `test_gitops_config.py` |
| `prompt_versao: latest` / temperature 1.5 | a policy barra | `test_gitops_config.py` |

### Eval (`promptfoo` + `agent_gate.py`, job "Testes de comportamento + agent gate")

| Item | Decisão |
|---|---|
| Camadas | roteamento, recuperação, resposta — asserções em `agente/promptfooconfig.yaml` |
| Agregação | por categoria × camada (`agent_gate.py`) |
| Piso | 50 % por categoria e camada (`limites.yaml`) |
| Regressão | queda > 34 p.p. contra `baseline.json` reprova, mesmo com média melhor |
| Ruído | `seed` fixo, `temperature 0` no gate e tolerância de 2 casos |
| Regressão deliberada | `scripts/demonstrar_regressao.sh` remove `fraude_vendedor` do roteador |
| Fora do alcance | resposta que contradiz a política → juiz opcional `promptfooconfig-juiz.yaml` |
