# TRAMA — Catálogo de trabalho pendente

Este documento separa o que já funciona no protótipo do que ainda é necessário
para sustentar alegações mais fortes. Um item só pode ser marcado como concluído
quando possuir implementação, teste e evidência reproduzível compatíveis com a
alegação correspondente.

## Pendências atuais

Dos nove itens que estavam em aberto, EVAL-01, EVAL-05 e EVAL-06 atingiram
os critérios nos escopos dos experimentos publicados. Restam seis.

| Item | Evidência que ainda falta |
|---|---|
| COMP-02 | Relacionar as reservas e capacidades de grafos gerais ao escalonamento TNet, incluindo efeitos compartilhados. |
| COMP-03 | Sintetizar funções e serviços que o backend ainda trata simbolicamente e fechar as restrições de atraso dos blocos com estado. |
| PHY-02 | Caracterizar a arbitragem física e medir reset e sincronização nas interfaces reais. |
| PHY-05 | Corrigir as violações de antena nos TestCPUs, verificar o layout com um fluxo que forneça LVS e validar um protótipo. |
| EVAL-02 | Calibrar as estimativas de energia com medições de uma implementação física correspondente. |
| EVAL-03 | Medir latência com atrasos físicos, vazão sustentável, potência de pico e dispersão entre implementações físicas do mesmo projeto. |

Os testes de compilador, provas formais, simulações e verificações de layout
podem ser reproduzidos sem placa. Uma FPGA permite validar a implementação
FPGA. A calibração dos números de energia em Nangate45 exige uma referência
compatível com o circuito e a tecnologia modelados.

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
| SEM-02 | P0 | Prova | Provar preservação de tipos e segurança da disciplina linear. **Concluído para as regras operacionais do núcleo:** `docs/OPERATIONAL_SEMANTICS.md` prova por indução em cada disparo a preservação de tipos e o balanço global de raízes em grafos arbitrários dessas regras, inclusive com ciclos. Os julgamentos executáveis cobrem os operadores do núcleo. A correspondência mecanizada com todos os operadores do compilador e simulador permanece aberta. | Prova para o núcleo suportado, incluindo fork, drop, merge e filter. |
| SEM-03 | P1 | Prova | Definir e provar condições de determinismo e ordem observável. **Concluído para execuções completas do núcleo acíclico:** indução topológica prova ordem e estado de serviço sob escolhas fixas de merge e uma fila ordenada por serviço. Contraexemplos executáveis mostram que PriorityLeft, PriorityRight e Fair variam com a ordem de chegada mesmo sob uma política fixa. Veja `docs/OPERATIONAL_SEMANTICS.md`. | Teorema com políticas de merge/arbitragem e exemplos de contraexemplo. |
| LANG-01 | P1 | Código | Completar typechecking de efeitos, protocolos/sessões e capacidades além do MVP. **Concluído no escopo da linguagem atual:** operadores finitos, efeitos puros/explícitos, aridade de serviços, valores committed e capacidades lineares possuem casos positivos/negativos; protocolos físicos temporais permanecem em PHY-01. | Casos positivos/negativos e rejeição soundness testados. |
| LANG-02 | P1 | Código | Definir feedback, delay, scan, reduce, window, route e recursão limitada. **Concluído no escopo finito:** todos possuem semântica, lowering, invariantes e testes; feedback exige limite positivo e `iterate` desenrola 0..256 iterações em compile time. | Semântica, lowering, invariantes e testes para cada operador. |
| LANG-03 | P2 | Código | Melhorar diagnósticos, inferência e cobertura da linguagem-fonte. **Concluído para a linguagem suportada:** o compilador fonte valida larguras inteiras positivas e tipos em tuplas, reconhece `SInt` e confere que os campos de escrita vêm do mesmo `Committed<ExecResult>`. Os testes exigem códigos de erro estáveis e compilam e simulam o TestCPU misto pela entrada `trama compile`. | Suite de erros estáveis e exemplos maiores compilando. |

## B. Compilador e refinamento

| ID | Pri. | Tipo | Pendência | Critério de conclusão |
|---|---|---|---|---|
| COMP-01 | P0 | Prova | Provar que lowering fonte → TNet preserva a semântica. **Concluído no núcleo linear/finito auditável:** referência independente + 200 pipelines aleatórios + certificados de indução estrutural verificam todas as regras lineares e detectam lowering mutado; fork/route/merge possuem testes determinísticos separados. Um kernel de proof assistant continua melhoria futura, não requisito do claim atual. | Prova de refinamento para o núcleo e testes diferenciais automatizados. |
| COMP-02 | P0 | Prova | Provar o refinamento TNet → RTL. **Em andamento.** A comparação lê transações do DUT e rejeita datapath alterado. O [fragmento assíncrono](ASYNC_BACKEND_REFINEMENT.md) tem argumento composicional no caso determinístico, provas PDR dos modelos de eventos da FIFO e do merge transacional, e comparação com netlists Yosys. O compilador reconstrói escalonamentos para saídas com merge e para respostas e estado final de um Counter compartilhado em cadeia. Para árvores de merges com fontes independentes, o verificador constrói e reproduz o escalonamento para qualquer profundidade e capacidade positiva sob o contrato digital de transferência. Para o fork reconvergente de um byte com filas unitárias, a alcançabilidade exaustiva prova duplicação em ordem e drenagem nas três políticas. O TestCPU tem comparação direta de respostas, registradores e memória no caminho request-edge, além da prova do núcleo programável. Faltam a relação geral de escalonamento e capacidade, serviços compartilhados e a composição do TestCPU para todos os programas. | Equivalência formal ou prova composicional dos componentes gerados. |
| COMP-03 | P1 | Código | Substituir shells/bridges comportamentais por RTL assíncrono completo. **Em andamento.** O compilador gera mapas inteiros sem sinal com expressões compostas e funções puras nomeadas, materializa cada FIFO adjacente a um merge com a capacidade declarada e instancia FIFO com armazenamento, junção de aridade variável, arbitragem com seleção retida, route, delay, scan, feedback limitado, window, reduce e Counter com uma ou várias chamadas consecutivas à mesma instância. As funções de atualização de `scan`, feedback e `reduce` admitem expressões compostas com os dois operandos. Quatro provas PDR verificam o armazenamento e a ordem das respostas sob pausas arbitrárias no modelo digital. A FIFO ASIC de duas posições possui controle set/reset validado sob backpressure em simulação com atrasos extraídos. Os três árbitros passaram 54 [testes digitais de contenção pós-layout](tooling/OPENROAD_EDA.md#contention-between-two-producers). Faltam funções gerais, compartilhamento fora das cadeias de Counter, caracterização analógica do árbitro e fechamento de atrasos dos componentes com estado. | Todos os componentes usados no caminho principal sintetizáveis e exercitados no RTL real. |
| COMP-04 | P1 | Código | Adicionar fuzzing, geração aleatória de grafos/programas e testes de mutação. **Concluído no escopo MVP:** 200 programas aritméticos, 50 de memória, 50 de controle e 50 grafos acíclicos map/buffer são determinísticos e diferenciais; seed/cobertura é publicada e três mutantes semânticos são detectados. | Bugs injetados são detectados e cobertura é reportada. |
| COMP-05 | P1 | Prova | Garantir alinhamento entre obrigação, SVA, simulador, relatório e origem. **Concluído no escopo atual:** `traceability.json` audita cada obrigação entre origem funcional, nó/semântica, relatório, SVA, trace do simulador e categoria formal; a suíte exige alinhamento total no TestCPU. | Teste automático de rastreabilidade para toda obrigação. |

## C. Verificação formal

| ID | Pri. | Tipo | Pendência | Critério de conclusão |
|---|---|---|---|---|
| FORM-01 | P0 | Código | Fixar e validar versões compatíveis de Yosys, SymbiYosys e solver. **Concluído:** `docker/eda/Dockerfile` fixa OSS CAD Suite `2026-08-30`; a reprodução no container executou formal local sem assertions falhas. | Container/manifesto reproduzível; incompatibilidade detectada antes do run e formal não classificado como falha de propriedade. |
| FORM-02 | P0 | Prova | Construir modelo formal de referência do TestCPU. **Concluído no TestCPU linear:** a referência sequencial está ligada à projeção do pipeline TNet no writeback, com a prova da ordem de commit e o argumento indutivo de correspondência documentados. O harness RTL conecta PC, RegFile e memória com a mesma semântica arquitetural no domínio documentado. | Modelo independente conectado ao estado de pipeline, RegFile e memória. |
| FORM-03 | P0 | Prova | Provar refinamento instrução a instrução do TestCPU. **Concluído no núcleo RTL programável:** a prova por k-indução cobre toda a ISA empacotada, incluindo sequências mistas de aritmética, memória e controle, com igualdade de estado a cada passo e estabilidade após `done`. Veja o [escopo e as hipóteses](FORMAL_COMPLETENESS_PLAN.md#program-driven-rtl-induction). | Prova indutiva para ISA suportada, incluindo estado final. |
| FORM-04 | P0 | Prova | Integrar memória, branches, jumps e flush/rollback na prova. **Concluído para a segurança do pipeline TNet TestCPU:** indução sobre as regras executadas pelo simulador prova commit em ordem, ausência de commits duplicados e bloqueio permanente dos IDs cancelados, para qualquer duração de execução. A prova do núcleo RTL verifica PC e estado arquitetural. O vínculo composicional para programas arbitrários permanece em COMP-02. | Provas reproduzíveis para cancelamento e commit em ordem no pipeline TNet e para PC e efeitos arquiteturais no RTL. |
| FORM-05 | P1 | Prova | Provar liveness, ausência de deadlock e fairness sob hipóteses explícitas. **Concluído no núcleo cíclico de taxa unitária e no árbitro local:** a marcação inicial de dados e créditos prova ausência de deadlock e disparos infinitos em grafos fechados conectados, sem limite de horizonte, ou produz um ciclo vazio que bloqueia. O merge Fair tem prova local sob contenção persistente e consumidor pronto. Operadores de taxa variável e interfaces abertas exigem contratos próprios. | Hipóteses mínimas auditadas e propriedades bounded/indutivas passando. |
| FORM-06 | P1 | Prova | Remover obrigações `report_only`/`unsupported` do claim escolhido. **Concluído para o claim estreito publicado:** `scoped_formal_completeness.json` inclui sete provas RTL/protocolo/progresso executadas e zero `report_only`/`unsupported`; obrigações globais excluídas continuam listadas e mantêm o claim de CPU completa como incompleto. | `formal_completeness` compatível com a alegação publicada. |
| FORM-07 | P1 | Código | Adicionar cobertura formal de memória, PC, flush e interfaces de serviço. **Concluído no escopo dos componentes RTL atuais:** memória, próximo-PC, branch, flush e handshake possuem harnesses não-placeholder executados; a composição global permanece em FORM-04/06. | Harnesses não-placeholder com cobertura publicada. |

## D. Backend assíncrono e implementação física

| ID | Pri. | Tipo | Pendência | Critério de conclusão |
|---|---|---|---|---|
| PHY-01 | P0 | Prova | Formalizar o protocolo bundled-data e seus atrasos permitidos. **Concluído no escopo RTL por componente:** o contrato formal assume estabilidade da fonte durante a transação e prova estabilidade/ordem de dados e controle para buffer, map e fork. O atendimento físico dos atrasos derivados permanece em PHY-03/04. | Hipóteses de atraso e estabilidade de dados verificadas por componente. |
| PHY-02 | P0 | Experimento | Validar metastabilidade, reset e sincronização nas interfaces reais. **Em andamento.** O TestCPU roteado em Nangate45 passou simulação de reset e retomada e tem folgas positivas de recovery/removal. A FIFO com controle set/reset retomou após reset com dois tokens pendentes nos seis testes SDF de Nangate45. A prova do núcleo com clock condicionado requer reset estabilizado antes da emissão. Um traço formal reproduz a colisão entre reset e escrita. Falta caracterização de metastabilidade e validação em hardware. | Análise específica de implementação e casos de reset/retomada. |
| PHY-03 | P0 | Código | Gerar constraints assíncronas reais e delay matching. **Concluído para o circuito escalar em Nangate45.** As constraints identificam as portas físicas, o OpenROAD implementa o atraso mínimo da requisição e o STA pós-route do novo layout mede separação de 0,865 ns. O circuito usa SDC específica da topologia. | Constraints derivadas do backend e verificadas pela ferramenta física. |
| PHY-04 | P1 | Experimento | Executar gate-level, place-and-route e pós-layout simulation. **Concluído para o circuito escalar em Nangate45.** A simulação do netlist roteado anotou atrasos de células e interconexões e verificou todas as 256 entradas. Os resultados do TestCPU abrangem STA, reset e equivalência funcional em escopos específicos. | Equivalência e violações reportadas para uma tecnologia definida. |
| PHY-05 | P1 | Experimento | Avaliar DRC/LVS/timing e, posteriormente, protótipo físico. **Em andamento.** O escalar passou DRC e LVS em Sky130HD. Seis dos sete layouts isolados têm DRC limpo em Nangate45. O FIFO de profundidade 2 tem uma violação de antena no floorplan original. O novo [layout compacto](tooling/OPENROAD_EDA.md#depth-two-fifo-layout-verification) tem DRC limpo e a versão Sky130HD passou DRC e LVS. O primeiro TestCPU em Nangate45 tem 27 violações de antena. Nos dois TestCPUs programáveis completos, o KLayout encontrou 24 violações de antena no request-edge e 31 no síncrono. Ambos têm zero violações no roteador detalhado. O fluxo Nangate45 sinaliza LVS indisponível. Falta protótipo físico. | Relatórios completos; silicon claim somente após medição real. |
| PHY-06 | P2 | Código | Integrar OpenLane/OpenROAD de ponta a ponta. **Concluído no fluxo OpenROAD.** A imagem fixada produz GDS, ODB, Verilog, SPEF e relatórios de verificação usando os [comandos do fluxo roteado](tooling/OPENROAD_EDA.md). | Fluxo automatizado reproduzível com artefatos e falhas honestas. |

## E. Energia, desempenho e comparação

| ID | Pri. | Tipo | Pendência | Critério de conclusão |
|---|---|---|---|---|
| EVAL-01 | P0 | Código | Criar baseline síncrona funcionalmente equivalente. **Concluído para o TestCPU programável.** A baseline e o núcleo request-edge têm [provas indutivas da ISA](FORMAL_COMPLETENESS_PLAN.md) e executam o mesmo programa com fetch, desvios e acessos à memória. O [par ECP5](tooling/DOCKER_EDA.md#matched-programmable-ecp5-cores) passou os três perfis de emissão no netlist mapeado e atingiu 12 MHz nas cinco sementes de cada variante. | Mesmo workload, largura, tecnologia, biblioteca e qualidade de otimização. |
| EVAL-02 | P0 | Experimento | Medir energia/potência reais ou pós-síntese calibradas. **Em andamento.** Os dois núcleos programáveis e o par de emissão têm [estimativas de potência e energia](tooling/OPENROAD_EDA.md#matched-programmable-asics) para três perfis, com VCD do netlist roteado, SPEF e Liberty. Falta calibrar a estimativa com uma medição de referência. | VCD/SAIF, capacitâncias/biblioteca e metodologia publicados. |
| EVAL-03 | P0 | Experimento | Comparar energia por evento, área, vazão, latência e potência. **Em andamento.** A [comparação de emissão](tooling/OPENROAD_EDA.md#matched-issue-experiment) publica área, vazão aplicada, energia por instrução, potência média e o máximo entre quatro janelas iguais para cada perfil. Os dois núcleos programáveis agora têm área roteada, potência, energia por instrução, vazão aplicada e 17 amostras de timing. Nos dois netlists, o p99 do intervalo entre conclusões de instruções foi de 50, 400 e 650 ns em um laço de 64 iterações nos perfis denso, esparso e em rajadas. A medida inclui a espera pela emissão. Faltam latência com atrasos físicos, pico instantâneo, vazão máxima experimental e intervalos entre réplicas ASIC. | Tabelas e intervalos para cargas esparsas, densas e em rajada. |
| EVAL-04 | P1 | Experimento | Ampliar workloads e evitar conclusão baseada em fixtures pequenos. **Concluído no nível funcional/abstrato:** suite pública determinística cobre aritmética densa/esparsa, memória em rajada, controle adversarial e mistura; cada caso compara referência e baseline. | Benchmark suite representativa, pública e com casos favoráveis/desfavoráveis. |
| EVAL-05 | P1 | Experimento | Medir custo de buffers, arbitragem, controle e compilação. **Concluído para os pipelines medidos.** O [levantamento com hierarquia e síntese plana](tooling/OPENROAD_EDA.md#area-of-complete-designs) atribui toda a área do pipeline gerado às três FIFOs, ao árbitro e ao serviço. Nos dois TestCPUs completos mede área por módulo, tempo de compilação e memória de pico na mesma biblioteca. A varredura isolada cobre quatro capacidades e duas políticas. | Breakdown que explique ganhos e perdas da abordagem. |
| EVAL-06 | P1 | Experimento | Fazer análise de sensibilidade a capacidade, contenção, atraso e taxa de eventos. **Concluído nas faixas ensaiadas.** A área de FIFO cobre capacidades 1, 2, 4 e 8. O ensaio SDF da FIFO de duas posições cobre três pausas e duas entradas de atraso. A [varredura de contenção](tooling/OPENROAD_EDA.md#contention-between-two-producers) mede nove diferenças de chegada nas três políticas. Nos [núcleos completos](tooling/OPENROAD_EDA.md#matched-programmable-asics), só o síncrono atende a 8,55 ns. A redução estimada de energia do request-edge ultrapassa 10% nos perfis esparso e em rajadas, e fica em 6,2% no denso. Os limites se aplicam aos layouts, à biblioteca e às cargas publicados. | Fronteiras onde TRAMA ganha, empata ou perde. |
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

O protótipo tem provas indutivas de segurança do commit TNet e de refinamento
arquitetural do núcleo RTL programável, além de layouts, timing extraído e
estimativas de potência em escopos definidos. As evidências e seus limites
estão na [matriz de alegações](CLAIMS_MATRIX.md).
