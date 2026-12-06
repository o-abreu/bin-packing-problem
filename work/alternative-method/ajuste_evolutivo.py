"""Ajuste do tamanho da população e da estagnação do algoritmo evolutivo.

Compara quatro configurações nas três instâncias com menos sementes no ótimo
na rodada inicial (população 30, data/results/evolutivo_metrics_pop30.csv).
Grava uma linha por execução em data/results/ajuste_evolutivo.csv e imprime
o resumo.
"""
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter

import pandas as pd

from evolutivo import (DADOS, PARAMETROS, SEMENTES, Instancia, algoritmo_evolutivo,
                       carregar_dados, custo_total)


# Base do ajuste: o plano inicial (população 30). O limite de tempo sobe para
# 120 s para não cortar as configurações maiores; a parada é por estagnação.
BASE = dict(PARAMETROS, tamanho_populacao=30, tempo_max_s=120)
CONFIGURACOES = {
    "pop 30, estag 50 (plano)": {},
    "pop 60, estag 50": {"tamanho_populacao": 60},
    "pop 30, estag 150": {"max_geracoes_sem_melhora": 150, "max_geracoes": 600},
    "pop 60, estag 150": {"tamanho_populacao": 60, "max_geracoes_sem_melhora": 150,
                          "max_geracoes": 600},
}
INSTANCIAS = ["City_26_2022-04-06", "City_58_2022-04-06", "City_19_2022-04-05"]


def executar(tarefa):
    nome, rotulo, semente = tarefa
    instancias, grupos, frota = carregar_dados()
    inst = Instancia(instancias.loc[nome], grupos.loc[grupos["instance"] == nome], frota)
    parametros = dict(BASE, **CONFIGURACOES[rotulo])

    inicio = perf_counter()
    solucao, geracoes, avaliacoes, motivo = algoritmo_evolutivo(inst, semente, parametros)
    return {"instancia": nome, "configuracao": rotulo, "semente": semente,
            "custo_evolutivo": custo_total(solucao), "tempo_s": perf_counter() - inicio,
            "geracoes": geracoes, "avaliacoes": avaliacoes, "parada": motivo}


def main():
    metricas = pd.read_csv(DADOS / "results" / "solver_metrics.csv")
    otimos = metricas.query("solver == 'Gurobi' and status == 'Optimal'").set_index("instance")

    tarefas = [(n, r, s) for n in INSTANCIAS for r in CONFIGURACOES for s in SEMENTES]
    with ProcessPoolExecutor(max_workers=2) as executor:
        resultados = pd.DataFrame(list(executor.map(executar, tarefas)))

    resultados["custo_otimo"] = resultados["instancia"].map(otimos["objetivo"].astype(float))
    resultados["gap_pct"] = (100 * (resultados["custo_evolutivo"] - resultados["custo_otimo"])
                             / resultados["custo_otimo"])
    resultados.to_csv(DADOS / "results" / "ajuste_evolutivo.csv", index=False)

    resumo = resultados.groupby(["instancia", "configuracao"], sort=False).agg(
        sementes_no_otimo=("gap_pct", lambda g: int((g.abs() < 1e-6).sum())),
        gap_medio_pct=("gap_pct", "mean"),
        tempo_medio_s=("tempo_s", "mean"),
    )
    print(resumo.round(3).to_string())
    print(f"Motivos de parada: {resultados['parada'].value_counts().to_dict()}")


if __name__ == "__main__":
    main()
