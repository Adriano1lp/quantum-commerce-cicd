#!/usr/bin/env bash
# Demonstra o agent gate REPROVANDO uma regressão deliberada (entregável 2).
#
#   scripts/demonstrar_regressao.sh
#
# Abre um PR que apaga a linha de fraude_vendedor do prompt do roteador: os chamados dessa categoria
# passam a ser roteados errado, a categoria cai abaixo do piso e regride em relação à baseline — o gate
# reprova e o merge fica bloqueado, MESMO que as outras categorias continuem iguais. Não faça merge deste PR.
set -euo pipefail

RAMO="demo/regressao-fraude-vendedor"
git switch -c "$RAMO"
# remove a linha "- fraude_vendedor: ..." e a continuação indentada logo abaixo dela
python - <<'PY'
from pathlib import Path

p = Path("agente/prompts/roteador.txt")
linhas = p.read_text(encoding="utf-8").splitlines(keepends=True)
saida, pulando = [], False
for linha in linhas:
    if linha.startswith("- fraude_vendedor:"):
        pulando = True
        continue
    if pulando and linha.startswith("  "):
        continue
    pulando = False
    saida.append(linha)
p.write_text("".join(saida), encoding="utf-8")
PY
git commit -am "demo: remove fraude_vendedor do roteador (regressão deliberada — NÃO fazer merge)"
git push -u origin "$RAMO"
gh pr create --title "DEMO: regressão deliberada em fraude_vendedor (o gate deve reprovar)" --body \
"Regressão **deliberada** para demonstrar o agent gate bloqueando o merge.

Remove a categoria \`fraude_vendedor\` do prompt do roteador. Esperado: o job *Testes de comportamento + agent gate*
reprova com \`fraude_vendedor/roteamento\` abaixo do piso e regredindo em relação à baseline — mesmo com as demais
categorias estáveis. **Não fazer merge.**"
git switch main
