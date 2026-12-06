from pathlib import Path

import pandas as pd


# O script está em work/alternative-method/. A raiz do projeto fica dois níveis acima.
RAIZ = Path(__file__).resolve().parents[2]
DADOS = RAIZ / "data"


def tipos_que_comportam(frota, area, peso):
    """Filtra os caminhões por área e peso no exemplo de grupo único."""
    return frota.loc[
        (frota["area_capacity_m2"] >= area)
        & (frota["weight_capacity_kg"] >= peso)
    ]


def calcular_custo_grupo_unico(cargas, grupo, frota, distancia):
    """Calcula o custo quando cada carga é uma quantidade de pacotes idênticos."""
    custo_total = 0.0

    for quantidade in cargas:
        area = quantidade * grupo["area_m2"]
        peso = quantidade * grupo["weight_kg"]
        opcoes = tipos_que_comportam(frota, area, peso)

        if opcoes.empty:
            raise ValueError(
                f"Nenhum caminhão comporta a carga de {quantidade} pacotes."
            )

        # Cada caminhão usado percorre a distância inteira da rota uma vez.
        custo_por_km = opcoes["cost_per_km"].min()
        custo_total += custo_por_km * distancia

    return custo_total


def primeira_descida_grupo_unico(cargas, grupo, frota, distancia):
    """Demonstra a primeira descida em City_1, onde todos os pacotes são idênticos."""
    atual = cargas.copy()
    custo_atual = calcular_custo_grupo_unico(atual, grupo, frota, distancia)

    while True:
        melhorou = False

        for origem in range(len(atual)):
            for destino in range(len(atual)):
                if origem == destino:
                    continue

                # Só o destino ganha peso e área ao receber um pacote.
                quantidade = atual[destino] + 1
                area = quantidade * grupo["area_m2"]
                peso = quantidade * grupo["weight_kg"]

                if tipos_que_comportam(frota, area, peso).empty:
                    continue

                vizinha = atual.copy()
                vizinha[origem] -= 1
                vizinha[destino] += 1

                # Se a origem ficou vazia, esse caminhão deixa de gerar custo.
                if vizinha[origem] == 0:
                    vizinha.pop(origem)

                custo_vizinha = calcular_custo_grupo_unico(
                    vizinha, grupo, frota, distancia
                )

                # Na primeira descida, aceitamos a primeira melhoria encontrada.
                # A tolerância evita aceitar diferenças de arredondamento.
                if custo_vizinha < custo_atual - 1e-9:
                    atual = vizinha
                    custo_atual = custo_vizinha
                    melhorou = True
                    break

            if melhorou:
                break

        if not melhorou:
            return atual, custo_atual


def ordem_ffd(grupos_instancia):
    """Gera a ordem dos pacotes usada pela First Fit Decreasing (FFD)."""
    # Maior área primeiro. Em empate, maior peso. Se ambos empatarem,
    # o menor identificador de grupo vem primeiro para tornar a ordem reproduzível.
    grupos_ordenados = grupos_instancia.sort_values(
        by=["area_m2", "weight_kg", "group"],
        ascending=[False, False, True],
    )

    # Cada par (grupo, cópia) identifica um pacote físico da instância.
    # Duas cópias do mesmo grupo podem viajar em caminhões diferentes.
    ordem = []
    for grupo in grupos_ordenados.itertuples(index=False):
        for copia in range(grupo.count):
            ordem.append((grupo.group, copia))

    return ordem


def tipo_para_carga(pacotes, por_grupo, tipos, distancia):
    """Devolve o tipo mais barato que transporta a carga, ou None se for inviável.

    A carga deve ter pelo menos um pacote. Os tipos recebidos devem ser os
    permitidos na instância, ordenados por custo crescente por quilômetro.
    """
    itens = [por_grupo[grupo] for grupo, _ in pacotes]

    area = sum(item.area_m2 for item in itens)
    peso = sum(item.weight_kg for item in itens)

    # O caminhão só pode partir quando todos os pacotes estiverem disponíveis.
    # Como todos chegam juntos, a chegada deve respeitar o prazo mais cedo.
    partida = max(item.avail_h for item in itens)
    primeira_disponibilidade = min(item.avail_h for item in itens)
    prazo = min(item.deadline_h for item in itens)

    # A janela de 4 h limita a diferença entre as disponibilidades dos pacotes.
    if partida - primeira_disponibilidade > 4 + 1e-9:
        return None

    for tipo in tipos:
        chegada = partida + distancia / tipo.speed_kmh

        if (
            area <= tipo.area_capacity_m2 + 1e-9
            and peso <= tipo.weight_capacity_kg + 1e-9
            and chegada <= prazo + 1e-9
        ):
            return tipo

    return None


def decodificar(ordem, grupos_instancia, frota, instancia):
    """Distribui os pacotes por First Fit, seguindo a ordem recebida.

    A entrada deve conter cada par (grupo, cópia) da instância exatamente uma vez.
    Para a FFD, use ordem_ffd(). Para o evolutivo, passe a permutação do indivíduo.

    O retorno é uma lista de tuplas (pacotes, tipo do caminhão, custo da viagem).
    A busca local pode usar essas cargas como solução inicial.
    """
    por_grupo = {
        grupo.group: grupo
        for grupo in grupos_instancia.itertuples(index=False)
    }
    distancia = float(instancia["dist_km"])

    permitidos = instancia["types_allowed"].split("|")
    frota_valida = frota.loc[frota["truck_type"].astype(str).isin(permitidos)]
    tipos = list(frota_valida.sort_values("cost_per_km").itertuples(index=False))

    cargas = []

    for pacote in ordem:
        for carga in cargas:
            # Testa a inclusão em uma nova lista antes de modificar a carga.
            tipo = tipo_para_carga(carga + [pacote], por_grupo, tipos, distancia)
            if tipo is not None:
                carga.append(pacote)
                break
        else:
            # Este else pertence ao for interno. Se ele terminou sem break,
            # nenhum caminhão aberto recebeu o pacote e precisamos abrir outro.
            if tipo_para_carga([pacote], por_grupo, tipos, distancia) is None:
                raise ValueError(f"Pacote inviável: {pacote}")

            cargas.append([pacote])

    # O tipo necessário pode mudar a cada inserção. O custo usa a carga final.
    resultado = []
    for carga in cargas:
        tipo = tipo_para_carga(carga, por_grupo, tipos, distancia)
        custo = tipo.cost_per_km * distancia
        resultado.append((carga, tipo.truck_type, custo))

    return resultado


def main():
    instancias = pd.read_csv(DADOS / "pre-processed" / "instances.csv")
    grupos = pd.read_csv(DADOS / "pre-processed" / "groups.csv")
    frota = pd.read_csv(DADOS / "raw" / "trucks.csv", comment="#")

    # City_1 tem um único grupo. Basta guardar a quantidade de pacotes
    # em cada caminhão para acompanhar o movimento de [9, 3] para [8, 4].
    nome = "City_1_2022-04-05"
    instancia = instancias.loc[instancias["instance"] == nome].iloc[0]
    carga = grupos.loc[grupos["instance"] == nome]

    print(f"Instância: {nome}")
    print(f"Distância: {instancia['dist_km']:.2f} km")
    print(f"Custo da FFD do grupo: US$ {instancia['ub_cost']:.2f}")

    print("\nPacotes desta instância:")
    print(carga[["group", "count", "area_m2", "weight_kg"]].to_string(index=False))

    print("\nCaminhões disponíveis:")
    colunas = ["truck_type", "area_capacity_m2", "weight_capacity_kg", "cost_per_km"]
    print(frota[colunas].to_string(index=False))

    grupo = carga.iloc[0]
    area_pacote = float(grupo["area_m2"])
    peso_pacote = float(grupo["weight_kg"])
    distancia = float(instancia["dist_km"])

    cargas = []
    for _ in range(int(grupo["count"])):
        for j, quantidade in enumerate(cargas):
            area = (quantidade + 1) * area_pacote
            peso = (quantidade + 1) * peso_pacote

            if not tipos_que_comportam(frota, area, peso).empty:
                cargas[j] += 1
                break
        else:
            cargas.append(1)

    custo_ffd = calcular_custo_grupo_unico(cargas, grupo, frota, distancia)
    solucao, custo_final = primeira_descida_grupo_unico(cargas, grupo, frota, distancia)

    print(f"FFD:              {cargas} -> US$ {custo_ffd:.2f}")
    print(f"Primeira descida: {solucao} -> US$ {custo_final:.2f}")
    print(f"Economia: US$ {custo_ffd - custo_final:.2f}")

    # City_10 tem vários grupos. O decodificador guarda quais pacotes
    # entraram em cada caminhão, incluindo cargas que misturam grupos.
    nome_teste = "City_10_2022-04-05"
    grupos_teste = grupos.loc[grupos["instance"] == nome_teste]
    ordem = ordem_ffd(grupos_teste)

    print(f"\nInstância de teste: {nome_teste}")
    print(grupos_teste[["group", "count", "area_m2", "weight_kg"]].to_string(index=False))
    print(f"Pacotes na ordem da FFD: {len(ordem)}")
    print(f"Primeiros 8 pacotes: {ordem[:8]}")

    assert len(ordem) == grupos_teste["count"].sum()
    assert len(set(ordem)) == len(ordem)

    instancia_teste = instancias.loc[instancias["instance"] == nome_teste].iloc[0]
    solucao_ffd = decodificar(ordem, grupos_teste, frota, instancia_teste)

    custo_total = 0.0
    for j, (pacotes, tipo, custo) in enumerate(solucao_ffd, start=1):
        print(f"Caminhão {j}: {len(pacotes)} pacotes | tipo {tipo} m | US$ {custo:.2f}")
        custo_total += custo

    print(f"FFD calculada:      US$ {custo_total:.2f}")
    print(f"FFD de referência:  US$ {instancia_teste['ub_cost']:.2f}")

    # Benchmark da construtiva. ub_cost vem da FFD do pré-processamento.
    # Para medir o gap de otimalidade, usamos o objetivo registrado pelo Gurobi.
    metricas = pd.read_csv(DADOS / "results" / "solver_metrics.csv")
    gurobi = metricas.loc[metricas["solver"] == "Gurobi"].set_index("instance")

    resultados = []

    for _, instancia_atual in instancias.iterrows():
        nome_atual = instancia_atual["instance"]
        grupos_atuais = grupos.loc[grupos["instance"] == nome_atual]

        ordem = ordem_ffd(grupos_atuais)
        solucao = decodificar(ordem, grupos_atuais, frota, instancia_atual)

        # Conferir os identificadores detecta inclusive o caso em que um pacote
        # é perdido e outro é duplicado, mantendo a contagem total correta.
        esperados = [
            (g.group, copia)
            for g in grupos_atuais.itertuples(index=False)
            for copia in range(g.count)
        ]
        entregues = [
            pacote
            for pacotes, _, _ in solucao
            for pacote in pacotes
        ]
        assert sorted(entregues) == sorted(esperados), nome_atual

        custo_ffd = sum(custo for _, _, custo in solucao)
        custo_otimo = float(gurobi.loc[nome_atual, "objetivo"])
        gap_pct = 100 * (custo_ffd - custo_otimo) / custo_otimo

        resultados.append({
            "instancia": nome_atual,
            "custo_ffd": custo_ffd,
            "custo_otimo": custo_otimo,
            "gap_pct": gap_pct,
        })

    # Uma linha por instância para a comparação com busca local e evolutivo.
    resumo = pd.DataFrame(resultados)
    resumo.to_csv(DADOS / "results" / "ffd_metrics.csv", index=False)
    atingiu_otimo = resumo["gap_pct"].abs() < 1e-6

    print(f"\nInstâncias avaliadas: {len(resumo)}")
    print(f"FFD atingiu o ótimo: {atingiu_otimo.sum()}")
    print(f"Gap médio: {resumo['gap_pct'].mean():.2f}%")

    print("\n5 instâncias com maior gap:")
    print(resumo.nlargest(5, "gap_pct").round(2).to_string(index=False))


# Ao importar as funções em outro script, o benchmark só roda se main() for chamado.
if __name__ == "__main__":
    main()

    