import argparse
from time import perf_counter

import pandas as pd

from construtiva import DADOS, decodificar, ordem_ffd, tipo_para_carga


def tentar_transferencia(solucao, origem, destino, pacote, por_grupo, tipos, distancia):
    """Move um pacote entre cargas distintas. Retorna a vizinha ou None se inviável."""
    if origem == destino:
        raise ValueError("Escolha dois caminhões distintos.")

    # Trabalhamos em cópias para poder comparar a vizinha com a solução atual.
    carga_origem = solucao[origem][0].copy()
    carga_origem.remove(pacote)
    carga_destino = solucao[destino][0] + [pacote]

    tipo_destino = tipo_para_carga(carga_destino, por_grupo, tipos, distancia)
    if tipo_destino is None:
        return None

    vizinha = solucao.copy()
    vizinha[destino] = (carga_destino, tipo_destino.truck_type,
                        tipo_destino.cost_per_km * distancia)

    if carga_origem:
        tipo_origem = tipo_para_carga(carga_origem, por_grupo, tipos, distancia)
        vizinha[origem] = (carga_origem, tipo_origem.truck_type,
                           tipo_origem.cost_per_km * distancia)
    else:
        vizinha.pop(origem)
    return vizinha


def custo_total(solucao):
    return sum(custo for _, _, custo in solucao)


def tentar_esvaziar(solucao, origem, por_grupo, tipos, distancia):
    """Redistribui a carga da origem, escolhendo o menor acréscimo de custo por pacote."""
    restantes = solucao.copy()
    pacotes, _, _ = restantes.pop(origem)
    for pacote in pacotes:
        melhor_destino = None
        menor_acrescimo = float("inf")
        for destino, (carga, _, custo) in enumerate(restantes):
            nova_carga = carga + [pacote]
            tipo = tipo_para_carga(nova_carga, por_grupo, tipos, distancia)
            if tipo is None:
                continue
            novo_custo = tipo.cost_per_km * distancia
            acrescimo = novo_custo - custo
            if acrescimo < menor_acrescimo - 1e-9:
                menor_acrescimo = acrescimo
                melhor_destino = destino
                melhor_carga = (nova_carga, tipo.truck_type, novo_custo)
        if melhor_destino is None:
            return None
        restantes[melhor_destino] = melhor_carga
    return restantes


def transferencias_com_melhoria(atual, por_grupo, tipos, distancia):
    """Gera as vizinhas viáveis de custo menor, na mesma ordem para as duas buscas."""
    custo_atual = custo_total(atual)
    for origem, (pacotes, _, _) in enumerate(atual):
        for destino in range(len(atual)):
            if origem == destino:
                continue
            for pacote in pacotes:
                vizinha = tentar_transferencia(
                    atual, origem, destino, pacote, por_grupo, tipos, distancia
                )
                if vizinha is not None and custo_total(vizinha) < custo_atual - 1e-9:
                    yield vizinha


def vizinhas_com_melhoria(atual, por_grupo, tipos, distancia):
    yield from transferencias_com_melhoria(atual, por_grupo, tipos, distancia)
    custo_atual = custo_total(atual)
    for origem, (carga, _, _) in enumerate(atual):
        if len(carga) == 1:
            continue  # A transferência individual já testa esse caso.
        vizinha = tentar_esvaziar(atual, origem, por_grupo, tipos, distancia)
        if vizinha is not None and custo_total(vizinha) < custo_atual - 1e-9:
            yield vizinha


def primeira_melhoria(atual, por_grupo, tipos, distancia):
    vizinhas = vizinhas_com_melhoria(atual, por_grupo, tipos, distancia)
    return next(vizinhas, None)


def maior_melhoria(atual, por_grupo, tipos, distancia):
    vizinhas = vizinhas_com_melhoria(atual, por_grupo, tipos, distancia)
    return min(vizinhas, key=custo_total, default=None)


def descida(inicial, por_grupo, tipos, distancia, escolher):
    """Repete o critério de escolha até esgotar as melhorias geradas."""
    atual = inicial
    while True:
        vizinha = escolher(atual, por_grupo, tipos, distancia)
        if vizinha is None:
            return atual
        atual = vizinha


def primeira_descida(inicial, por_grupo, tipos, distancia):
    return descida(inicial, por_grupo, tipos, distancia, primeira_melhoria)


def maxima_descida(inicial, por_grupo, tipos, distancia):
    return descida(inicial, por_grupo, tipos, distancia, maior_melhoria)


def melhor_lote(atual, por_grupo, tipos, distancia):
    """Escolhe a transferência de cópias do mesmo grupo com maior economia."""
    melhor = None
    maior_economia = 0.0
    for origem, (carga, _, custo_origem) in enumerate(atual):
        for destino, (outra, _, custo_destino) in enumerate(atual):
            if origem == destino:
                continue
            for grupo in sorted({g for g, _ in carga}):
                copias = [p for p in carga if p[0] == grupo]
                demais = [p for p in carga if p[0] != grupo]
                for quantidade in range(1, len(copias) + 1):
                    nova_destino = outra + copias[:quantidade]
                    tipo_destino = tipo_para_carga(nova_destino, por_grupo, tipos, distancia)
                    if tipo_destino is None:
                        break  # Mais cópias do mesmo grupo também seriam inviáveis.

                    nova_origem = demais + copias[quantidade:]
                    novo_custo_destino = tipo_destino.cost_per_km * distancia
                    novo_custo_origem = 0.0
                    if nova_origem:
                        tipo_origem = tipo_para_carga(nova_origem, por_grupo, tipos, distancia)
                        novo_custo_origem = tipo_origem.cost_per_km * distancia

                    economia = (custo_origem + custo_destino
                                - novo_custo_origem - novo_custo_destino)
                    if economia <= maior_economia + 1e-9:
                        continue

                    maior_economia = economia
                    melhor = atual.copy()
                    melhor[destino] = (nova_destino, tipo_destino.truck_type, novo_custo_destino)
                    if nova_origem:
                        melhor[origem] = (nova_origem, tipo_origem.truck_type, novo_custo_origem)
                    else:
                        melhor.pop(origem)
    return melhor


def avaliar_instancia(instancia, grupos, frota):
    permitidos = instancia["types_allowed"].split("|")
    frota_valida = frota.loc[frota["truck_type"].astype(str).isin(permitidos)]
    tipos = list(frota_valida.sort_values("cost_per_km").itertuples(index=False))
    por_grupo = {g.group: g for g in grupos.itertuples(index=False)}

    inicio = perf_counter()
    inicial = decodificar(ordem_ffd(grupos), grupos, frota, instancia)
    resultados = {"ffd": (inicial, perf_counter() - inicio)}

    for nome, metodo in [("primeira", primeira_descida), ("maxima", maxima_descida)]:
        inicio = perf_counter()
        final = metodo(inicial, por_grupo, tipos, instancia["dist_km"])
        resultados[nome] = (final, perf_counter() - inicio)

    primeira, tempo_primeira = resultados["primeira"]
    inicio = perf_counter()
    final = descida(primeira, por_grupo, tipos, instancia["dist_km"], melhor_lote)
    tempo_lotes = perf_counter() - inicio
    resultados["primeira_lotes"] = (final, tempo_primeira + tempo_lotes)
    return resultados


def main():
    parser = argparse.ArgumentParser(description="Compara a FFD e as variantes de busca local.")
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument("instancia", nargs="?", help="Instância para exibir em detalhe")
    modo.add_argument("--todas", action="store_true", help="Gera o CSV das 111 instâncias")
    args = parser.parse_args()

    instancias = pd.read_csv(DADOS / "pre-processed" / "instances.csv").set_index("instance")
    grupos = pd.read_csv(DADOS / "pre-processed" / "groups.csv").groupby("instance")
    frota = pd.read_csv(DADOS / "raw" / "trucks.csv", comment="#")

    if args.todas:
        metricas = pd.read_csv(DADOS / "results" / "solver_metrics.csv")
        otimos = metricas.query("solver == 'Gurobi' and status == 'Optimal'").set_index("instance")
        linhas = []
        for nome, instancia in instancias.iterrows():
            otimo = float(otimos.loc[nome, "objetivo"])
            linha = {"instancia": nome, "custo_otimo": otimo}
            resultados = avaliar_instancia(instancia, grupos.get_group(nome), frota)
            for metodo, (solucao, tempo) in resultados.items():
                custo = custo_total(solucao)
                linha[f"custo_{metodo}"] = custo
                linha[f"gap_{metodo}_pct"] = 100 * (custo - otimo) / otimo
                linha[f"tempo_{metodo}_s"] = tempo
            linhas.append(linha)

        resumo = pd.DataFrame(linhas)
        arquivo = DADOS / "results" / "busca_local_metrics.csv"
        resumo.to_csv(arquivo, index=False)
        print(f"{len(resumo)} instâncias avaliadas. Resultados em data/results/{arquivo.name}")
        for metodo in ["ffd", "primeira", "maxima", "primeira_lotes"]:
            gaps = resumo[f"gap_{metodo}_pct"]
            print(f"{metodo}: {(gaps.abs() < 1e-6).sum()} ótimos | gap médio {gaps.mean():.2f}%")
        return

    nome = args.instancia or "City_1_2022-04-05"
    if nome not in instancias.index:
        parser.error(f"Instância desconhecida: {nome}")

    resultados = avaliar_instancia(instancias.loc[nome], grupos.get_group(nome), frota)
    for metodo, rotulo in [
        ("ffd", "FFD"),
        ("primeira", "Primeira descida"),
        ("maxima", "Máxima descida"),
        ("primeira_lotes", "Primeira descida + lotes"),
    ]:
        solucao, _ = resultados[metodo]
        quantidades = [len(pacotes) for pacotes, _, _ in solucao]
        print(f"{rotulo}: {quantidades} | US$ {custo_total(solucao):.2f}")


if __name__ == "__main__":
    main()