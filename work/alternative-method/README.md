---
slug: alternative-method
status: in-progress
---

# Goal

Implementar e avaliar, em Python, um método alternativo para o problema de
empacotamento com caminhões de tamanhos e custos variáveis (VSBPP). Esta parte
corresponde ao componente NI-2 e às seções 3.2 e 4.4 do enunciado.

O objetivo é minimizar o custo total da frota. Cada caminhão utilizado custa
seu preço por quilômetro multiplicado pela distância da rota. A solução deve
transportar cada pacote uma única vez, respeitando a capacidade de área, a
capacidade de peso, a janela de consolidação de 4 horas e os prazos de entrega.

| Etapa | Responsável | Método |
|---|---|---|
| 1. Heurística construtiva | Wiltord | Construir uma solução inicial por First Fit Decreasing (FFD) e medir seu custo nas 111 instâncias. |
| 2. Busca local | Gabriel | Partir da solução FFD e comparar primeira descida e máxima descida. Os movimentos incluem redistribuir pacotes entre caminhões e tentar esvaziar um caminhão inteiro. |
| 3. Algoritmo evolutivo | Eduarda | Representar cada indivíduo por uma ordem dos pacotes e pelo tipo máximo de caminhão de cada carga, e avaliar seu custo com o decodificador compartilhado. O plano inclui cruzamento OX, mutação por troca, elitismo e a solução FFD na população inicial. |

Os resultados dos métodos serão comparados na seção 4 do relatório e na segunda
apresentação. Os custos ótimos de referência estão em
`data/results/solver_metrics.csv`.

## Número de caminhões e limite de custo

Uma solução mais barata pode usar mais caminhões de menor porte. Por isso,
a quantidade de caminhões usada pela FFD serve como informação sobre a
solução encontrada. Para limitar o número de caminhões no modelo exato,
usa-se o custo de uma solução viável:

$$
m \leq \left\lfloor \frac{\mathrm{UB}}{c_{\min}d} \right\rfloor.
$$

Aqui, $\mathrm{UB}$ é o custo total da solução viável, $c_{\min}$ é o menor
custo por quilômetro entre os tipos permitidos e $d$ é a distância da rota.

# Instructions

## Executar a construtiva

Na raiz do repositório, com o ambiente `devenv` ativo, execute:

```bash
python work/alternative-method/construtiva.py
```

O script mostra dois exemplos, executa a FFD nas 111 instâncias e grava uma
linha por instância em `data/results/ffd_metrics.csv`.

| Arquivo | Conteúdo |
|---|---|
| `data/pre-processed/instances.csv` | Distância, tipos de caminhão permitidos e demais dados de cada instância. |
| `data/pre-processed/groups.csv` | Área, peso, disponibilidade, prazo e quantidade de pacotes de cada grupo. |
| `data/raw/trucks.csv` | Capacidades, velocidade e custo por quilômetro de cada tipo de caminhão. |
| `data/results/solver_metrics.csv` | Resultados dos solvers. O script usa a coluna `objetivo` das linhas do Gurobi para calcular o gap. |
| `data/results/ffd_metrics.csv` | Resultado da construtiva, com as colunas `instancia`, `custo_ffd`, `custo_otimo` e `gap_pct`. |

A coluna `ub_cost` de `instances.csv` registra o custo da construção feita no
pré-processamento. Já `custo_otimo` em `ffd_metrics.csv` vem do Gurobi.

## Como a FFD funciona

1. `ordem_ffd()` identifica cada pacote pelo par `(grupo, copia)` e ordena os
   pacotes por área decrescente. Em caso de empate, prioriza o maior peso.
   Se área e peso empatarem, prioriza o menor identificador de grupo.
2. `decodificar()` percorre a sequência recebida. Para cada pacote, tenta as
   cargas abertas na ordem em que foram criadas. Coloca o pacote na primeira
   carga que continuar viável. Se nenhuma puder recebê-lo, abre outra carga.
3. Uma carga é viável quando algum tipo permitido comporta sua área e seu
   peso, a diferença entre as disponibilidades dos pacotes é de até 4 horas
   e a viagem permite cumprir o prazo de todos os pacotes.
4. Ao final, o decodificador escolhe o tipo mais barato que atende cada
   carga e calcula o custo da viagem daquele caminhão.

## Reutilizar o código na busca local e no evolutivo

Em um script Python na mesma pasta de `construtiva.py`, as funções podem
ser importadas diretamente. O benchmark só é executado ao chamar `main()`
ou rodar `construtiva.py` como programa.

```python
from construtiva import decodificar, ordem_ffd

# instancia é uma linha de instances.csv.
# grupos_instancia contém somente as linhas de groups.csv dessa instância.
# frota é a tabela de trucks.csv, lida com comment="#".
ordem = ordem_ffd(grupos_instancia)
solucao = decodificar(ordem, grupos_instancia, frota, instancia)

# Cada entrada representa um caminhão utilizado na rota.
custo_total = sum(custo for pacotes, tipo, custo in solucao)
```

**Para a busca local (Gabriel).** `solucao` é uma lista de tuplas
`(lista_de_pacotes, tipo_do_caminhao, custo_da_viagem)`. Após transferir
um pacote, reavalie as cargas de origem e destino. A função
`tipo_para_carga()` recebe uma carga não vazia, os dados dos grupos,
os tipos permitidos em ordem crescente de custo por quilômetro e a
distância. Ela devolve o tipo viável mais barato ou `None`. Se um caminhão
ficar vazio, remova-o da solução.

**Para o evolutivo (Eduarda).** Cada indivíduo pode ser uma permutação dos
pares `(grupo, copia)` da instância. Passe essa permutação diretamente a
`decodificar()`: a função respeita a ordem recebida. Para avaliar o
indivíduo, some os custos dos caminhões retornados. `ordem_ffd()` fornece
uma ordem inicial para incluir na população.

## Algoritmo evolutivo (Eduarda)

### Decisões de projeto

1. **Representação em duas partes.** Cada indivíduo é um par
   `(ordem, tipo_max)`. `ordem` é uma permutação dos pares `(grupo, copia)`
   da instância. `tipo_max[j]` é o índice do tipo mais caro que a carga j pode
   usar, na lista de tipos permitidos ordenada por custo por quilômetro. O
   vetor tem m posições, com o m da seção "Número de caminhões e limite de
   custo" (UB = custo da FFD). A ordem sozinha não basta (ver Evidências).
2. **Decodificador.** First Fit sobre `ordem`, como em `decodificar()`, mas a
   carga j só testa `tipos[: tipo_max[j] + 1]` em `tipo_para_carga()`. Uma
   carga além do vetor, ou cujo tipo máximo não comporta nem o primeiro
   pacote, usa todos os tipos. Todo indivíduo é viável e `construtiva.py` não
   muda.
3. **Fitness.** Soma dos custos das cargas, a minimizar, com cache dos
   indivíduos já avaliados.
4. **População inicial (30 indivíduos).** A solução FFD (`ordem_ffd()` com
   todos os tipos máximos no tipo mais caro), cerca de metade com
   `ordem_ffd()` e tipos máximos sorteados, e o restante com ordem e tipos
   máximos sorteados.
5. **Operadores.** Seleção por torneio de 3. Cruzamento OX (_order
   crossover_) na ordem e uniforme nos tipos máximos, com taxa 0,9. Mutação
   por troca ou inserção na ordem (probabilidade 0,3 por filho) e por um tipo
   acima ou abaixo em cada gene de `tipo_max` (probabilidade 1/m). Elitismo
   dos 2 melhores: como a FFD está na população inicial, o custo final nunca
   supera o da FFD.
6. **Parada e repetições.** 200 gerações, 50 gerações sem melhora ou 30 s, o
   que ocorrer primeiro, com 10 sementes por instância (0 a 9). O custo do
   Gurobi entra só na análise, nunca no critério de parada.
7. **Busca local (opcional).** Se a etapa 2 ficar pronta a tempo, ela é
   aplicada ao melhor filho de cada geração (algoritmo memético).

### Passos

1. `work/alternative-method/evolutivo.py`: importa `ordem_ffd` e
   `tipo_para_carga` de `construtiva.py` e implementa o decodificador, os
   operadores e o laço do algoritmo. O benchmark só roda ao chamar `main()`,
   como na construtiva.
2. Teste em `City_1_2022-04-05`, `City_49_2022-04-05` e `City_36_2022-04-07`:
   custo menor ou igual ao da FFD e a mesma conferência de identificadores de
   pacotes da construtiva.
3. Benchmark nas 111 instâncias com 10 sementes. Saída em
   `data/results/evolutivo_metrics.csv` (colunas `instancia`, `semente`,
   `custo_evolutivo`, `custo_otimo`, `gap_pct`, `tempo_s`), com os parâmetros
   em `data/results/protocolo_evolutivo.json`.
4. Comparação entre evolutivo, FFD e solvers (custo, gap e tempo) para a §4 do
   relatório e a segunda apresentação.

### Evidências verificadas (2026-12-02, protótipo fora do devenv)

- Em `City_1_2022-04-05` e `City_53_2022-04-05`, 200 ordens aleatórias deram,
  todas, o custo da FFD: com pacotes idênticos, qualquer ordem gera a mesma
  distribuição.
- Das 24 instâncias com custo acima do ótimo, 8 têm um único grupo, entre elas
  as três de maior gap (19,23%).
- `ordem_ffd()` com todos os tipos máximos no tipo mais caro reproduz o custo
  da FFD nas 111 instâncias.
- Sem evolução, 300 amostras por instância (ordem da FFD, com uma troca
  aleatória em metade delas, e tipos máximos sorteados) chegaram ao custo do
  Gurobi em 14 das 24 instâncias com gap (semente 0).

# Results

A FFD foi executada nas 111 instâncias. Em cada uma, o script conferiu se os
identificadores dos pacotes distribuídos correspondiam aos pacotes esperados,
incluindo todas as cópias de cada grupo.

| Indicador da FFD | Resultado |
|---|---:|
| Instâncias avaliadas | 111 |
| Instâncias em que a FFD atingiu o custo ótimo | 87 (78,4%) |
| Instâncias com custo acima do ótimo | 24 |
| Gap médio em relação ao Gurobi | 1,23% |
| Maior gap observado | 19,23% |

O gap é calculado por instância. O gap médio corresponde à média dos
111 valores, incluindo as instâncias em que a FFD atingiu o ótimo.

$$
\mathrm{gap}(\\%) =
100 \times \frac{C_{\mathrm{FFD}} - C_{\mathrm{ótimo}}}{C_{\mathrm{ótimo}}}.
$$

## Exemplos para conferir a execução

- **`City_1_2022-04-05`** tem 12 pacotes idênticos. A FFD produz `[9, 3]`
  com custo de US$ 11.087,67. Ao mover um pacote, a distribuição passa a
  `[8, 4]` e permite usar um caminhão mais barato. O custo cai para
  US$ 10.415,69, uma economia de US$ 671,98. A função
  `primeira_descida_grupo_unico()` demonstra esse movimento e serve de
  referência para testar a implementação geral da busca local.
- **`City_10_2022-04-05`** tem 53 pacotes de três grupos. A FFD forma
  cargas com 21, 21 e 11 pacotes. A frota utiliza dois caminhões de
  16,5 m e um de 9,6 m, com custo total de US$ 32.075,55.

# Assessment

A construtiva já fornece uma solução inicial e uma linha de base para as
111 instâncias. As 24 instâncias com custo acima do ótimo permitem avaliar
em quais casos a redistribuição de pacotes ou a mudança de ordem reduz o
custo da frota.

A comparação final do grupo incluirá custo, gap e tempo de execução.
O CSV atual da FFD registra os custos e o gap. A medição de tempo ainda
será incorporada à comparação entre os três métodos. Para o evolutivo,
o plano prevê dez sementes por instância.
