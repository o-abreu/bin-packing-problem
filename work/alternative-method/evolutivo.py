import argparse
import csv
import hashlib
import json
import math
import os
import platform
import random
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from time import perf_counter

import pandas as pd

from construtiva import DADOS, decodificar, ordem_ffd, tipo_para_carga


# Parâmetros do algoritmo. O protocolo gravado no JSON usa exatamente estes valores.
PARAMETROS = {
    "tamanho_populacao": 60,
    "tamanho_torneio": 3,
    "taxa_cruzamento": 0.9,
    "prob_mutacao_ordem": 0.3,
    "elite": 2,
    "max_geracoes": 200,
    "max_geracoes_sem_melhora": 50,
    "tempo_max_s": 30,
}
SEMENTES = list(range(10))

# Resultados parciais do benchmark, uma linha por execução. Permitem retomar
# uma execução interrompida; o arquivo é apagado quando o CSV final é gravado.
PARCIAL = DADOS / "results" / ".evolutivo_parcial.csv"
COLUNAS_EXECUCAO = ["instancia", "semente", "custo_ffd", "custo_evolutivo",
                    "tempo_s", "geracoes", "avaliacoes", "parada"]


class Instancia:
    """Dados de uma instância já preparados para o decodificador."""

    def __init__(self, instancia, grupos, frota):
        self.nome = instancia.name
        self.por_grupo = {g.group: g for g in grupos.itertuples(index=False)}
        self.distancia = float(instancia["dist_km"])

        permitidos = instancia["types_allowed"].split("|")
        frota_valida = frota.loc[frota["truck_type"].astype(str).isin(permitidos)]
        self.tipos = list(frota_valida.sort_values("cost_per_km").itertuples(index=False))
        self.ultimo = len(self.tipos) - 1

        self.ordem_ffd = ordem_ffd(grupos)
        self.solucao_ffd = decodificar(self.ordem_ffd, grupos, frota, instancia)
        self.custo_ffd = custo_total(self.solucao_ffd)

        # Teto de caminhões por custo: m <= UB / (c_min * d), com UB = custo da FFD.
        # Uma solução que use mais caminhões já custaria mais que a FFD.
        c_min = self.tipos[0].cost_per_km
        self.m = math.floor(self.custo_ffd / (c_min * self.distancia) + 1e-9)


def custo_total(solucao):
    return sum(custo for _, _, custo in solucao)


def decodificar_com_tipo_max(ordem, tipo_max, inst):
    """First Fit em que a carga j só pode usar os tipos até tipo_max[j].

    Os tipos estão em ordem crescente de custo por quilômetro. Uma carga além
    do vetor, ou cujo tipo máximo não comporta nem o primeiro pacote, usa todos
    os tipos. Assim todo indivíduo gera uma solução viável.
    """
    cargas, maximos = [], []

    for pacote in ordem:
        for carga, k in zip(cargas, maximos):
            tipo = tipo_para_carga(carga + [pacote], inst.por_grupo,
                                   inst.tipos[: k + 1], inst.distancia)
            if tipo is not None:
                carga.append(pacote)
                break
        else:
            j = len(cargas)
            k = tipo_max[j] if j < len(tipo_max) else inst.ultimo
            if tipo_para_carga([pacote], inst.por_grupo,
                               inst.tipos[: k + 1], inst.distancia) is None:
                k = inst.ultimo  # Tipo máximo pequeno demais: libera todos.
            cargas.append([pacote])
            maximos.append(k)

    # O custo usa o tipo mais barato que comporta a carga final.
    resultado = []
    for carga in cargas:
        tipo = tipo_para_carga(carga, inst.por_grupo, inst.tipos, inst.distancia)
        resultado.append((carga, tipo.truck_type, tipo.cost_per_km * inst.distancia))
    return resultado


def cruzamento_ox(pai, mae, rng):
    """Order crossover: copia um trecho do pai e completa na ordem da mãe."""
    n = len(pai)
    if n < 2:
        return pai[:]
    a, b = sorted(rng.sample(range(n), 2))
    trecho = pai[a : b + 1]
    usados = set(trecho)
    resto = [pacote for pacote in mae if pacote not in usados]
    return resto[:a] + trecho + resto[a:]


def cruzamento_uniforme(pai, mae, rng):
    return [p if rng.random() < 0.5 else q for p, q in zip(pai, mae)]


def mutar_ordem(ordem, rng):
    """Troca dois pacotes ou move um pacote para outra posição (50% cada)."""
    if len(ordem) < 2:
        return
    i, j = rng.sample(range(len(ordem)), 2)
    if rng.random() < 0.5:
        ordem[i], ordem[j] = ordem[j], ordem[i]
    else:
        ordem.insert(j, ordem.pop(i))


def mutar_tipo_max(tipo_max, ultimo, rng):
    """Cada gene sobe ou desce um tipo com probabilidade 1/m."""
    prob = 1 / len(tipo_max)
    for j in range(len(tipo_max)):
        if rng.random() < prob:
            tipo_max[j] = min(ultimo, max(0, tipo_max[j] + rng.choice((-1, 1))))


def algoritmo_evolutivo(inst, semente, parametros=PARAMETROS):
    """Devolve a melhor solução, as gerações, as avaliações e o motivo da parada.

    O motivo é "geracoes" (atingiu o máximo de gerações), "estagnacao"
    (gerações seguidas sem melhora) ou "tempo" (limite de tempo).
    """
    inicio = perf_counter()
    rng = random.Random(semente)
    p = parametros
    cache = {}

    def avaliar(ordem, tipo_max):
        chave = (tuple(ordem), tuple(tipo_max))
        if chave not in cache:
            cache[chave] = custo_total(decodificar_com_tipo_max(ordem, tipo_max, inst))
        return cache[chave]

    def sortear_tipo_max():
        return [rng.randint(0, inst.ultimo) for _ in range(inst.m)]

    # População inicial: a FFD exata, metade com a ordem da FFD e tipos
    # máximos sorteados, e o restante totalmente sorteado.
    populacao = [(inst.ordem_ffd[:], [inst.ultimo] * inst.m)]
    metade = p["tamanho_populacao"] // 2
    while len(populacao) < p["tamanho_populacao"]:
        if len(populacao) < metade:
            ordem = inst.ordem_ffd[:]
        else:
            ordem = inst.ordem_ffd[:]
            rng.shuffle(ordem)
        populacao.append((ordem, sortear_tipo_max()))
    custos = [avaliar(o, t) for o, t in populacao]

    def torneio():
        escolhidos = rng.sample(range(len(populacao)), p["tamanho_torneio"])
        return populacao[min(escolhidos, key=lambda i: custos[i])]

    melhor = min(custos)
    sem_melhora = 0
    geracao = 0
    while True:
        if geracao >= p["max_geracoes"]:
            motivo = "geracoes"
            break
        if sem_melhora >= p["max_geracoes_sem_melhora"]:
            motivo = "estagnacao"
            break
        if perf_counter() - inicio >= p["tempo_max_s"]:
            motivo = "tempo"
            break
        geracao += 1

        # Elitismo: os melhores passam direto para a próxima geração.
        ranking = sorted(range(len(populacao)), key=lambda i: custos[i])
        nova = [populacao[i] for i in ranking[: p["elite"]]]
        novos_custos = [custos[i] for i in ranking[: p["elite"]]]

        while len(nova) < p["tamanho_populacao"]:
            (ordem_pai, tipos_pai), (ordem_mae, tipos_mae) = torneio(), torneio()
            if rng.random() < p["taxa_cruzamento"]:
                ordem = cruzamento_ox(ordem_pai, ordem_mae, rng)
                tipo_max = cruzamento_uniforme(tipos_pai, tipos_mae, rng)
            else:
                ordem, tipo_max = ordem_pai[:], tipos_pai[:]
            if rng.random() < p["prob_mutacao_ordem"]:
                mutar_ordem(ordem, rng)
            mutar_tipo_max(tipo_max, inst.ultimo, rng)
            nova.append((ordem, tipo_max))
            novos_custos.append(avaliar(ordem, tipo_max))

        populacao, custos = nova, novos_custos
        if min(custos) < melhor - 1e-9:
            melhor = min(custos)
            sem_melhora = 0
        else:
            sem_melhora += 1

    # Com elitismo, o melhor indivíduo já encontrado está na população final.
    i = min(range(len(populacao)), key=lambda i: custos[i])
    solucao = decodificar_com_tipo_max(*populacao[i], inst)
    return solucao, geracao, len(cache), motivo


def conferir_pacotes(solucao, inst):
    """Cada par (grupo, cópia) aparece exatamente uma vez, como na construtiva."""
    entregues = sorted(p for pacotes, _, _ in solucao for p in pacotes)
    assert entregues == sorted(inst.ordem_ffd), inst.nome


_dados = None


def carregar_dados():
    """Lê os CSVs uma vez por processo e reaproveita nas execuções seguintes."""
    global _dados
    if _dados is None:
        instancias = pd.read_csv(DADOS / "pre-processed" / "instances.csv").set_index("instance")
        grupos = pd.read_csv(DADOS / "pre-processed" / "groups.csv")
        frota = pd.read_csv(DADOS / "raw" / "trucks.csv", comment="#")
        _dados = (instancias, grupos, frota)
    return _dados


def executar(tarefa):
    """Uma execução (instância, semente). Roda em processo separado no benchmark."""
    nome, semente = tarefa
    instancias, grupos, frota = carregar_dados()
    inst = Instancia(instancias.loc[nome], grupos.loc[grupos["instance"] == nome], frota)

    # O tempo começa com a FFD pronta, como nas descidas da busca local.
    inicio = perf_counter()
    solucao, geracoes, avaliacoes, motivo = algoritmo_evolutivo(inst, semente)
    tempo = perf_counter() - inicio

    conferir_pacotes(solucao, inst)
    custo = custo_total(solucao)
    assert custo <= inst.custo_ffd + 1e-6, nome  # Elitismo: nunca pior que a FFD.
    return {
        "instancia": nome,
        "semente": semente,
        "custo_ffd": inst.custo_ffd,
        "custo_evolutivo": custo,
        "tempo_s": tempo,
        "geracoes": geracoes,
        "avaliacoes": avaliacoes,
        "parada": motivo,
    }


def sha256(caminho):
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def modelo_cpu():
    """Nome do processador em Linux; platform.processor() costuma vir vazio."""
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            for linha in f:
                if linha.startswith("model name"):
                    return linha.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor()


def benchmark(processos):
    instancias, _, _ = carregar_dados()
    metricas = pd.read_csv(DADOS / "results" / "solver_metrics.csv")
    otimos = metricas.query("solver == 'Gurobi' and status == 'Optimal'").set_index("instance")

    # Retoma de onde parou, se houver resultados parciais.
    feitas = set()
    if PARCIAL.exists():
        anteriores = pd.read_csv(PARCIAL)
        feitas = set(zip(anteriores["instancia"], anteriores["semente"]))

    # As maiores instâncias vão primeiro para equilibrar os processos no fim.
    ordem_porte = instancias.sort_values("n_packages", ascending=False).index
    tarefas = [(nome, s) for nome in ordem_porte for s in SEMENTES if (nome, s) not in feitas]
    print(f"{len(feitas)} execuções já feitas, {len(tarefas)} a fazer, {processos} processos.")

    inicio = perf_counter()
    novo = not PARCIAL.exists()
    with ProcessPoolExecutor(max_workers=processos) as executor, \
            open(PARCIAL, "a", newline="", encoding="utf-8") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=COLUNAS_EXECUCAO)
        if novo:
            escritor.writeheader()
        for k, linha in enumerate(executor.map(executar, tarefas), start=1):
            escritor.writerow(linha)
            arquivo.flush()
            if k % 50 == 0:
                print(f"  {k}/{len(tarefas)} em {perf_counter() - inicio:.0f} s", flush=True)
    duracao_sessao = perf_counter() - inicio

    resumo = pd.read_csv(PARCIAL)
    assert len(resumo) == len(instancias) * len(SEMENTES), "execuções faltando"
    resumo["custo_otimo"] = resumo["instancia"].map(otimos["objetivo"].astype(float))
    resumo["gap_pct"] = 100 * (resumo["custo_evolutivo"] - resumo["custo_otimo"]) / resumo["custo_otimo"]

    # Mesma ordem de instâncias de instances.csv, sementes em ordem crescente.
    posicao = {nome: i for i, nome in enumerate(instancias.index)}
    resumo = resumo.sort_values(["instancia", "semente"], key=lambda c: c.map(posicao) if c.name == "instancia" else c)
    colunas = ["instancia", "semente", "custo_otimo", "custo_ffd", "custo_evolutivo",
               "gap_pct", "tempo_s", "geracoes", "avaliacoes", "parada"]
    resumo[colunas].to_csv(DADOS / "results" / "evolutivo_metrics.csv", index=False)

    entradas = [DADOS / "pre-processed" / "instances.csv",
                DADOS / "pre-processed" / "groups.csv",
                DADOS / "raw" / "trucks.csv",
                DADOS / "results" / "solver_metrics.csv"]
    protocolo = {
        "metodo": "algoritmo evolutivo (ordem + tipo máximo por carga)",
        "parametros": PARAMETROS,
        "sementes": SEMENTES,
        "execucoes": len(resumo),
        "processos_paralelos": processos,
        "soma_tempos_execucoes_s": round(float(resumo["tempo_s"].sum()), 1),
        "duracao_ultima_sessao_s": round(duracao_sessao, 1),
        "tempo_medido": "algoritmo_evolutivo() com a FFD pronta, por execução",
        "data_hora_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "maquina": {"sistema": platform.platform(), "processador": modelo_cpu(),
                    "nucleos": os.cpu_count()},
        "sha256_entradas": {str(c.relative_to(DADOS.parent)): sha256(c) for c in entradas},
    }
    with open(DADOS / "results" / "protocolo_evolutivo.json", "w", encoding="utf-8") as f:
        json.dump(protocolo, f, ensure_ascii=False, indent=2)
    PARCIAL.unlink()

    # Resumo por instância: melhor custo e média das sementes.
    por_inst = resumo.groupby("instancia").agg(
        gap_melhor=("gap_pct", "min"), gap_medio=("gap_pct", "mean"), tempo_medio=("tempo_s", "mean"))
    ffd = resumo.groupby("instancia").first()
    gap_ffd = 100 * (ffd["custo_ffd"] - ffd["custo_otimo"]) / ffd["custo_otimo"]
    print(f"{len(resumo)} execuções. Resultados em data/results/evolutivo_metrics.csv")
    print(f"FFD: {(gap_ffd.abs() < 1e-6).sum()} ótimos | gap médio {gap_ffd.mean():.2f}%")
    print(f"Evolutivo (melhor semente): {(por_inst.gap_melhor.abs() < 1e-6).sum()} ótimos | "
          f"gap médio {por_inst.gap_melhor.mean():.2f}%")
    print(f"Evolutivo (média das sementes): gap médio {por_inst.gap_medio.mean():.2f}% | "
          f"tempo médio {por_inst.tempo_medio.mean():.2f} s")
    print(f"Motivos de parada: {resumo['parada'].value_counts().to_dict()}")


def main():
    parser = argparse.ArgumentParser(description="Algoritmo evolutivo para o VSBPP.")
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument("instancia", nargs="?", help="Instância para exibir em detalhe")
    modo.add_argument("--todas", action="store_true", help="Gera o CSV das 111 instâncias x 10 sementes")
    parser.add_argument("--processos", type=int, default=2, help="Execuções em paralelo no benchmark")
    parser.add_argument("--semente", type=int, default=0, help="Semente do modo de uma instância")
    args = parser.parse_args()

    if args.todas:
        benchmark(args.processos)
        return

    instancias, grupos, frota = carregar_dados()
    nome = args.instancia or "City_1_2022-04-05"
    if nome not in instancias.index:
        parser.error(f"Instância desconhecida: {nome}")
    inst = Instancia(instancias.loc[nome], grupos.loc[grupos["instance"] == nome], frota)

    inicio = perf_counter()
    solucao, geracoes, avaliacoes, motivo = algoritmo_evolutivo(inst, args.semente)
    tempo = perf_counter() - inicio
    conferir_pacotes(solucao, inst)

    for rotulo, sol in [("FFD", inst.solucao_ffd), ("Evolutivo", solucao)]:
        quantidades = [len(pacotes) for pacotes, _, _ in sol]
        tipos = [tipo for _, tipo, _ in sol]
        print(f"{rotulo}: {quantidades} | tipos {tipos} | US$ {custo_total(sol):.2f}")
    print(f"{geracoes} gerações (parada: {motivo}), "
          f"{avaliacoes} indivíduos distintos avaliados, {tempo:.2f} s")


# Ao importar as funções em outro script, o benchmark só roda se main() for chamado.
if __name__ == "__main__":
    main()
