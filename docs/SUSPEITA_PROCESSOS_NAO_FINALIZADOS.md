# Processos que talvez já tenham acabado, mas contam dias para sempre

Data da apuração: 2026-08-04
Fonte: `cadeias.db` da coleta daquele dia (1.576 cadeias)

Levantado a partir de uma desconfiança do usuário: *"é possível que contratações
que não foram dadas como finalizadas lá no 1Doc estejam aparecendo com tempo
altíssimo aberto"*. A apuração abaixo confirma que a desconfiança tem base, e
mede o tamanho.

Nada aqui foi corrigido. Este documento existe para a conferência manual no
1Doc; a decisão de produto vem depois dela.

## O achado, em uma frase

O painel só reconhece um sinal de fim: `situacao = "Finalizado"` no 1Doc. **As
254 contratações da aba "Esquecidas" estão todas com `situacao = "Recebido"`.**
Se o setor conclui o trabalho e não fecha o registro, o processo conta dias
indefinidamente e aparece como travado.

Pelo menos **~100 das 254** estão paradas em etapas que sugerem trabalho
concluído, não trabalho travado.

## Onde elas param

| Etapa em que a cadeia parou | Quantas | Leitura |
|---|---|---|
| Início da Licitação | **65** | etapa de *handoff*: deveria nascer um PA novo |
| (sem etapa registrada) | 28 | sem rastreio |
| Revisão/Correção | 26 | plausivelmente travado de verdade |
| Emissão do Instrumento Contratual | **26** | fim do fluxo |
| Publicação do Aviso de Dispensa | 23 | |
| Liberação e Bloqueio de Saldo | 13 | |
| Assinatura do Aviso de Dispensa | 9 | |
| Revisão / Correção | 8 | (grafia alternativa da mesma etapa) |
| Deserta, Fracassada, Revogada ou Anulada | **10** | desfecho **terminal** |
| Assinatura Individual nos Documentos | 5 | |
| Assinatura da AF | 5 | |
| Autorização de Abertura | 4 | |

## A) Desfecho terminal, ainda contando dias — 10 casos

"Deserta, Fracassada, Revogada ou Anulada" é fim de linha: a licitação não deu
certo e o processo acabou. Mesmo assim o painel conta os dias desde então.

| PA | Parado há | Objeto | Link no 1Doc |
|---|---|---|---|
| 2409/2024 | 722 d | Contratação de empresa de sinalização viária | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=DC9E09FF528CB28DAF851EA7) |
| 2047/2025 | 413 d | Contratação de engenheiro de Minas | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=5958A27CC8164E8BECA73322) |
| 5890/2025 | 413 d | Pregão Eletrônico 075/2024 Processo Administrativo 2 | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=261035F96C31CAFD3A286BF9) |
| 16483/2025 | 267 d | Requisição de Compra. Sistema Informatizado em Gestão | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=07C6E588DDE55F582840D995) |
| 12939/2025 | 265 d | LIMPEZA URBANA | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=FD1A5C3DF2D5D9D14CB76539) |

## B) Paradas na etapa de handoff, sem filho — 65 casos

Segundo o levantamento de fluxos do projeto, **"Início da Licitação" é o gatilho
de passagem**: ao concluir o PA de instrução, nasce um PA novo, com número
próprio, para conduzir a licitação.

Verificado no banco: **64 dessas 65 não têm nenhum PA filho coletado**. Ou a
licitação nasceu no 1Doc e não chegou até nós, ou nunca foi aberta. As duas
hipóteses têm consequências bem diferentes, e só a conferência manual separa:

- **Se o filho existe no 1Doc:** é falha de cobertura da coleta (o PA de
  licitação não está na lista de `id_assunto` curada, ou ficou fora da janela,
  ou o vínculo `id_emissao_base` não veio). A compra andou; o painel é que não
  viu.
- **Se o filho não existe:** a compra parou no handoff de verdade, e o número
  está certo.

| PA | Parado há | Objeto | Link no 1Doc |
|---|---|---|---|
| 422/2024 | 852 d | Contrato Prefeitura de Mafra - Epagri | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=2227C96C46678808A576BA2C) |
| 339/2024 | 846 d | Solicitação de Aquisição de Exames | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=ED65F64C449D3EF924F74D4C) |
| 954/2024 | 839 d | REQUISIÇÃO LUZ PLACA EMERG 9DRP | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=39AC2C9CEB295C7B7FED53B7) |
| 485/2024 | 834 d | Serviço de corte de madeira - Compra Direta | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=7328F4696AD37253626F23D6) |
| 2709/2024 | 792 d | REQUISIÇÃO COMPRA WEBCAM E AFINS 9DRP | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=DD80B40D092B7C19FBF8CFC5) |

## C) Fim do fluxo — 26 casos

"Emissão do Instrumento Contratual" é das últimas etapas: o contrato
provavelmente já saiu.

| PA | Parado há | Objeto | Link no 1Doc |
|---|---|---|---|
| 4071/2025 | 413 d | Contratação de empresa especializada na prestação de… | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=AD5BE91C847BAB8F1B852A6E) |
| 4242/2025 | 413 d | Requisição de Compra - Placar Eletrônico | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=8E8B245EB2801CE7A7E5223B) |
| 6076/2025 | 413 d | Compra direta - Placas automotivas - SMADU | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=6225E3BE86A3DF1ED6FD0B6F) |
| 7632/2025 | 413 d | Requisição de compra - Fechadura eletrônica | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=6658E7B36448948513C75413) |
| 7808/2025 | 413 d | Aquisição de Placas veiculares (Mercosul) | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=DEE0ECB639B61FD60F842215) |

## D) Encerradas — amostra para conferir o outro lado

Estas o painel considera **acabadas** (todos os PAs com `situacao =
"Finalizado"`). Servem para checar o critério pelo lado oposto: se alguma
destas na verdade continua andando, o problema é o inverso do descrito acima.

São 149 no total.

| PA | Objeto | Link no 1Doc |
|---|---|---|
| 1701/2023 | Planejamento da Campanha de Multivacinação | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=DE6399E873E23EC9E56953D3) |
| 232/2024 | teste | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=872BD0C672AE04B3887FDF08) |
| 268/2024 | Solicitação de lanche para atualização sobre a dengue | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=4DD96B57189042F65FED0DF5) |
| 312/2024 | DEMANDA Nº 0001/2024 (Vistoria Veicular) | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=4B27DF49F0353266C74D2E35) |
| 323/2024 | Solicitação de Compra de Medicamentos | [abrir](https://mafra.1doc.com.br/?pg=doc/ver&hash=09484524B2B10B78E5A9874D) |

## O que fazer depois da conferência

Nada disso deve virar código antes de você abrir alguns dos links acima. As
saídas possíveis, conforme o que a conferência mostrar:

1. **Etapa terminal encerra a cadeia.** Se "Deserta, Fracassada, Revogada ou
   Anulada" significa mesmo fim, o painel deve tratá-la como fim, sem depender
   de `situacao = "Finalizado"`. Tira 10 falsos travamentos.
2. **Handoff sem filho vira uma categoria própria.** Se os 64 casos forem
   falha de cobertura da coleta, o conserto é na ingestão (achar o PA de
   licitação), não na tela. Se forem parada real, o número está certo e não se
   mexe em nada.
3. **Se a maioria já acabou**, "parado há X dias" perde credibilidade como
   número, e vale rever o que a coluna promete.

⚠️ Os três caminhos mexem em `cadeias.py`, que é domínio compartilhado com o
painel de parede (`1doc_painel.py`). Qualquer mudança de critério de fim de
cadeia muda os dois sistemas ao mesmo tempo. Ver `DIVIDA.md`, seção "Duas
métricas de urgência".

## Como reproduzir os números

```bash
python -c "
import sqlite3, collections, cadeias, consulta
con = sqlite3.connect('cadeias.db'); con.row_factory = sqlite3.Row
t = cadeias.carregar(con)
esq = consulta.esquecidas_no_funil(t)
print('situacao:', dict(collections.Counter(c['ponta']['situacao'] for c in esq)))
print(collections.Counter((c['ponta'].get('etapa_atual') or '(sem etapa)') for c in esq).most_common())
"
```

O link de cada PA é `https://mafra.1doc.com.br/?pg=doc/ver&hash=<hash>`, com o
`hash` da coluna `hash` da tabela `pa`.

## O que a spec 2026-08-17 (entrada por tramitação) fechou, e o que continua aberto

A saída 3 daqui — **"se a maioria já acabou, 'parado há X dias' perde
credibilidade"** — foi endereçada, mas pelo lado do sinal de vida, não pelo
lado da conferência manual. O sistema não passou a saber que um processo
específico acabou; passou a medir "parado há X dias" a partir de um evento
que só existe quando alguém de fato move o processo de setor (tramitação),
em vez de qualquer evento — inclusive arquivamento de caixa, que inflava a
contagem de dias e fazia processo morto parecer recém-mexido (caso do
4163/2024, citado na spec). E a antiga aba única "Esquecidas" foi partida em
duas pela distância até a tramitação: 90-180 dias ainda é cobrança, +180 dias
vira fila de conferir/fechar no 1Doc — a fila de faxina que esta suspeita
pedia, só que cortada por tempo sem tramitar, não por etapa.

**As saídas 1 e 2 continuam abertas**, e continuam dependendo da conferência
manual que este documento pede: nem "Deserta, Fracassada, Revogada ou
Anulada" (A) nem "handoff sem filho" (B) viraram sinal de fim de cadeia. A
spec 2026-08-17 decidiu explicitamente não usá-los (seção "Fora de escopo"):
o corte novo é só por tempo sem tramitar, mensurável sem interpretar etapa
nenhuma, e os dois sinais aqui levantados continuam à espera de alguém abrir
os links acima e confirmar.
