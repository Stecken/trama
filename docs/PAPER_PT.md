# TRAMA: uma Linguagem Funcional de Recursos para Hardware Assincrono Verificavel

Este manuscrito descreve o artefato original do TestCPU. A
[matriz de alegações](CLAIMS_MATRIX.md) reúne as evidências da versão atual.

## Resumo

TRAMA, a Typed Resource Asynchronous Mesh Architecture, e uma proposta de
linguagem e metodologia de compilacao para descrever hardware assincrono a
partir de programas funcionais de fluxo de tokens. Em vez de expor o projetista
a sinais de requisicao, reconhecimento, temporizacao local e composicao manual
de protocolos, TRAMA modela computacao como uma rede tipada de recursos
lineares. Tokens fluem por canais finitos, operadores de fluxo transformam esses
tokens, servicos representam estado arquitetural, efeitos tornam mutacao
explicita e fronteiras `Speculative<T>`/`Committed<T>` impedem que resultados
tentativos alcancem estado persistente sem uma etapa de commit.

Este artigo apresenta a tese de TRAMA, seu modelo semantico, a arquitetura do
compilador, a disciplina de recursos, o backend de handshake bundled-data em
quatro fases e a pilha de validacao do prototipo atual. O artefato inclui
linguagem-fonte MVP, grafo TNet executavel, geracao de SystemVerilog estrutural,
contabilidade de tokens, checagem de invariantes de grafo, simulacao de
referencia, equivalencia observavel HDL/TNet quando as ferramentas estao
disponiveis, harnesses formais locais e estimativa abstrata de atividade e
energia. A avaliacao usa tres estudos de caso: um pipeline de eventos, TestCPU
e uma camada de tokens estruturados inspirada em um pequeno subconjunto RISC-V.
Os resultados devem ser lidos como evidencia metodologica: TRAMA ainda nao
fornece prova formal completa de CPU, fechamento fisico de temporizacao, nem
energia calibrada em joules.

**Palavras-chave:** hardware assincrono, linguagens funcionais, tipos lineares,
fluxo de dados, compiladores de hardware, verificacao formal, SystemVerilog.

## 1. Introducao

Circuitos sincronos dominam o projeto digital moderno porque um relogio global
simplifica a coordenacao. Essa escolha tambem impoe uma disciplina rigida:
mesmo quando a atividade util e esparsa, a arquitetura de controle, a
temporizacao e muitas interfaces sao organizadas ao redor de ciclos globais.
Tecnicas como clock gating reduzem parte do custo, mas nao removem a tensao
fundamental entre eventos irregulares e uma grade temporal fixa.

Hardware assincrono oferece uma alternativa: componentes comunicam
disponibilidade e aceitacao localmente, normalmente por protocolos de
handshake. Essa abordagem pode ser especialmente atraente para cargas
event-driven, pipelines elasticos e aceleradores com longos periodos ociosos.
O problema e que a dificuldade muda de lugar. O projetista precisa raciocinar
sobre protocolos locais, backpressure, buffers, arbitros, ciclos, efeitos sobre
estado e propriedades de progresso. Uma implementacao incorreta pode duplicar
tokens, descartar eventos, criar ciclos sem armazenamento ou permitir que
estado arquitetural seja modificado fora da ordem correta.

TRAMA explora uma hipotese de compilacao: a assincronia nao deve ser programada
manualmente; ela deve emergir da compilacao de uma linguagem funcional,
tipada e consciente de recursos para redes de handshake formalmente
constrangidas. O programador descreve computacao, streams, servicos, efeitos,
protocolos e contratos. O compilador elabora a rede, os buffers, os artefatos
HDL, as propriedades locais, os relatorios e as obrigacoes formais.

A pergunta de pesquisa e:

> Uma linguagem funcional restrita, com streams lineares, efeitos explicitos e
> protocolos tipados, pode compilar para hardware assincrono de handshake
> enquanto gera automaticamente propriedades uteis de seguranca e progresso?

Este artigo nao afirma que TRAMA substitui Verilog, prova todo hardware
assincrono, resolve metastabilidade ou produz um ASIC pronto para tapeout. A
contribuicao e mais estreita: demonstrar uma metodologia reprodutivel para uma
classe pequena, mas significativa, de aceleradores e pipelines orientados a
eventos.

## 2. Contribuicoes

O prototipo TRAMA combina quatro ideias em uma unica pilha experimental.

1. **Uma linguagem orientada a recursos para hardware assincrono.** Streams,
   tokens, canais, efeitos e servicos aparecem no nivel da linguagem, enquanto
   sinais `req`/`ack` ficam no backend.

2. **Uma disciplina linear para fluxo de tokens.** Duplicacao, descarte e merge
   nao sao implicitos: `fork`, `drop`, `filter` e `merge` tornam mudancas de
   cardinalidade e ordenacao visiveis.

3. **Uma arquitetura de compilacao com uma espinha semantica comum.** O grafo
   TNet alimenta simulacao, geracao de HDL, relatorios, contabilidade de
   tokens, invariantes estruturais e metricas de atividade.

4. **Uma pilha de evidencia honesta.** O artefato diferencia checagens
   estaticas, simulacao contra referencia, equivalencia observavel, sintese,
   harnesses formais locais, placeholders, resultados incompletos e falhas de
   ferramenta.

## 3. Modelo Semantico

Um programa TRAMA denota uma rede de computacoes em interacao, nao uma sequencia
de instrucoes. As entidades centrais sao:

```trama
Token<T>
Stream<T>
Channel<T, Protocol, Capacity>
Node
Service
Effect<T>
Speculative<T>
Committed<T>
```

Um `Stream<T>` representa uma sequencia temporal de tokens lineares com payload
`T`. Um `Channel<T, P, C>` e a forma elaborada de transporte: tipo do payload,
protocolo `P` e capacidade finita `C`. Um no pode disparar quando seus tokens de
entrada necessarios estao disponiveis e suas saidas conseguem aceitar os tokens
produzidos. A semantica-fonte nao possui relogio global.

O ponto decisivo e que tokens sao recursos. Em uma fronteira de grafo, um token
deve ser consumido exatamente uma vez, salvo quando um operador explicito
documenta outra cardinalidade. Um `map` consome um token e produz um token. Um
`filter` consome um token e produz zero ou um. Um `fork` duplica um token apenas
quando todos os consumidores podem aceita-lo. Um `merge` combina fontes apenas
com politica declarada.

Essa disciplina permite que o compilador gere uma contabilidade conservadora:
quais nos preservam tokens, quais filtram, quais duplicam, quais juntam streams
e quais dependem de arbitragem. Essa informacao aparece nos relatorios e serve
como base para checagens estruturais e estimativa de atividade.

## 4. Linguagem Fonte

O MVP da linguagem-fonte suporta tipos de inteiros de largura fixa, booleanos,
records, enums, funcoes puras e pipelines de stream. Um pipeline de eventos pode
ser escrito como:

```trama
fn pipeline(input: Stream<Event>) -> Stream<Event> {
  input
    |> filter(fn e => classify(e) != Drop)
    |> map(transform)
    |> buffer(depth = 2)
}
```

Funcoes puras sao candidatas naturais a unidades combinacionais encapsuladas
por controle de handshake. Efeitos usam `map_effect` e servicos explicitos:

```trama
fn writeback(results: Stream<Committed<Result>>, regs: RegFile) -> Stream<Ack> {
  results |> map_effect(fn r =>
    regs.write(r.rd, r.value)
  )
}
```

O compilador rejeita escrita de estado arquitetural a partir de valores
especulativos. A forma correta e passar pelo limite de commit:

```trama
results
  |> map(fn r => speculative(r))
  |> commit_in_order
  |> map_effect(fn committed =>
       regs.write(committed.rd, committed.value))
```

Esse modelo nao tenta reproduzir uma linguagem funcional geral. Recursao
irrestrita, alocacao dinamica sem limite, comportamento higher-order de runtime
e protocolos recursivos nao guardados ficam fora do escopo do MVP. A restricao e
intencional: o objetivo e gerar hardware sintetizavel, analisavel e
formalmente auditavel.

## 5. Pipeline de Compilacao

A arquitetura pretendida do compilador e:

```text
source.trama
  -> parser
  -> AST
  -> typechecker
  -> linearity checker
  -> effect checker
  -> protocol/session checker
  -> normalized core
  -> TIR
  -> TNet
  -> buffer/cycle analysis
  -> THIR
  -> protocol elaboration
  -> formal property generation
  -> SystemVerilog / netlist generation
  -> simulation and reports
```

O prototipo atual implementa uma versao pequena, mas executavel, desse caminho.
TNet e o ponto de convergencia mais importante. Ele contem nos, portas, canais,
tipos de payload, protocolos, capacidades, efeitos, pontos de arbitragem e
metadados de origem. O mesmo TNet e usado para simulacao abstrata, geracao de
`tnet.json`, visualizacao `graph.dot`, relatorios, contabilidade de tokens,
invariantes estruturais e alimentacao do backend.

THIR e a representacao de protocolo: componentes como `Fork`, `Join`, `FIFO`,
`Map`, `Filter`, `Merge`, arbitros e adaptadores de servico. O backend inicial
usa handshake bundled-data em quatro fases:

```text
sender places data
sender raises req
receiver samples data and raises ack
sender lowers req
receiver lowers ack
```

As obrigacoes de temporizacao bundled-data sao explicitadas como suposicoes do
backend. TRAMA nao as transforma, no estado atual, em fechamento fisico de
layout.

## 6. Invariantes de Grafo

A partir da versao 2.9, TRAMA possui um checador nativo de invariantes sobre
TNet. Ele roda antes de HDL, sintese ou ferramentas formais externas. Suas
checagens incluem:

- cada canal conecta exatamente um produtor e um consumidor;
- fanout implicito e proibido;
- merge implicito e proibido;
- descarte implicito e proibido;
- ciclos sem buffer, delay ou FIFO sao rejeitados;
- pontos de arbitragem precisam ser explicitos;
- chamadas de servico carregam dominio de ordenacao;
- servicos de estado arquitetural possuem restricao de escritor visivel;
- fronteiras `Speculative<T>`/`Committed<T>` sao expostas;
- escritas de estado arquitetural exigem valores committed.

Essas checagens nao provam liveness, equivalencia funcional completa ou
temporizacao fisica. Ainda assim, removem uma classe importante de erros antes
que o projeto alcance ferramentas mais caras.

## 7. Efeitos, Servicos e Estado Arquitetural

TRAMA evita estado global mutavel direto. Componentes persistentes sao
servicos. O prototipo inclui `RegFile` e `MemoryService`.

`RegFile` modela registradores arquiteturais, incluindo a convencao de que
`x0` e fixo em zero no demonstrador TestCPU. Escritas em `RegFile` exigem
`Committed<T>`.

`MemoryService` modela memoria arquitetural orientada a palavras. Enderecos sao
`UInt<32>` e devem ser alinhados em 4 bytes. Leituras ausentes retornam zero;
escritas mascaram para 32 bits e exigem valor committed. Chamadas ao mesmo
servico compartilham `ordering_domain=service:<id>`.

Essa abordagem trata memoria e registradores como endpoints de protocolo
tipados. Em vez de esconder efeitos em funcoes, o grafo preserva onde o estado
e lido, onde e escrito, em qual dominio de ordenacao, e quais obrigacoes
acompanham cada chamada.

## 8. Demonstradores

### 8.1 Pipeline de Eventos

O primeiro estudo de caso e um pipeline simples:

```text
Input -> Filter -> Transform -> FIFO(depth=2) -> Output
```

Ele demonstra a base do MVP: `filter`, `map`, `buffer`, backpressure e
contabilidade de tokens. A propriedade principal e local: `filter` produz zero
ou um token por entrada; `map` produz exatamente um; `buffer` preserva ordem FIFO
e respeita capacidade.

### 8.2 TestCPU

TestCPU e o demonstrador canonico. Ele nao e RISC-V e nao e uma CPU completa. O
grafo representa um pipeline processador-minimo:

```trama
fn testcpu(instrs: Stream<Instr>) -> Stream<Ack> {
  instrs
    |> decode
    |> read_operands(regs0)
    |> execute_alu
    |> map(fn r => speculative(r))
    |> commit_in_order
    |> map_effect(fn committed => regs0.write(committed.rd, committed.value))
}
```

As instrucoes suportadas incluem `Nop`, `MovImm`, `Add`, `AddImm`, `Sub`, `And`,
`Or`, `Xor`, `Load`, `Store`, `Jump`, `Beq` e `Bne`. O fluxo com `Load`/`Store`
usa `MemoryService`; o fluxo com branch/jump usa um modelo de PC de referencia
e registra decisoes de branch. A partir da versao 2.4, o artefato tambem
registra traces limitados de flush/rollback para redirecionamentos tomados.

A comparacao de estado final com um interpretador sequencial de referencia e
uma obrigacao de simulacao/referencia. Ela nao e, ainda, uma prova formal
completa de refinamento de CPU.

### 8.3 Subconjunto Tiny RISC-V-like

A versao 2.5 adiciona uma camada de tokens estruturados inspirada em RISC-V:
`ADD`, `ADDI`, `SUB`, `AND`, `OR`, `XOR`, `LW`, `SW`, `BEQ` e `BNE`. Esses
tokens sao mapeados para operacoes TestCPU existentes. Nao ha decodificacao
binaria, ABI, ELF, privilegio, CSR, traps, atomicos, fences ou semantica completa
de memoria RISC-V.

O valor dessa camada nao e reivindicar compatibilidade ISA completa. Ela torna o
fixture mais familiar e exercita aritmetica, memoria e branch dentro da mesma
metodologia.

## 9. Avaliacao Experimental

A avaliacao atual mede reproducibilidade e consistencia semantica, nao potencia
fisica. Foram executadas, neste rascunho, tres avaliacoes Python locais com
simulacao TNet, atividade e energia abstrata:

```sh
python3 -m trama examples/event_pipeline.trama \
  --simulate examples/event_pipeline.inputs.json \
  --activity --energy \
  -o build/paper_event_pipeline_energy

python3 -m trama examples/testcpu.trama \
  --simulate examples/testcpu.inputs.json \
  --activity --energy \
  -o build/paper_testcpu_energy

python3 -m trama examples/tiny_riscv.trama \
  --simulate examples/tiny_riscv.inputs.json \
  --activity --energy \
  -o build/paper_tiny_riscv_energy
```

| Estudo de caso | Nos | Canais | Simulacao | Referencia | Energia abstrata | Energia por instrucao/evento |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| Event pipeline | 5 | 4 | `quiesced=True`, `stuck=False` | n/a | 8.5 | 2.83 por entrada |
| TestCPU | 8 | 7 | `quiesced=True`, `stuck=False` | `reference_match=True` | 85.6 | 10.7 |
| Tiny RISC-V-like | 8 | 7 | `quiesced=True`, `stuck=False` | `reference_match=True` | 175.5 | 11.7 |

O pipeline de eventos executou 14 disparos de no e 18 transacoes de canal; sua
energia por token de saida foi 4.25 unidades abstratas. TestCPU executou 64
disparos, 112 transacoes de canal e 8 chamadas `regs0.write`. O fixture
Tiny RISC-V-like executou 120 disparos, 210 transacoes, 15 escritas em
registrador, 2 leituras de memoria e 2 escritas de memoria.

Esses valores sao unidades abstratas derivadas de pesos configuraveis. Eles
servem para comparar variantes sob o mesmo modelo de custo, mas nao para alegar
potencia real, energia em joules, ou vantagem quantitativa sobre uma
implementacao sincrona fisica.

### 9.1 Resultado formal local

Tambem foi executado:

```sh
python3 -m trama examples/testcpu.trama \
  --formal --formal-depth 10 \
  -o build/paper_testcpu_formal
```

No ambiente local deste rascunho, a trilha formal retornou `status=failed`
porque o `sby` instalado gerou scripts que chamam uma opcao de Yosys nao
suportada pela versao disponivel: `hierarchy -smtcheck`. O proprio
`formal.json` registra a causa como falha de compatibilidade de ferramenta e
mantem `formal_completeness.status=not_complete`. Esse resultado reforca uma
decisao de projeto importante: TRAMA deve distinguir falha de ferramenta,
checagem incompleta, placeholder e prova aprovada. O paper, portanto, nao
reivindica prova formal global.

## 10. Pilha de Evidencia

TRAMA organiza evidencia em trilhas separadas:

- **Estatica:** tipos, linearidade, efeitos, servicos, capacidades e invariantes
  de grafo.
- **Executavel:** simulacao TNet com traces de tokens, buffers, servicos,
  commits, memoria e referencia sequencial.
- **HDL:** SystemVerilog estrutural, testbench e equivalencia observavel
  HDL/TNet quando simuladores estao disponiveis.
- **Sintese:** empacotamento e validacao com Yosys quando a toolchain esta
  disponivel.
- **Formal local:** harnesses bounded para componentes, servicos, commit,
  invariantes de pipeline e disciplina efeito/servico.
- **Metricas:** atividade por eventos TNet e energia abstrata configuravel.

A separacao evita uma armadilha comum em prototipos: apresentar um passe local,
uma simulacao ou uma propriedade bounded como se fossem prova completa. O
relatorio formal inclui categorias como checked, report-only, placeholder,
unsupported, failed, skipped e incomplete.

## 11. Trabalhos Relacionados

TRAMA se apoia em varias linhas classicas. Redes de processo de Kahn fornecem
um modelo denotacional influente para computacao por fluxo de dados assincrono.
CSP tornou comunicacao por canais uma base formal para sistemas concorrentes.
Micropipelines popularizaram a intuicao de pipelines elasticos event-driven com
handshakes locais. Tipos lineares oferecem uma maneira de tratar valores como
recursos consumiveis, enquanto tipos de sessao mostram como protocolos de
comunicacao podem aparecer como tipos.

A diferenca de TRAMA esta na composicao dessas ideias para compilacao de
hardware: recursos lineares sao tokens fisicos potenciais, efeitos viram
servicos de estado arquitetural, protocolos viram canais de handshake, e as
obrigacoes formais sao geradas junto com HDL e relatorios. O projeto tambem
difere de HDLs tradicionais porque a fonte descreve fluxo tipado e contratos,
nao registradores e always-blocks como modelo primario.

## 12. Limitacoes

TRAMA ainda tem limitacoes substanciais:

- a linguagem-fonte e pequena;
- tipos de sessao e refinamentos ainda sao MVPs;
- TestCPU nao e uma CPU completa;
- o subconjunto Tiny RISC-V-like nao implementa decodificacao binaria nem ISA
  completa;
- memoria nao inclui byte lanes, atomicos, MMIO, caches ou hierarquia;
- branch/flush ainda dependem de modelo bounded de simulacao/referencia;
- liveness global e fairness nao estao provados;
- os harnesses formais sao locais e bounded;
- a equivalencia HDL/TNet e observavel, nao fisica;
- sintese com Yosys nao e signoff ASIC;
- energia e atividade sao estimativas abstratas, nao potencia calibrada.

Essas limitacoes nao anulam o valor do prototipo; elas definem a fronteira das
alegacoes.

## 13. Trabalhos Futuros

O caminho tecnico mais importante e transformar a pilha atual em uma historia de
prova mais forte. Isso inclui construir um modelo formal de referencia para
TestCPU, conectar pipeline e estado arquitetural a esse modelo, provar
refinamento instrucao por instrucao, integrar memoria e controle de fluxo em
uma prova coerente, e decidir quais propriedades de liveness realmente cabem no
escopo.

No plano de linguagem, o trabalho futuro inclui tipos de protocolo mais
expressivos, refinamentos descarregaveis para SMT, inferencia melhor de
capacidades, operadores de feedback com provas de progresso e uma sintaxe-fonte
mais completa.

No plano de avaliacao, TRAMA precisa de uma baseline sincrona gerada ou mantida
com a mesma funcionalidade, importacao VCD/SAIF, estimativa de potencia
pos-sintese, calibracao por tecnologia, e workloads event-driven maiores.

## 14. Conclusao

TRAMA propoe que a assincronia seja uma consequencia de compilacao, nao uma
responsabilidade manual do programador. Ao modelar computacao como fluxo de
tokens lineares por canais tipados, e ao tornar efeitos, servicos, commit,
buffers e arbitragem explicitos, o compilador pode gerar uma rede assincrona
junto com artefatos de simulacao, HDL, relatorio, contabilidade e verificacao.

O prototipo atual ainda e pequeno e honesto sobre suas nao-alegacoes. Mesmo
assim, ele demonstra uma rota concreta: programas funcionais restritos podem
baixar para grafos TNet executaveis, SystemVerilog de handshake, checagens
estruturais, comparacao com referencia e metricas de atividade. A contribuicao
central de TRAMA e essa espinha metodologica: uma forma de tornar hardware
assincrono mais descritivo, auditavel e reprodutivel sem esconder os custos e
as obrigacoes que a assincronia traz.

## Referencias

[1] G. Kahn. "The semantics of a simple language for parallel programming."
Proc. IFIP Congress 74, 1974.
https://cir.nii.ac.jp/crid/1570854176032488448?lang=en

[2] C. A. R. Hoare. "Communicating Sequential Processes." Communications of the
ACM, 21(8), 1978. https://cacm.acm.org/research/communicating-sequential-processes-2/

[3] I. E. Sutherland. "Micropipelines." Communications of the ACM, 32(6),
720-738, 1989. https://doi.org/10.1145/63526.63532

[4] P. Wadler. "Linear Types can Change the World!" Programming Concepts and
Methods, 1990. https://dblp.org/rec/conf/ifip2/Wadler90

[5] V. T. Vasconcelos and N. Yoshida. "Language Primitives and Type Discipline
for Structured Communication-Based Programming, Subject Reduction and Type
Safety Theorems." Technical report, 2006, discussing the original
Honda-Vasconcelos-Kubo session typing system. http://hdl.handle.net/10451/14108
