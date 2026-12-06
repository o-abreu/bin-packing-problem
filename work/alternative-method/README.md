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

## Busca local (Gabriel)

A FFD fornece a distribuição inicial. Cada movimento reavalia o tipo viável
mais barato para as cargas alteradas, respeitando área, peso, tipos permitidos,
disponibilidade e prazo. Se uma carga fica vazia, a viagem sai do custo total.

1. **Primeira descida.** Testa transferir um pacote entre dois caminhões abertos.
   Também tenta esvaziar um caminhão inteiro, colocando cada pacote no destino
   viável de menor acréscimo de custo. Aceita a primeira redução encontrada e
   recomeça. O esvaziamento testa uma redistribuição gulosa por origem.
2. **Máxima descida.** Parte da mesma FFD e examina os mesmos movimentos.
   A cada rodada, aceita a maior redução encontrada.
3. **Primeira descida + lotes.** Começa onde a primeira descida parou.
   Para cada par origem–destino e cada grupo presente na origem, testa
   transferir 1, 2, … cópias desse grupo de uma vez. Aceita a maior economia
   da rodada. Repete até que nenhuma transferência em lote reduza o custo.

### Exemplo e resultados

Em `City_49_2022-04-05`, a FFD forma cargas de 23 e 1 pacotes. Ao mover apenas
um pacote, as cargas passam a 22 e 2, mas continuam exigindo os mesmos tipos
de caminhão. As descidas individuais encerram em US$ 93,16. Transferir 11
pacotes juntos permite usar dois caminhões de 9,6 m, com 12 pacotes em cada.
O custo cai para US$ 78,13, igual ao ótimo de referência.

| Método | Ótimos em 111 | Gap médio | Maior gap |
|---|---:|---:|---:|
| FFD | 87 | 1,23% | 19,23% |
| Primeira descida | 89 | 1,11% | 19,23% |
| Máxima descida | 89 | 1,11% | 19,23% |
| Primeira descida + lotes | 102 | 0,21% | 4,08% |

As duas descidas originais atingiram o mesmo custo em cada instância.
Das 22 em que a primeira descida ficou acima do ótimo, os lotes reduziram
o custo em 14 e atingiram o ótimo em 13. Restaram 9 instâncias com gap.
O ganho decorre de avaliar redistribuições que alteram o tipo de caminhão
mesmo quando mover só um pacote não traz economia. A busca termina quando
esgota as melhorias da vizinhança examinada, sem garantia de ótimo global.

### Execução e métricas

Na raiz do repositório, execute um exemplo ou o conjunto completo:

```bash
devenv shell -- python work/alternative-method/busca_local.py City_49_2022-04-05
devenv shell -- python work/alternative-method/busca_local.py --todas
```

O segundo comando grava uma linha por instância em
`data/results/busca_local_metrics.csv`. Para cada método, o CSV registra
custo, gap percentual em relação ao ótimo do Gurobi e tempo em segundos.
A média inclui os gaps iguais a zero. O ótimo entra apenas na avaliação.

`tempo_ffd_s` mede a construção. Os tempos das buscas começam com a FFD pronta.
`tempo_primeira_lotes_s` já inclui a primeira descida e a etapa em lotes.
O tempo total desse método é `tempo_ffd_s + tempo_primeira_lotes_s`.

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
4. **População inicial (60 indivíduos).** A solução FFD (`ordem_ffd()` com
   todos os tipos máximos no tipo mais caro), cerca de metade com
   `ordem_ffd()` e tipos máximos sorteados, e o restante com ordem e tipos
   máximos sorteados. O plano previa 30 indivíduos; o tamanho passou a 60
   após o ajuste descrito em Results.
5. **Operadores.** Seleção por torneio de 3. Cruzamento OX (_order
   crossover_) na ordem e uniforme nos tipos máximos, com taxa 0,9. Mutação
   por troca ou inserção na ordem (probabilidade 0,3 por filho) e por um tipo
   acima ou abaixo em cada gene de `tipo_max` (probabilidade 1/m). Elitismo
   dos 2 melhores: como a FFD está na população inicial, o custo final nunca
   supera o da FFD.
6. **Parada e repetições.** 200 gerações, 50 gerações sem melhora ou 30 s, o
   que ocorrer primeiro, com 10 sementes por instância (0 a 9). O custo do
   Gurobi entra só na análise, nunca no critério de parada.
7. **Busca local (opcional).** Não foi incorporada. Na melhor das 10
   sementes, o evolutivo sozinho chegou ao ótimo em todas as instâncias; a
   busca local, partindo da FFD, melhorou 2 das 24 instâncias acima do ótimo
   (branch `feat/busca-local`). A combinação das duas (algoritmo memético)
   fica como possibilidade para as sementes que ainda terminam acima do
   ótimo.

### Passos

1. `work/alternative-method/evolutivo.py`: importa `ordem_ffd` e
   `tipo_para_carga` de `construtiva.py` e implementa o decodificador, os
   operadores e o laço do algoritmo. O benchmark só roda ao chamar `main()`,
   como na construtiva.
2. Teste em `City_1_2022-04-05`, `City_49_2022-04-05` e `City_36_2022-04-07`:
   custo menor ou igual ao da FFD e a mesma conferência de identificadores de
   pacotes da construtiva.
3. Benchmark nas 111 instâncias com 10 sementes. Saída em
   `data/results/evolutivo_metrics.csv`, uma linha por execução, com as
   colunas `instancia`, `semente`, `custo_otimo`, `custo_ffd`,
   `custo_evolutivo`, `gap_pct`, `tempo_s`, `geracoes`, `avaliacoes`
   (indivíduos distintos decodificados) e `parada` (motivo da parada). Os
   parâmetros, as versões, a máquina e os hashes SHA-256 das entradas ficam
   em `data/results/protocolo_evolutivo.json`.
4. Comparação entre evolutivo, FFD e solvers (custo, gap e tempo) para a §4 do
   relatório e a segunda apresentação.

### Executar o evolutivo

Na raiz do repositório, o primeiro comando mostra as cargas e os custos da
FFD e do evolutivo em uma instância (`--semente` escolhe a semente, 0 por
padrão). O segundo executa as 111 instâncias com as 10 sementes.

```bash
devenv shell -- python work/alternative-method/evolutivo.py City_1_2022-04-05
devenv shell -- python work/alternative-method/evolutivo.py --todas --processos 2
```

Durante o benchmark, cada execução concluída é gravada em
`data/results/.evolutivo_parcial.csv`. Se a execução for interrompida, o
mesmo comando retoma as que faltam. O arquivo parcial é apagado quando o CSV
final é gravado. O tempo de cada execução começa com a FFD pronta, como nas
descidas da busca local.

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

## Algoritmo evolutivo

O evolutivo foi executado nas 111 instâncias com as 10 sementes, num total de
1.110 execuções. Em cada uma, o script conferiu os identificadores dos
pacotes, como na construtiva, e verificou que o custo não supera o da FFD.
Todas as execuções pararam por estagnação, entre 50 e 85 gerações: nenhuma
atingiu o limite de 200 gerações nem o de 30 s. Como o sorteio depende só da
semente, os custos se repetem em qualquer máquina; só os tempos mudam.

### Ajuste da população

A rodada inicial usou o plano de 30 indivíduos
(`data/results/evolutivo_metrics_pop30.csv` e
`protocolo_evolutivo_pop30.json`). A melhor semente chegou ao ótimo em 110
das 111 instâncias, e as 10 sementes em 107. As quatro exceções foram
`City_26_2022-04-06` (0 de 10 sementes no ótimo), `City_19_2022-04-05`
(1 de 10), `City_58_2022-04-06` (5 de 10) e `City_58_2022-04-05` (9 de 10).

`ajuste_evolutivo.py` comparou quatro configurações nas três primeiras, com
as 10 sementes e limite de 120 s para não cortar as configurações maiores
(todas pararam por estagnação). Cada célula mostra as sementes no ótimo e o
tempo médio por execução; as execuções estão em
`data/results/ajuste_evolutivo.csv`.

| Instância | pop 30, estag 50 (plano) | pop 60, estag 50 | pop 30, estag 150 | pop 60, estag 150 |
|---|---:|---:|---:|---:|
| `City_26_2022-04-06` | 0/10 · 1,3 s | 1/10 · 2,7 s | 1/10 · 3,8 s | 1/10 · 7,9 s |
| `City_19_2022-04-05` | 1/10 · 1,4 s | 7/10 · 3,4 s | 4/10 · 5,2 s | 9/10 · 10,4 s |
| `City_58_2022-04-06` | 5/10 · 6,6 s | 8/10 · 12,8 s | 6/10 · 18,8 s | 8/10 · 35,0 s |

Dobrar a população aumentou as sementes no ótimo nas três instâncias, com
cerca do dobro do tempo. Estender a estagnação para 150 gerações custou mais
tempo para um ganho menor, e combinar as duas mudanças só melhorou
`City_19_2022-04-05`, com cerca de três vezes o tempo da população 60. A
configuração escolhida foi população 60 com estagnação 50. A
`City_26_2022-04-06` passou a ter uma semente no ótimo, o que confirma que o
ótimo dela é alcançável pela representação. Como o ajuste usou instâncias da
própria avaliação, os resultados abaixo tendem a ser otimistas para
instâncias novas.

### Resultados com população 60

| Método | Instâncias no ótimo do Gurobi | Gap médio | Maior gap |
|---|---:|---:|---:|
| FFD | 87 | 1,23% | 19,23% |
| Evolutivo, melhor das 10 sementes | 111 | 0,00% | 0,00% |
| Evolutivo, média das 10 sementes | 108 | 0,03% | 2,90% |

Na linha da média, o gap de cada instância é a média das 10 sementes, e a
instância conta como ótima quando as 10 sementes chegaram ao ótimo. Cada
semente, isoladamente, chegou ao ótimo em 109 a 111 instâncias.

Nas 24 instâncias em que a FFD fica acima do ótimo, a melhor semente atingiu
o ótimo em todas, e as 10 sementes em 21. As exceções são
`City_58_2022-04-06` (8 de 10 sementes no ótimo), `City_19_2022-04-05`
(7 de 10) e `City_26_2022-04-06` (1 de 10); a `City_58_2022-04-05`, quarta
exceção da rodada inicial, passou a ter as 10 sementes no ótimo. As 8
instâncias de grupo único, que a ordem sozinha não melhora, chegaram ao
ótimo nas 10 sementes.

O tempo mediano por execução foi de 0,46 s, a média de 1,23 s (0,59 s na
rodada inicial) e o maior, 13,78 s, em `City_58_2022-04-06`. As 111
instâncias somam 137 s por semente.
Esses tempos vêm de outra máquina, fora do devenv (2 núcleos Intel Xeon em
nuvem, Python 3.13; ver `protocolo_evolutivo.json`), com um núcleo por
execução. Os solvers rodaram no AMD Ryzen AI 9 365 de 20 núcleos de
`protocolo.json`, com 8 threads. Por isso, a comparação de tempo com os
solvers é apenas indicativa. Em `City_58_2022-04-06`, por exemplo, o
evolutivo levou em média 12,80 s, o Gurobi 1,46 s e o HiGHS 2.180,41 s. Para
medir os tempos na mesma máquina dos solvers, basta repetir o benchmark nela;
os custos não mudam.

# Assessment

A construtiva já fornece uma solução inicial e uma linha de base para as
111 instâncias. As 24 instâncias com custo acima do ótimo permitem avaliar
em quais casos a redistribuição de pacotes ou a mudança de ordem reduz o
custo da frota.

A comparação final do grupo incluirá custo, gap e tempo de execução.
O CSV atual da FFD registra os custos e o gap. A medição de tempo ainda
será incorporada à comparação entre os três métodos. Para o evolutivo,
o plano prevê dez sementes por instância.
