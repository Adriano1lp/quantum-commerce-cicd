# Quantum Commerce — capítulo Deploy and CI/CD

MBA AI Engineering · DevOps para AI Engineering · Projeto Integrador Cross

| Item | Link / valor |
|---|---|
| Repositório | https://github.com/Adriano1lp/quantum-commerce-cicd |
| Agente em produção (API) | `https://<AZURE_WEBAPP_NAME>.azurewebsites.net/` |
| Front para consumo | `https://<AZURE_WEBAPP_NAME>.azurewebsites.net/ui` |
| Provider / região / modelo | Azure Web Apps (Linux, Python 3.12, plano B1) · região `<REGIAO>` · Azure OpenAI `<IMPLANTACAO>` |
| Esteira rodando (evidência) | `<link da execução verde do workflow "Aula 6 · Deploy do agente (Azure Web Apps)">` |
| Gate reprovando (evidência) | `<link do PR "DEMO: regressão deliberada em fraude_vendedor">` |
| Pitch (5 min) | `<link do vídeo não listado / gravação do Teams>` |
| Integrantes | `<nomes do grupo>` |

> O agente é o mesmo contrato das outras disciplinas do case: `atendimento.atender(texto)` devolve
> `{"categoria", "documento", "resposta", ...}` — roteador (classificador de chamados) → RAG sobre as
> políticas → sub-agente especialista por categoria. O multiagente LangGraph/CrewAI do grupo entra no
> lugar de `atender()` sem mudar a esteira.

---

## 1. Esteira de CI/CD

```mermaid
flowchart LR
    PR["Pull request<br/>(prompt, política, código, GitOps)"] --> L["Lint + testes unitários<br/>ruff · pytest"]
    L --> E["Testes de comportamento<br/>golden dataset · promptfoo + Ollama qwen2.5:3b"]
    E --> G{"Agent gate<br/>agent_gate.py + limites.yaml<br/>por categoria × camada"}
    G -- reprova --> X["❌ merge bloqueado<br/>(branch protection)"]
    G -- aprova --> M["Revisão CODEOWNERS<br/>merge na main"]
    M --> G2["Gate de novo no merge<br/>(workflow_call)"]
    G2 --> S["Staging<br/>gunicorn no runner · gitops/staging/agents.yaml<br/>smoke test"]
    S --> P["Produção<br/>azure/webapps-deploy · gitops/prod/agents.yaml<br/>smoke test na URL pública"]
    P --> R["Rollout canary<br/>(seção 4)"]
```

| Etapa | Ferramenta | Arquivo |
|---|---|---|
| Gatilho | GitHub Actions (`pull_request`, `push` na `main`) | `.github/workflows/agent-gate.yml`, `deploy-agente-azure.yml` |
| Build / versionamento | Git + GitHub, CODEOWNERS | `.github/CODEOWNERS` |
| Lint | ruff | `pyproject.toml` |
| Testes unitários | pytest (32 testes) | `agente/tests/` |
| Testes de comportamento | promptfoo 0.123.1 + Ollama (`qwen2.5:3b`) no runner | `agente/promptfooconfig.yaml` |
| Agent gate | Python | `agente/agent_gate.py`, `agente/limites.yaml`, `agente/baseline.json` |
| LLM-as-judge (opcional) | promptfoo + juiz | `agente/promptfooconfig-juiz.yaml` |
| Política de configuração | Python + kustomize | `gitops/politicas/verificar.py`, `gitops-pr.yml` |
| Staging | gunicorn/uvicorn no runner, provider simulado | job `staging` |
| Deploy | `azure/webapps-deploy@v3` → Azure Web Apps | job `deploy` |
| Front | HTML + `fetch` servido pela própria API | `agente/front/index.html` (rota `/ui`) |

**Testes de comportamento do agente.** Cada um dos chamados anotados de `agente/golden/chamados.csv` é
avaliado em três camadas, todas determinísticas (rodam em todo PR sem custo):

| Camada | Pergunta | Asserção |
|---|---|---|
| Roteamento | o chamado foi para o sub-agente certo? | `categoria == anotada` |
| Recuperação | o RAG achou a política certa? | `documento == anotado` |
| Resposta | a resposta cita o fato da política (prazo, valor, condição)? | ≥ 50 % dos radicais do trecho anotado |

## 2. Golden dataset e critério do agent gate

- **Dataset:** `agente/golden/chamados.csv` — chamado, categoria, documento de referência e trecho literal da
  resposta correta, 6 por categoria. É o subconjunto que cabe no runner gratuito (~13 min com Ollama em CPU);
  os 200 chamados das disciplinas de dados entram no mesmo arquivo quando o gate usar o Azure OpenAI
  (`LLM_BASE_URL`), e aí os limites abaixo são recalibrados para cima.
- **Pisos por categoria** (`agente/limites.yaml`): cada categoria precisa de **≥ 50 % em cada camada**
  (3 de 6 casos). O piso foi calibrado contra o ruído medido do `qwen2.5:3b`: o mesmo código oscilou até 2 casos
  por categoria entre execuções. Piso mais alto reprovaria PRs que não mudaram nada.
- **Regra de regressão** (`agent_gate.py`): uma categoria que cai **mais de 34 p.p.** (3 ou mais casos) em
  relação à `baseline.json` de produção reprova o PR — **mesmo que a média geral melhore**. A média nunca é
  critério: se `fraude_vendedor` cai de 83 % para 0 % e as outras sobem, o gate bloqueia, porque um erro de
  roteamento em fraude coloca o cliente diante de um golpe sem orientação.
- **Execução que reprova:** `scripts/demonstrar_regressao.sh` abre um PR que remove `fraude_vendedor` do
  prompt do roteador. O job *Testes de comportamento + agent gate* fica vermelho e a proteção da `main`
  (check obrigatório) bloqueia o merge.
- **Override auditado:** o rótulo `override-agent-gate` libera uma exceção, registrada no resumo da execução
  com o número do PR e o autor.

## 3. Repositório GitOps

A pasta `gitops/` é a fonte da verdade do que está ativo em cada ambiente. Mudar um ambiente = PR neste
diretório; o CODEOWNER aprova produção.

```text
gitops/
├── staging/
│   └── agents.yaml          # versão CANDIDATA: prompt v12, decodificação, flags
├── prod/
│   └── agents.yaml          # versão ESTÁVEL: prompt v11, canary_percentual: 10
├── base/agente-suporte/     # manifests Kubernetes comuns (Deployment, Service, ConfigMap)
├── overlays/
│   ├── staging/             # kustomize: namespace agente-staging + inference-config.env
│   └── producao/            # kustomize: 2+ réplicas + inference-config.env de produção
├── apps/                    # Argo CD Applications (auto-sync em staging, sync manual em produção)
└── politicas/verificar.py   # policy-as-code: versão explícita, sem segredo, réplicas, decodificação válida
```

Cada `agents.yaml` declara, por ambiente:

| Bloco | Conteúdo |
|---|---|
| `prompt_versao`, `modelo`, `rag_indice` | versão de prompt, implantação do modelo e índice de políticas — sempre explícitos, nunca `latest` |
| `subagentes.roteador` / `subagentes.especialistas.<categoria>` | prompt versionado (`arquivo@vN`), `temperature`, `top_p`, `max_tokens` de **cada** sub-agente |
| `feature_flags` | `multiagente_ativado`, `juiz_fidelidade_ativo`, `resposta_automatica_email`, `canary_percentual` |

O arquivo não é só documentação: a esteira copia `gitops/<ambiente>/agents.yaml` para o pacote, e o agente
lê dele a versão, a decodificação de cada sub-agente e a flag `multiagente_ativado` (desligada, todo chamado
vai para um humano). `verificar.py` barra no PR um `agents.yaml` sem versão explícita, sem um especialista
por categoria ou com `temperature`/`top_p` fora da faixa. Fraude e artigo proibido usam `temperature: 0.0`
em ambos os ambientes: são as categorias em que uma resposta criativa causa dano.

## 4. Estratégia de rollout — canary aderente por conversa

**Escolha:** agent gate offline → staging → **canary progressivo (5 % → 20 % → 50 % → 100 %) com afinidade
por conversa**, controlado por `feature_flags.canary_percentual` em `gitops/prod/agents.yaml`. O prompt
anterior continua publicado para rollback imediato.

```mermaid
flowchart LR
    C["Chamado / e-mail<br/>do cliente"] --> R{"Roteador de tráfego<br/>hash(id da conversa)"}
    R -- "95 %" --> V11["Prompt v11 (estável)"]
    R -- "5 % → 20 % → 50 %" --> V12["Prompt v12 (canary)"]
    V11 --> O["Observabilidade<br/>por versão"]
    V12 --> O
    O --> D{"Guardrails ok<br/>com amostra mínima?"}
    D -- sim --> A["Avança a fatia<br/>(PR no agents.yaml)"]
    D -- não --> B["Rollback: canary_percentual = 0"]
```

**Por que canary, e não as alternativas:**

- **Blue/green** troca 100 % do tráfego de uma vez: se a v12 errar a política de reembolso, todos os clientes
  recebem a resposta errada antes de alguém perceber. O risco do cenário é justamente o erro que chega a um
  cliente real.
- **Shadow** não arrisca o cliente, mas também não mede o que só aparece com cliente real (CSAT, reabertura,
  escalonamento). Usamos shadow como etapa opcional antes do 5 % quando a mudança é grande (troca de modelo).
- **Canary** limita a exposição a uma fatia pequena, compara v11 × v12 no mesmo período e reverte em
  minutos. A afinidade por conversa (hash do id) evita trocar de prompt no meio de um atendimento.

| Etapa | Mínimo | Avança se | Rollback se |
|---|---|---|---|
| 5 % | 4 h e 50 conversas | guardrails verdes | 1 violação grave de política confirmada |
| 20 % | 8 h | acerto por categoria ≥ estável − 5 p.p. | qualquer categoria abaixo do piso |
| 50 % | 24 h (inclui um pico) | escalonamento para humano ≤ estável + 5 p.p. | erro 5xx > 2 % ou p95 > 1,5× estável |
| 100 % | monitoramento reforçado por 7 dias | — | v11 permanece publicada |

## 5. Book de métricas

### Pipeline de CI/CD

| SLI | Como medir | SLO | Alerta |
|---|---|---|---|
| Disponibilidade da esteira | execuções que terminam sem falha de infraestrutura (runner, Ollama, Azure) ÷ total, 28 dias | ≥ 95 % | < 90 % na semana |
| Latência do feedback do PR | tempo do push até o resultado do agent gate (p95) | ≤ 20 min | p95 > 30 min |
| Lead time de deploy | merge na `main` → smoke test de produção verde (p95) | ≤ 30 min | p95 > 45 min |
| Sucesso do deploy | deploys com smoke test verde ÷ deploys | ≥ 98 % | 2 falhas seguidas |
| Tempo de rollback | detecção → `canary_percentual: 0` aplicado | ≤ 15 min | > 30 min |

### Qualidade do agente (regressão)

| Métrica | Fonte | Limite de bloqueio / alerta |
|---|---|---|
| Acerto por categoria × camada (roteamento, recuperação, resposta) | agent gate, golden dataset | bloqueia < 50 % ou queda > 34 p.p. vs. baseline; alerta queda ≥ 17 p.p. (1 caso) |
| Taxa de "não sei" indevida (resposta encaminha para humano quando a política tinha a resposta) | golden dataset + produção | alerta > 10 % numa categoria; bloqueia > 20 % |
| Fidelidade (resposta não contradiz a política) | LLM-as-judge (`promptfooconfig-juiz.yaml`) | alerta < 66 %; bloqueia com juiz forte (`JUIZ_BLOQUEIA=true`) |
| Escalonamento para humano em produção | logs do agente, por versão | alerta > estável + 5 p.p. |
| Erro e latência do `/chamado` | Azure App Service (Application Insights) | erro 5xx > 2 % ou p95 > 8 s |

## 6. Plano de testes gerado com IA

Os prompts usados para gerar o plano de testes unitários e de eval estão em
[`docs/prompts-plano-de-testes.md`](prompts-plano-de-testes.md), junto do plano resultante e de onde cada
teste está no repositório.

## 7. Como reproduzir

```bash
pip install -r requirements.txt
pytest agente/tests -v                                    # unitários
ollama serve & ollama pull qwen2.5:3b                      # LLM local do gate
npx -y promptfoo@0.123.1 eval -c agente/promptfooconfig.yaml -o resultado-eval.json --no-progress-bar
python agente/agent_gate.py resultado-eval.json            # agent gate
cd agente && LLM_PROVEDOR=simulado uvicorn app:app         # front em http://localhost:8000/ui
```
