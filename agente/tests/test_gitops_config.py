"""O agente obedece ao agents.yaml do GitOps (decodificação por sub-agente e feature flags)."""

import sys
from pathlib import Path

import yaml

import atendimento
import llm

GITOPS = Path(__file__).parents[2] / "gitops"
sys.path.insert(0, str(GITOPS / "politicas"))
import verificar  # noqa: E402


def _config(multiagente: bool) -> dict:
    return {
        "subagentes": {
            "roteador": {"temperature": 0.0, "top_p": 1.0, "max_tokens": 30},
            "especialistas": {"entrega": {"temperature": 0.3, "top_p": 0.8, "max_tokens": 99}},
        },
        "feature_flags": {"multiagente_ativado": multiagente},
    }


def test_especialista_usa_a_decodificacao_do_ambiente(monkeypatch):
    chamadas = []

    def falso(prompt, **kwargs):
        chamadas.append(kwargs)
        return '{"categoria": "entrega"}' if "Responda APENAS com JSON" in prompt else "ok"

    monkeypatch.setattr(atendimento, "config_agentes", lambda: _config(True))
    monkeypatch.setattr(llm, "completar", falso)
    atendimento.atender("meu pedido atrasou")
    assert chamadas[0] == {"temperatura": 0.0, "max_tokens": 30, "top_p": 1.0}
    assert chamadas[1] == {"temperatura": 0.3, "max_tokens": 99, "top_p": 0.8}


def test_flag_multiagente_desligada_encaminha_para_humano(monkeypatch):
    monkeypatch.setattr(atendimento, "config_agentes", lambda: _config(False))
    monkeypatch.setattr(llm, "completar", lambda *a, **k: '{"categoria": "entrega"}')
    assert "atendente humano" in atendimento.atender("meu pedido atrasou")["resposta"]


def test_agents_yaml_de_staging_e_prod_passam_nas_politicas():
    for ambiente in verificar.AMBIENTES_AGENTES:
        config = yaml.safe_load((GITOPS / ambiente / "agents.yaml").read_text(encoding="utf-8"))
        assert verificar.verificar_agentes(ambiente, config) == []


def test_politica_barra_versao_latest_e_temperatura_invalida():
    config = yaml.safe_load((GITOPS / "prod" / "agents.yaml").read_text(encoding="utf-8"))
    config["prompt_versao"] = "latest"
    config["subagentes"]["roteador"]["temperature"] = 1.5
    erros = verificar.verificar_agentes("prod", config)
    assert any("latest" in e for e in erros) and any("roteador" in e for e in erros)
