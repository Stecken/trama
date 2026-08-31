# TRAMA — Catálogo de trabalho pendente

Este documento separa o que já funciona no protótipo do que ainda é necessário
para sustentar alegações mais fortes. Um item só pode ser marcado como concluído
quando possuir implementação, teste e evidência reproduzível compatíveis com a
alegação correspondente.

## Legenda

- **P0**: bloqueia uma alegação central ou a reprodução confiável.
- **P1**: necessário para uma avaliação científica convincente.
- **P2**: expansão de escopo ou melhoria posterior.
- **Código**: falta implementar comportamento ou ferramenta.
- **Prova**: o comportamento existe, mas ainda não está demonstrado para todos
  os casos da alegação.
- **Experimento**: falta medir contra uma referência externa ou física.
- **Documentação**: falta especificar limites, hipóteses ou procedimento.

## A. Fundamentos e linguagem

| ID | Pri. | Tipo | Pendência | Critério de conclusão |
|---|---|---|---|---|
| SEM-01 | P0 | Prova | Definir formalmente a semântica operacional/denotacional de tokens, canais, buffers, efeitos e serviços. **Concluído no núcleo executável finito:** `docs/OPERATIONAL_SEMANTICS.md` e `trama/core_semantics.py` cobrem transições, FIFO/capacidade/backpressure, efeitos e serviços com invariantes derivados; uma prova mecanizada não limitada permanece expansão futura. | Especificação matemática executável e teoremas ou invariantes derivados dela. |
| SEM-02 | P0 | Prova | Provar preservação de tipos e segurança da disciplina linear. **Em andamento forte:** conservação de raízes e julgamentos executáveis de preservação cobrem map/filter/fork/drop/join/merge/serviço; o frontend rejeita duplicação implícita, descarte não explícito e shadowing. Falta apenas indução mecanizada sobre grafos arbitrários para um claim ilimitado. | Prova para o núcleo suportado, incluindo fork, drop, merge e filter. |
| SEM-03 | P1 | Prova | Definir e provar condições de determinismo e ordem observável. **Em andamento:** políticas e estado Fair são explícitos, política ausente é rejeitada, contraexemplo observável é executável e o árbitro RTL Fair prova alternância sob contenção persistente; falta teorema composicional de grafos. | Teorema com políticas de merge/arbitragem e exemplos de contraexemplo. |
| LANG-01 | P1 | Código | Completar typechecking de efeitos, protocolos/sessões e capacidades além do MVP. **Concluído no escopo da linguagem atual:** operadores finitos, efeitos puros/explícitos, aridade de serviços, valores committed e capacidades lineares possuem casos positivos/negativos; protocolos físicos temporais permanecem em PHY-01. | Casos positivos/negativos e rejeição soundness testados. |
| LANG-02 | P1 | Código | Definir feedback, delay, scan, reduce, window, route e recursão limitada. **Concluído no escopo finito:** todos possuem semântica, lowering, invariantes e testes; feedback exige limite positivo e `iterate` desenrola 0..256 iterações em compile time. | Semântica, lowering, invariantes e testes para cada operador. |
| LANG-03 | P2 | Código | Melhorar diagnósticos, inferência e cobertura da linguagem-fonte. | Suite de erros estáveis e exemplos maiores compilando. |

## B. Compilador e refinamento

| ID | Pri. | Tipo | Pendência | Critério de conclusão |
|---|---|---|---|---|
| COMP-01 | P0 | Prova | Provar que lowering fonte → TNet preserva a semântica. **Concluído no núcleo linear/finito auditável:** referência independente + 200 pipelines aleatórios + certificados de indução estrutural verificam todas as regras lineares e detectam lowering mutado; fork/route/merge possuem testes determinísticos separados. Um kernel de proof assistant continua melhoria futura, não requisito do claim atual. | Prova de refinamento para o núcleo e testes diferenciais automatizados. |
| COMP-02 | P0 | Prova | Provar TNet → RTL, não apenas comparar observáveis em simulação. **Em andamento:** ALU, seleção de efeitos, handshake, RegFile e memória usados pelo datapath possuem provas composicionais/k-indutivas; um relatório liga as provas à checagem RTL da fixture. Faltam programas mistos em um único teorema, controle e composição TNet global. | Equivalência formal ou prova composicional dos componentes gerados. |
| COMP-03 | P1 | Código | Substituir shells/bridges comportamentais por RTL assíncrono completo. **Em andamento:** datapath request-edge possui RegFile/ALU/memória e um core program-driven executa PC/Jump/Beq/Bne/flush; RTL real passa aritmética, load/store, branch e rollback. O core programável sintetiza genericamente (97.904 células, memória mapeada em lógica), mas ainda falta implementação delay-robust e mapeamento adequado de RAM. | Todos os componentes usados no caminho principal sintetizáveis e exercitados no RTL real. |
| COMP-04 | P1 | Código | Adicionar fuzzing, geração aleatória de grafos/programas e testes de mutação. **Concluído no escopo MVP:** 200 programas aritméticos, 50 de memória, 50 de controle e 50 grafos acíclicos map/buffer são determinísticos e diferenciais; seed/cobertura é publicada e três mutantes semânticos são detectados. | Bugs injetados são detectados e cobertura é reportada. |
| COMP-05 | P1 | Prova | Garantir alinhamento entre obrigação, SVA, simulador, relatório e origem. **Concluído no escopo atual:** `traceability.json` audita cada obrigação entre origem funcional, nó/semântica, relatório, SVA, trace do simulador e categoria formal; a suíte exige alinhamento total no TestCPU. | Teste automático de rastreabilidade para toda obrigação. |

## C. Verificação formal

| ID | Pri. | Tipo | Pendência | Critério de conclusão |
|---|---|---|---|---|
| FORM-01 | P0 | Código | Fixar e validar versões compatíveis de Yosys, SymbiYosys e solver. **Concluído:** `docker/eda/Dockerfile` fixa OSS CAD Suite `2026-08-30`; a reprodução no container executou formal local sem assertions falhas. | Container/manifesto reproduzível; incompatibilidade detectada antes do run e formal não classificado como falha de propriedade. |
| FORM-02 | P0 | Prova | Construir modelo formal de referência do TestCPU. **Em andamento:** harnesses independentes definem cada opcode e um modelo sequencial separado do RTL; o modelo está conectado ao RegFile completo, e a memória usada pelo núcleo prova write/stability/read para word arbitrário. Faltam PC, pipeline e composição global. | Modelo independente conectado ao estado de pipeline, RegFile e memória. |
| FORM-03 | P0 | Prova | Provar refinamento instrução a instrução do TestCPU. **Em andamento:** transição local cobre MovImm/Add/AddImm/Sub/And/Or/Xor/Load/Store; igualdade dos 32 registradores passa por k-indução para sequências aritméticas simbólicas arbitrárias. Faltam sequências stateful de memória e controle. | Prova indutiva para ISA suportada, incluindo estado final. |
| FORM-04 | P0 | Prova | Integrar memória, branches, jumps e flush/rollback na prova. **Em andamento:** memória e controle de próximo-PC/Jump/Beq/Bne/flush possuem provas k-indutivas/combinacionais; RTL program-driven reproduz PC, estado e flushes das fixtures. Falta um único teorema temporal cobrindo composição e tokens cancelados. | Uma prova coerente cobre PC, tokens cancelados e estado arquitetural. |
| FORM-05 | P1 | Prova | Provar liveness, ausência de deadlock e fairness sob hipóteses explícitas. **Em andamento:** sob consumidores sempre prontos, buffer/fork/join provam progresso imediato; merge Fair agora usa round-robin request-edge e prova alternância sob contenção persistente. Falta liveness global para grafos cíclicos e ambientes temporais não limitados. | Hipóteses mínimas auditadas e propriedades bounded/indutivas passando. |
| FORM-06 | P1 | Prova | Remover obrigações `report_only`/`unsupported` do claim escolhido. **Concluído para o claim estreito publicado:** `scoped_formal_completeness.json` inclui sete provas RTL/protocolo/progresso executadas e zero `report_only`/`unsupported`; obrigações globais excluídas continuam listadas e mantêm o claim de CPU completa como incompleto. | `formal_completeness` compatível com a alegação publicada. |
| FORM-07 | P1 | Código | Adicionar cobertura formal de memória, PC, flush e interfaces de serviço. **Concluído no escopo dos componentes RTL atuais:** memória, próximo-PC, branch, flush e handshake possuem harnesses não-placeholder executados; a composição global permanece em FORM-04/06. | Harnesses não-placeholder com cobertura publicada. |

## D. Backend assíncrono e implementação física

| ID | Pri. | Tipo | Pendência | Critério de conclusão |
|---|---|---|---|---|
| PHY-01 | P0 | Prova | Formalizar o protocolo bundled-data e seus atrasos permitidos. **Concluído no escopo RTL por componente:** o contrato formal assume estabilidade da fonte durante a transação e prova estabilidade/ordem de dados e controle para buffer, map e fork. O atendimento físico dos atrasos derivados permanece em PHY-03/04. | Hipóteses de atraso e estabilidade de dados verificadas por componente. |
| PHY-02 | P0 | Experimento | Validar metastabilidade, reset e sincronização nas interfaces reais. **Em andamento:** reset inicial, reset entre transações e retomada request-edge passam em simulação RTL com VCD. Metastabilidade analógica e skew da árvore de reset exigem biblioteca, layout e caracterização física. | Análise específica de implementação e casos de reset/retomada. |
| PHY-03 | P0 | Código | Gerar constraints assíncronas reais e delay matching. **Em andamento:** cada canal gera limites SDC de dados/controle e `async_constraints.json` audita margem positiva; os nomes pós-mapeamento e as margens ainda precisam ser verificados por STA pós-route. | Constraints derivadas do backend e verificadas pela ferramenta física. |
| PHY-04 | P1 | Experimento | Executar gate-level, place-and-route e pós-layout simulation. **Em andamento:** baseline síncrona passa packing/place/route iCE40 HX8K (353/7680 LCs, fmax reportado ~72,85 MHz a 12 MHz) e gera bitstream; isso não cobre RTL assíncrono, ASIC nem pós-layout simulation. | Equivalência e violações reportadas para uma tecnologia definida. |
| PHY-05 | P1 | Experimento | Avaliar DRC/LVS/timing e, posteriormente, protótipo físico. | Relatórios completos; silicon claim somente após medição real. |
| PHY-06 | P2 | Código | Integrar OpenLane/OpenROAD de ponta a ponta. | Fluxo automatizado reproduzível com artefatos e falhas honestas. |

## E. Energia, desempenho e comparação

| ID | Pri. | Tipo | Pendência | Critério de conclusão |
|---|---|---|---|---|
| EVAL-01 | P0 | Código | Criar baseline síncrona funcionalmente equivalente. **Em andamento:** RTL single-issue cobre aritmética, memória e controle e passa os fixtures com VCD/netlist/stats; ainda falta mapear ambas as implementações na mesma biblioteca física. | Mesmo workload, largura, tecnologia, biblioteca e qualidade de otimização. |
| EVAL-02 | P0 | Experimento | Medir energia/potência reais ou pós-síntese calibradas. | VCD/SAIF, capacitâncias/biblioteca e metodologia publicados. |
| EVAL-03 | P0 | Experimento | Comparar energia por evento, área, vazão, latência e potência. **Em andamento:** matriz auditável consome VCD dos dois RTLs e rejeita métricas incompatíveis; faltam biblioteca comum, P&R/potência e workloads amplos. | Tabelas e intervalos para cargas esparsas, densas e em rajada. |
| EVAL-04 | P1 | Experimento | Ampliar workloads e evitar conclusão baseada em fixtures pequenos. **Concluído no nível funcional/abstrato:** suite pública determinística cobre aritmética densa/esparsa, memória em rajada, controle adversarial e mistura; cada caso compara referência e baseline. | Benchmark suite representativa, pública e com casos favoráveis/desfavoráveis. |
| EVAL-05 | P1 | Experimento | Medir custo de buffers, arbitração, controle e compilação. **Em andamento:** breakdown reproduzível por operador identifica serviços (30%) e operand-read (25%) como maiores custos no modelo abstrato; custo físico de RAM, arbitragem e controle requer biblioteca/P&R. | Breakdown que explique ganhos e perdas da abordagem. |
| EVAL-06 | P1 | Experimento | Fazer análise de sensibilidade a capacidade, contenção, atraso e taxa de eventos. **Em andamento:** capacidade 1/2/4/8, cinco níveis de contenção, quatro escalas de atraso e três perfis de eventos são publicados; o relatório preserva o resultado negativo de capacidade no scheduler untimed e recusa fronteira física sem potência/timing comum. | Fronteiras onde TRAMA ganha, empata ou perde. |
| EVAL-07 | P1 | Documentação | Definir antes os critérios de “melhor que métodos atuais”. **Concluído:** `docs/EVALUATION_PROTOCOL.md` fixa baseline, ambiente comum, métricas, guardrails e limiar de 10% antes das medições físicas. | Hipóteses, métricas, baseline e limiares registrados antes da medição. |

## F. Reprodutibilidade e publicação

| ID | Pri. | Tipo | Pendência | Critério de conclusão |
|---|---|---|---|---|
| REPRO-01 | P0 | Código | Fazer a reprodução completa passar em ambiente fixado. **Concluído:** script integral passa no ambiente local e no Docker EDA fixado. | Testes, simulação, HDL, síntese e formal com versões registradas. |
| REPRO-02 | P1 | Código | Separar claramente falha de ferramenta, falha de prova e resultado incompleto. **Concluído:** estados ausente/incompatível/falha/incompleto/pass são testados e formal incompleto não vira pass. | Classificação testada e sem falso `passed`. |
| REPRO-03 | P1 | Documentação | Publicar comandos, hashes, versões, seeds, artefatos e limitações. **Concluído no artefato:** Docker/comandos são publicados e `reproduction_manifest.json` registra commit, dirty state, hashes, ferramentas e seed. | Terceiro reproduz os números sem conhecimento interno do projeto. |
| REPRO-04 | P1 | Documentação | Consolidar especificação, artigo e README para não contradizer versões. **Concluído:** `docs/CLAIMS_MATRIX.md` é a fronteira normativa e a avaliação deixou de alegar exclusão de recursos já implementados. | Uma matriz de claims aponta para evidência e limitações atuais. |

## Ordem de execução

1. FORM-01 e REPRO-01: tornar a verificação reproduzível.
2. EVAL-01 e EVAL-07: congelar a comparação científica.
3. SEM-01, SEM-02, COMP-01 e COMP-02: estabelecer os teoremas centrais.
4. FORM-02 a FORM-04: fechar a prova end-to-end do TestCPU.
5. PHY-01 a PHY-04: validar o backend físico.
6. EVAL-02 a EVAL-06: medir vantagem, limites e regressões.
7. Expandir LANG, PHY-06 e demais itens P2 conforme os resultados.

Até os itens P0 das seções C, D e E serem concluídos, a alegação máxima
defensável permanece: **protótipo executável com checagens estruturais,
simulação de referência, equivalência observável, síntese preliminar e provas
locais bounded**.
