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
| 3. Algoritmo evolutivo | Eduarda | Representar cada indivíduo por uma ordem dos pacotes e avaliar seu custo com o decodificador compartilhado. O plano inclui cruzamento OX, mutação por troca, elitismo e a ordem FFD na população inicial. |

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
\mathrm{gap}(\%) =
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