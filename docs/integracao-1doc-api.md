# Integração com a API 1Doc — Notas Técnicas

**Projeto:** Smart Mafra (Plataforma Smartcitytec)
**Status:** Confirmado com o suporte 1Doc (03/03/2026) que não existe endpoint de busca de contato externo por CPF — está nos planos deles, sem prazo. **Achado-chave (22/06/2026):** cada NF de "Recebimento de Documento Fiscal" tende a ser seu próprio Proc. Administrativo raiz (não um despacho dentro de outro processo) — permite contornar a limitação do `/despachos` na maioria dos casos (ver seção 2.6c e seção 11, caso SmartCityTec). Endpoints de escrita confirmados via Swagger oficial (seção 2.7), ainda não testados em produção. Pergunta sobre `/despachos` enviada ao suporte 1Doc, aguardando resposta.
**Última atualização:** 22/06/2026

---

## 1. Configuração Base

```
Base URL: https://integracoes.1doc.link
Auth:     Header  X-Auth-Hash: <chave>
Accept:   application/json
```

Variáveis de ambiente recomendadas (`.env`):
```
ONEDOC_BASE_URL=https://integracoes.1doc.link
ONEDOC_API_KEY=<chave>
```

---

## 2. Endpoints Confirmados e Funcionando

### 2.1 Organograma (servidores internos)
```
GET /organograma
```
Retorna setores com lista de usuários (servidores). Usado para autocomplete de busca por nome de servidor interno.

### 2.2 Listar documentos por tipo (paginado)
```
GET /protocolos?pagina=1
GET /ouvidorias?pagina=1
GET /fiscalizacao?pagina=1
GET /chamados-tecnicos?pagina=1
GET /analises-de-projetos?pagina=1
GET /oficios?pagina=1
```

**Estrutura da resposta:**
```json
{
  "data": [
    {
      "total": 1234,
      "emissoes": [ /* array de protocolos/registros */ ]
    }
  ]
}
```
⚠ `data` é uma lista com **um único objeto** contendo `total` e `emissoes`.

### 2.3 Filtro por pessoa — **confirmado pelo suporte/curl funcional**
```
GET /protocolos?pagina=1&origem_id_pessoa=10815&situacao_emissao=0&data_de=2026-03-01&data_ate=2026-03-01
```

**Parâmetros úteis:**
| Parâmetro | Valores | Descrição |
|---|---|---|
| `pagina` | int | paginação (50 registros/página) |
| `origem_id_pessoa` | int | ID da pessoa que originou o documento |
| `situacao_emissao` | 0, 1 | 0 = aberto/ativo, 1 = arquivado |
| `data_de` / `data_ate` | YYYY-MM-DD | filtro de período |
| `id_assunto` | int | filtro por assunto |

✅ Esse filtro funciona em **todos os 6 tipos de documento** acima (protocolos, ouvidorias, fiscalização, chamados técnicos, análises de projetos, ofícios) — testado e validado via curl.

### 2.4 Detalhe de documento por hash
```
GET /protocolos/{hash}
```
Exemplo: `GET /protocolos/620DF9711DDEC32DE3A4653F`

Retorna o objeto completo do protocolo, incluindo:
- `v_origem_id_pessoa` — view resumida da pessoa (id_pessoa, nome, email, telefone, cpf_cnpj, tipo_pessoa)
- `emissor` — objeto completo da pessoa (endereço, data_nasc, contatos secundários, etc.)
- `anexos` — lista de anexos do **nível principal** da emissão (não inclui anexos de despachos — ver seção 2.6b)
- `total_despachos` — quantidade de despachos do processo (não vêm embutidos aqui; usar o endpoint da seção 2.6b)

### 2.5 Busca por número/ano de protocolo
```
GET /protocolos/busca-por-numero?numero=2494&ano=2026
```

**Estrutura real da resposta (corrigida em 21/06/2026 — a versão anterior desta doc estava errada):**
```json
{
  "data": [
    {
      "message": "success",
      "emissao": { "hash": "620DF9711DDEC32DE3A4653F" }
    }
  ]
}
```
⚠ `data[0]` é um **dict direto**. O hash fica em `data[0].emissao.hash` — **não** `data[0][0].emissao.hash` como a doc antiga (e a primeira versão do Swagger consultada) sugeria.

Para obter dados completos da pessoa, é necessário um segundo passo:
```
GET /protocolos/{hash}   (usar o hash obtido acima)
```

**Estrutura real do detalhe** (`GET /protocolos/{hash}`):
```json
{
  "data": [
    { /* objeto completo do protocolo, incluindo anexos, emissor, etc. */ }
  ]
}
```
⚠ Aqui `data` **é** uma lista com um único dict (diferente do `busca-por-numero`, que não tem essa camada extra). Ou seja: `busca-por-numero` → `data[0].emissao.hash`; detalhe → `data[0].anexos`, `data[0].emissor`, etc. São estruturas parecidas mas com um nível de lista diferente — sempre confirmar antes de assumir.

### 2.6 ⚠️ "Protocolo" e "Processo Administrativo" são MÓDULOS DIFERENTES — achado crítico (21/06/2026)

Descoberto ao tentar rastrear um caso real de recebimento de documento fiscal (NF/AF/Empenho — ver seção 10): **o número que aparece no cabeçalho do 1Doc como "Proc. Administrativo 6.650/2026" não pertence à mesma sequência numérica de "Protocolo".**

Cada módulo do 1Doc tem sua própria numeração e sua própria família de endpoints:

```
GET /protocolos/busca-por-numero?numero=N&ano=AAAA               → módulo Protocolo
GET /processos-administrativos/busca-por-numero?numero=N&ano=AAAA → módulo Processo Administrativo
```

Usar o endpoint do módulo errado **não dá erro 404** — ele simplesmente encontra (por coincidência de numeração) um documento **completamente diferente e desvinculado** do que se procurava. No nosso teste, `numero=6650&ano=2026` em `/protocolos` retornou um pedido de isenção de ITBI sem nenhuma relação com o caso buscado.

**E mais grave:** o hash obtido de um módulo **não funciona no endpoint de detalhe de outro módulo**:
```
GET /protocolos/{hash_de_processo_administrativo}
→ HTTP 403
   {"data": ["O hash informado não pertence ao módulo em questão. O documento retornado não corresponde ao módulo especificado."]}
```
A correção é usar `GET /processos-administrativos/{hash}` quando o hash vier de `/processos-administrativos/busca-por-numero`.

**Regra geral:** sempre buscar e detalhar dentro do **mesmo módulo**. Os módulos confirmados até agora são: `protocolos`, `ouvidorias`, `fiscalizacao`, `chamados-tecnicos`, `analises-de-projetos`, `oficios`, `processos-administrativos`. Pode haver outros ainda não mapeados — se uma busca por número não achar o documento esperado em nenhum desses, vale perguntar ao suporte 1Doc qual módulo o documento pertence antes de assumir que o número está errado.

### 2.6b Anexos de despachos — endpoint dedicado, com limitação confirmada em teste real (21/06/2026)

O detalhe principal (`GET /{modulo}/{hash}`) só traz os anexos do **nível raiz** da emissão. O Swagger oficial documenta um endpoint dedicado para despachos:

```
GET /{modulo}/{hash}/despachos
```
Exemplo: `GET /processos-administrativos/8D0E607AD430604B83C0FC56/despachos`

**Estrutura da resposta:**
```json
{
  "data": [
    { /* despacho: mesma estrutura rica do detalhe principal, incluindo "anexos" */ }
  ]
}
```

⚠ **Testado em caso real (seção 10) e o resultado não bateu com o esperado.** Em dois testes (processo com `total_despachos: 7` e despacho com `total_despachos: 4`), o endpoint devolveu sempre **1 único registro — idêntico ao próprio registro raiz** (mesmo `id_emissao`, mesmos anexos). Os despachos visíveis na tela do 1Doc (checklist de encaminhamento, certidões Estadual/Municipal/FGTS, comprovante de liquidação) **não apareceram**.

**Hipótese (não confirmada com o suporte 1Doc ainda):** esse endpoint pode listar apenas despachos criados **pela própria API de integração** (par de leitura do `POST /{modulo}/{hash}/despachos`, ver seção 2.7), não despachos criados manualmente por servidores na interface web — que é o caso de todos os despachos do processo de teste.

**Ação recomendada:** enviado e-mail dedicado ao suporte 1Doc em 21/06/2026 com esta pergunta (separado do e-mail sobre CPF de contato externo, que já tinha sido respondido em março — ver seção 3.3).

**Enquanto não houver resposta:** não há, hoje, caminho confirmado via API para obter checklist/certidões/comprovantes que vivem dentro de despachos criados manualmente. O `dossie_explorer_voxcity.py` (seção 10) já está com guarda de segurança para alertar quando `total_despachos` não bater com o que o endpoint devolve, em vez de assumir sucesso silenciosamente.

**Atualização (22/06/2026) — a limitação importa menos do que parecia.** Descobrimos que, para o tipo de processo "Recebimento de Documento Fiscal" especificamente, a NF quase sempre está anexada no **nível raiz do seu próprio Proc. Administrativo** — não dentro de um despacho de outro processo (ver seção 2.6c). Ou seja: na prática, pra esse fluxo, muitas vezes nem é necessário usar `/despachos` — o caminho certo é achar o Proc. Administrativo certo (pela listagem, não pelo processo de AF/contrato) e olhar o nível raiz dele. A limitação do `/despachos` continua real e sem solução pra quando ela de fato se aplica (ex: processo VOXCITY, onde o checklist e as certidões claramente estão em despachos de um processo multi-etapas — ver seção 10), mas não bloqueia mais o caso geral.

---

### 2.6c Como achar processos de "Recebimento de Documento Fiscal" sem saber o número — varredura por assunto (22/06/2026)

**Problema que isso resolve:** até aqui, só conseguíamos achar o Proc. Administrativo de uma NF se ele já estivesse citado em algum outro lugar (objeto do empenho do e-Publica, PDF impresso, etc.). Isso falha quando essa referência não existe (ex: empenho do exercício anterior, sem "Proc. Administrativo" no texto).

**A saída:** o endpoint de listagem `GET /processos-administrativos?pagina=N&data_de=...&data_ate=...` não tem filtro de assunto no servidor, **mas cada item já vem com o campo `id_assunto` e `assunto_txt`**. Dá pra paginar a listagem inteira (rápido, sem abrir detalhe de cada processo) e filtrar no cliente.

**`id_assunto` confirmados para esse tipo de processo** (descobertos via `GET /processos-administrativos/assuntos` + varredura por nome no `assunto_txt`):
```
44519  → "contadoria - recebimento de documento fiscal"  (o mais comum, de longe)
44999, 45374, 44527, 44534  → variações usadas por outras secretarias/setores
```

**Sequência:**
```
1. GET /processos-administrativos/assuntos?pagina=N        → descobrir id_assunto (uma vez só, cacheável)
2. GET /processos-administrativos?pagina=N&data_de=X&data_ate=Y  → paginar todo o período desejado
3. Filtrar no cliente: id_assunto in {44519, 44999, 45374, 44527, 44534} AND nome/CNPJ do fornecedor no assunto_txt
4. Para cada match: GET /processos-administrativos/{hash}  → NF geralmente já está no nível raiz (anexos)
```

⚠ **Volume real:** numa varredura de 3 meses em Mafra, isso encontrou **1.744 processos** desse tipo (a maioria com `situacao_atual_str: "Recebido"`, poucos `"Finalizado"`) — é um evento rotineiro, várias vezes por dia, espalhado por várias secretarias. Não dá pra trazer detalhe de todos; o filtro por nome/CNPJ no `assunto_txt` é essencial para reduzir a um número manejável.

⚠ **Erro 500 transitório em varreduras longas** — em teste real, rodar essa varredura em paralelo com outro script contra a mesma chave causou um HTTP 500 numa página no meio do caminho (provável rate limit). Mitigação aplicada nos scripts: retry com backoff (até 3 tentativas, esperando 2s/4s) por página, mais uma pausa de 0,3s entre páginas. Mesmo assim, **evitar rodar mais de um script de varredura ao mesmo tempo contra a mesma chave**.

⚠ **A janela de data importa** — o filtro `data_de`/`data_ate` é sobre a data de criação do processo, então NFs mais antigas que a janela escolhida simplesmente não aparecem (não é falha do método, é o filtro funcionando como esperado). Ver seção 11 para um exemplo real onde isso aconteceu (NF 13 e NF 17 ficaram de fora de uma janela de 3 meses).

---

### 2.7 Escrita via API — confirmado via `swagger.json` oficial (21/06/2026)

Pendência registrada desde a investigação do endpoint usado pelo Participa (`POST /api/v1/onedoc/{urn}/criar-protocolo`, da própria Plataforma Smartcitytec): **o 1Doc tem, sim, endpoints de escrita documentados**, disponíveis para os 7 módulos (`protocolos`, `ouvidorias`, `fiscalizacao`, `chamados-tecnicos`, `analises-de-projetos`, `oficios`, `processos-administrativos`):

| Ação | Endpoint | Observação |
|---|---|---|
| Criar processo/documento novo | `POST /{modulo}` | Obrigatórios: `data`, `hora`, `assunto`, `origem_id_setor`, `destino_id_setor`, `origem_id_usuario`, `id_integracao`, `id_assunto`. Aceita `anexos[]` e `emails_*_sign` no mesmo request — ou seja, dá pra criar já com anexo e já disparando assinatura. |
| Adicionar despacho a processo existente | `POST /{modulo}/{hash}/despachos` | Mesma estrutura de campos do create, mais `tipo_movimentacao` (1=Resposta, 2=Encaminhamento, obrigatório) e `arquivar` (1=arquiva após inserir). |
| Solicitar assinatura adicional | `POST /{modulo}/solicitacao-assinatura/{hash}` | |
| Solicitar assinatura sequencial (só Processo Administrativo) | `POST /processos-administrativos/solicitacao-assinatura-sequencial/{hash}` | |
| Cancelar solicitação de assinatura | `POST /{modulo}/solicitacao-assinatura/cancelar/{hash}` | |

**Estrutura de anexo no `POST` (criação ou despacho):**
```json
{
  "arquivo": "documento.pdf",
  "tipo": "application/pdf",
  "url_original": "https://exemplo.com/arquivo.pdf"
}
```
⚠ O anexo é referenciado por **URL**, não por upload binário direto no body — então, pra anexar um arquivo gerado pela Plataforma Smartcitytec, ele precisa estar hospedado em algum lugar acessível por URL (ex: MinIO com link público/assinado) antes da chamada.

**Outros campos úteis para descobrir os IDs exigidos:**
```
GET /{modulo}/assuntos        → lista de id_assunto válidos por módulo
GET /organograma              → setores e usuários (id_setor, id_usuario)
```

**Próximo passo prático:** isso desbloqueia a Fase 5 ("escrita assistida") do plano de PoC do Dossiê de Documento Fiscal sem precisar mais do endpoint interno do Participa — dá pra criar o despacho de encaminhamento/devolução direto via `POST /processos-administrativos/{hash}/despachos`, já anexando a minuta gerada pela Plataforma. Ainda não testado em ambiente real — recomenda-se validar primeiro em um processo de teste/sandbox antes de qualquer escrita em produção.

---

## 3. Endpoint Problemático — Busca por CPF

### 3.1 O que sabemos
```
GET /usuarios/{cpf}
```

- **Funciona para servidores/usuários internos** (login no sistema)
- **Retorna HTTP 422** `{"data": ["Usuário não encontrado."]}` para cidadãos externos — mesmo com CPF correto e sem máscara
- Testado com CPF `91283361949` (Gilsoni Lunardi Albino, id_pessoa=10815) que **possui protocolo ativo** (#2494/2026) — mesmo assim retornou 422

### 3.2 Hipótese atual
O endpoint `/usuarios/{cpf}` provavelmente busca apenas na tabela de **usuários do sistema** (servidores com login), não na tabela de **pessoas externas** (cidadãos autenticados via gov.br que só têm `id_pessoa`, sem `id_usuario`).

### 3.3 Resposta do suporte 1Doc — confirmado (recebida em 03/03/2026, redescoberta em 21/06/2026)

E-mail enviado ao suporte 1Doc (01/03/2026) perguntando:
- Se `/usuarios/{cpf}` é exclusivo para servidores internos
- Se existe endpoint equivalente para resolver CPF → `id_pessoa` de cidadãos externos

**Resposta de Ricardo Antonio Duarte (Head de Integrações e Parcerias Estratégicas, 1Doc), 03/03/2026:**
> "Sim, o endpoint /usuarios retorna apenas usuários internos da ferramenta. Não dispomos ainda de um método para consulta aos contatos (usuários externos) pela API de Integrações, mas já está planejado para que aconteça."

**Conclusão:** confirmado oficialmente — `/usuarios/{cpf}` é mesmo exclusivo para servidores internos. Não existe (ainda) endpoint de busca de contato externo por CPF na API de Integrações. O 1Doc sinalizou que está nos planos, sem prazo definido. **Não repetir esta pergunta em contatos futuros com o suporte** — já está respondida; só vale revisitar se quisermos perguntar se já saiu do planejamento.

**Nota de arquitetura (da própria resposta de Gil ao 1Doc, 03/03/2026):** o CPF é a chave mais natural pra inter-relacionar cidadão entre sistemas (1Doc, e-Publica, Celk), mas traz problema de LGPD se usado como chave de federação direta. Mafra tem a mesma dificuldade em outros sistemas (ex: e-Publica nem sempre tem CPF cadastrado para todos os usuários). Decisão de arquitetura ainda em estudo: talvez seja necessário usar uma chave de inter-relação diferente (não o CPF puro) para federar identidades entre sistemas, guardando CPF/e-mail/código de usuário em estruturas protegidas.

### 3.4 Workaround — caminho definitivo enquanto não houver endpoint dedicado
Confirmado que não existe endpoint direto (seção 3.3). Alternativas:
1. **Varredura na listagem** — paginar `GET /protocolos?pagina=N` e comparar `emissoes[].v_origem_id_pessoa.cpf_cnpj` (sem máscara) com o CPF buscado. Lento (depende de quantas páginas existem) e só encontra pessoas que têm pelo menos 1 protocolo nos últimos N registros.
2. **Busca por protocolo conhecido** — se o operador souber o número/ano de um protocolo do cidadão, usar `busca-por-numero` → detalhe → extrair `id_pessoa` de `v_origem_id_pessoa`.
3. Revisitar com o 1Doc periodicamente se o endpoint planejado já saiu (sem prazo definido na resposta).

---

## 4. Estrutura de Dados — Objeto Pessoa

### 4.1 `v_origem_id_pessoa` (view resumida, presente em listagens e detalhes)
```json
{
  "id_pessoa": "10815",
  "nome": "Gilsoni Lunardi Albino",
  "email": "gilsonilunardi@gmail.com",
  "telefone": "48988630672",
  "cpf_cnpj": "91283361949",
  "tipo_pessoa": "f",
  "visivel": "1",
  "provider_gov.br": "1"
}
```
⚠ `cpf_cnpj` vem **sem máscara** (só números) neste objeto.

### 4.2 `emissor` (objeto completo, presente apenas no detalhe)
```json
{
  "id_pessoa": "10815",
  "nome": "Gilsoni Lunardi Albino",
  "email": "gilsonilunardi@gmail.com",
  "tipo_pessoa": "f",
  "func_publico": "0",
  "cpf_cnpj": "912.833.619-49",
  "telefone": "48988630672",
  "endereco": "", "numero": "", "bairro": "", "cidade": "", "uf": "",
  "data_nasc": "0000-00-00",
  "data_hora_cadastro_gmt": "2025-08-25 14:24:45",
  "ultimo_login_gmt": "2026-03-02 00:53:47",
  "nacionalidade": "pt_BR"
}
```
⚠ `cpf_cnpj` vem **com máscara** neste objeto (diferente do `v_origem_id_pessoa`).

**Boa prática:** sempre normalizar CPF/CNPJ com regex antes de comparar:
```python
import re
cpf_limpo = re.sub(r"\D", "", cpf_qualquer_formato)
```

---

## 5. Tipos de Documento e Campo `origem_id_pessoa`

Confirmado via Swagger que os seguintes endpoints aceitam filtro por pessoa de origem:

| Endpoint | Filtro `origem_id_pessoa` |
|---|---|
| `/protocolos` | ✅ |
| `/analises-de-projetos` | ✅ |
| `/fiscalizacao` | ✅ |
| `/chamados-tecnicos` | ✅ |
| `/ouvidorias` | ✅ |
| `/oficios` | ✅ |
| `/processos-administrativos` | ❌ (não tem esse filtro — exigiria filtragem client-side) |

⚠ **Lembrete (ver seção 2.6):** `/processos-administrativos` não é só "mais um tipo" — é um módulo com numeração e endpoint de detalhe próprios (`busca-por-numero` e `/{hash}` específicos). Não confundir com `/protocolos`.

---

## 6. Fluxo Ideal (Painel 360° do Cidadão)

```
┌─────────────────────────────────────────────────┐
│  1. Operador informa CPF do cidadão              │
│     ↓                                            │
│  2. Resolver CPF → id_pessoa                     │
│     ⚠ AINDA EM ABERTO (ver seção 3)              │
│     ↓                                            │
│  3. Para cada tipo de documento, buscar:         │
│     GET /{tipo}?origem_id_pessoa={id}            │
│     (protocolos, ouvidorias, fiscalizacao,       │
│      chamados-tecnicos, analises-de-projetos,    │
│      oficios)                                    │
│     ↓                                            │
│  4. Exibir resumo (total por tipo) + detalhe      │
│     ao clicar em cada documento                  │
└─────────────────────────────────────────────────┘
```

**Etapa 3 e 4 já estão validadas e funcionando.** A única lacuna é a etapa 2.

---

## 7. Lições Aprendidas / Armadilhas

1. **CPF com e sem máscara** — a API não é consistente: `v_origem_id_pessoa.cpf_cnpj` vem limpo, `emissor.cpf_cnpj` vem mascarado. Sempre normalizar antes de comparar.
2. **Estruturas de `data` variam por endpoint** — `busca-por-numero` devolve `data[0]` como dict direto; o detalhe (`/{modulo}/{hash}`) devolve `data` como lista com um dict; `/protocolos?pagina=N` devolve lista com um dict contendo `emissoes`. Sempre inspecionar a estrutura real antes de assumir (a versão anterior desta doc tinha a estrutura de `busca-por-numero` errada).
3. **HTTP 422 não é necessariamente "erro"** — para `/usuarios/{cpf}`, 422 pode significar "não encontrado" (comportamento esperado) em vez de falha técnica. Tratar como caso de negócio, não exceção.
4. **`/usuarios/{cpf}` ≠ busca universal de pessoa** — aparenta ser exclusivo para a tabela de usuários internos do sistema (servidores), não para o cadastro de pessoas/cidadãos externos.
5. **"Protocolo" ≠ "Processo Administrativo"** — são módulos com numeração e endpoints independentes (ver seção 2.6). Buscar/detalhar no módulo errado não dá erro óbvio na busca (acha outro documento por coincidência de número) e só falha de forma explícita no detalhe (HTTP 403 "hash não pertence ao módulo"). Se um número não trouxer o documento esperado, suspeitar do módulo antes do número.
6. **`/{modulo}/{hash}/despachos` não traz despachos criados pela interface web** — em teste real (seção 10), devolveu sempre 1 registro idêntico ao detalhe principal, mesmo com `total_despachos` maior que 1. Hipótese: só lista despachos criados via a própria API. Pendência aberta com o suporte 1Doc.
7. **Mas isso importa menos do que parecia** — pelo menos pra "Recebimento de Documento Fiscal", a NF costuma estar no nível raiz do **próprio** Proc. Administrativo, não dentro de um despacho de outro processo (ver seção 2.6c). O `/despachos` segue quebrado, mas o caso geral tem workaround.
8. **Varreduras longas (200+ páginas) podem sofrer rate limit** — um HTTP 500 apareceu numa varredura rodada em paralelo com outro script contra a mesma chave. Sempre implementar retry com backoff por página em scripts de varredura, e evitar rodar mais de um ao mesmo tempo.

---

## 8. Ferramentas de Apoio Criadas

- **`1doc_explore.py`** — CLI simples para testar endpoints isoladamente, com log JSON bruto de cada chamada em `./logs/`. Ideal para descobrir estrutura de resposta antes de codificar lógica de produção.
- **`1doc_explorer_v2.py`** — interface gráfica (Tkinter) com painel de busca de cidadão/servidor e abas por tipo de documento. Em ajuste conforme resolução da busca por CPF.
- **`dossie_explorer_voxcity.py`** — script criado em 21/06/2026 para validar a cadeia de consulta do processo "Recebimento de Documento Fiscal" (Smart Mafra) cruzando 1Doc e e-Publica com o caso de EXCEÇÃO (VOXCITY); baixa anexos do nível principal para `./anexos/` e alerta quando `total_despachos` não bate com o que `/despachos` devolve. Ver seção 10.
- **`dossie_smartcitytec.py`** — equivalente ao anterior, mas pro caso "caminho feliz" (SmartCityTec como fornecedora). Cruza pelo empenho (e-Publica) E pela varredura por nome na listagem do 1Doc (seção 2.6c) — esse segundo método pega casos que o primeiro perde. Ver seção 11.
- **`1doc_listar_recebimentos_fiscais.py`** — varredura genérica de `/processos-administrativos` por `id_assunto` (sem filtro de fornecedor), gera um catálogo completo de processos de Recebimento de Documento Fiscal num período — útil para descoberta exploratória e para achar casos de teste variados (ver seção 2.6c).
- **`verificar_nf_smartcitytec_catalogo.py`** — script pontual para testar hashes específicos encontrados manualmente num catálogo, sem precisar rodar a varredura completa de novo.

---

## 9. Próximos Passos

- [x] ~~Aguardar resposta do suporte 1Doc sobre busca de cidadão externo por CPF~~ — respondido em 03/03/2026 (ver seção 3.3): não existe, está no planejamento deles
- [ ] Implementar workaround definitivo (varredura ou busca por protocolo conhecido) no `1doc_explorer_v2.py`
- [ ] Validar mesma lógica para busca por e-mail (`GET /usuarios/{email}` provavelmente tem a mesma limitação — não confirmado com o suporte ainda)
- [ ] Mapear quais outros módulos existem além dos 7 confirmados (seção 2.6) — perguntar ao suporte 1Doc se há uma lista oficial
- [x] ~~Buscar/confirmar endpoint de escrita no 1Doc~~ — confirmado em 21/06/2026 via swagger.json oficial (ver seção 2.7): `POST /{modulo}`, `POST /{modulo}/{hash}/despachos`, `POST /{modulo}/solicitacao-assinatura/{hash}`
- [ ] Testar `POST /processos-administrativos/{hash}/despachos` em ambiente de teste/sandbox antes de qualquer escrita em produção
- [x] ~~Mapear `GET /{modulo}/assuntos` para descobrir os `id_assunto` válidos~~ — feito em 22/06/2026 (ver seção 2.6c): 5 ids confirmados para Recebimento de Documento Fiscal
- [ ] **Pergunta sobre `/despachos` enviada ao suporte 1Doc em 21/06/2026** (ver seção 2.6b) — aguardando resposta. Menos urgente agora que o workaround da seção 2.6c cobre o caso mais comum, mas ainda necessário pro caso VOXCITY (processo multi-etapas)
- [ ] Avaliar, junto com Mafra/e-Publica/Celk, uma chave de federação de identidade entre sistemas que não seja o CPF puro (nota de arquitetura da seção 3.3 — pendência de LGPD)
- [ ] Testar a varredura por assunto (seção 2.6c) também no caso VOXCITY — confirmar se o checklist/certidões dele também estariam acessíveis assim, ou se aquele caso específico realmente depende de despachos (processo multi-etapas com recusa)
- [ ] Re-rodar a varredura por nome da SmartCityTec com janela maior (5-6 meses) para tentar achar NF 13, NF 17 e as 3 NFs do empenho 4814/2025 (ver seção 11)

---

## 10. Caso de Teste Validado — Recebimento de Documento Fiscal (Smart Mafra)

Caso real usado para validar a cadeia completa de consulta entre 1Doc e e-Publica, no contexto do mapeamento "Recebimento e Encaminhamento de Documento Fiscal" do Smart Mafra.

**Identificadores do caso:**
- Processo Administrativo: 6.650/2026 → hash `A14142373A279A1313863FFA` (módulo `processos-administrativos`)
- Despacho/checklist: 7.197/2026 → hash `8D0E607AD430604B83C0FC56` (módulo `processos-administrativos`)
- Fornecedor: VOXCITY TECNOLOGIA LTDA, CNPJ 19.813.396/0001-14
- NF 2834, RDF 916, Empenho 1133/2026, AF 325/2026, Contrato/Ata 036/2025

**Resultado:** processo é um caso de **exceção** — a NF foi desconsiderada por erro (2 itens não utilizados: itens 26 e 55) e o processo foi arquivado sem chegar à liquidação. Útil para testar lógica de divergência/pendência, mas não serve como "caminho feliz" de baseline.

**Anexos confirmados (baixados via `dossie_explorer_voxcity.py`):**
- Nível principal do processo 6.650/2026: ofício de solicitação de AF, `AF_VOIP_MARCO_A_DEZ.pdf`, CND Federal/Trabalhista, consulta de regularidade do empregador (6 arquivos)
- Nível principal do processo 7.197/2026: `NF_2834_AF_325_.pdf`, `NF_2834_RDF_916.pdf` (2 arquivos)
- **Não confirmado:** checklist de encaminhamento, CNDs Estadual/Municipal/FGTS e o comprovante `NF_2834_Empenho_em_Liquidacao_1031583_.pdf`, visíveis na tela do 1Doc dentro de despachos do processo. `GET /{modulo}/{hash}/despachos` foi testado e devolveu apenas o registro raiz duplicado (não os despachos reais) — ver seção 2.6b. Pendência aberta com o suporte 1Doc.

**Sequência de consulta validada:**
```
1. GET /processos-administrativos/busca-por-numero?numero=6650&ano=2026  → hash do processo pai
2. GET /processos-administrativos/busca-por-numero?numero=7197&ano=2026  → hash do despacho
3. GET /processos-administrativos/{hash}                                  → detalhe + anexos do nível principal
4. GET /processos-administrativos/{hash}/despachos                        → testado, mas não trouxe os despachos da interface web (ver seção 2.6b)
```

Ver `epublica_integracao_mafra.md` seção 9 para a cadeia equivalente do lado e-Publica (Contrato → Licitação → PreEmpenho → AF → Empenho → Liquidação), validada com o mesmo caso.

---

## 11. Caso de Teste Validado — SmartCityTec (Caminho Feliz)

Segundo caso de teste, complementar ao VOXCITY (seção 10): em vez de exceção, é um fluxo normal de contrato recorrente (mensalidade), com múltiplas liquidações sem rejeição.

**Identificadores do caso:**
- Contrato 203/2025 (Inexigibilidade 006/2025-INEX), SmartCityTec Ltda., CNPJ 52.979.810/0001-35
- Empenho 318/2026 (id e-Publica 156500) — exercício 2026, R$ 38.000,00 (10× R$ 3.800,00)
- Empenho 4814/2025 (id e-Publica 152911) — exercício 2025, R$ 20.800,00 (implantação + 2 meses)
- Proc. Administrativo 983/2026 (hash `1CEE2C83A55AE5665568CD1B`) — pedido de AF, **não** a NF em si

**Achado principal (confirma a seção 2.6c):** cada NF mensal tem seu **próprio** Proc. Administrativo, descoberto via varredura por nome na listagem (não pelo processo de AF 983/2026):

| NF | Proc. Administrativo | Hash | Status |
|---|---|---|---|
| NF 21 (R$3.800, NFS-e, 16/04/2026) | 6.986/2026 | `F6D9169CCB0F98D33C2AB23B` | ✅ PDF completo baixado (NFSe + RDF) |
| NF 27 (R$3.800, 28/05/2026) | 8.863/2026 | `B4358E7262010B98D7AA4592` | ✅ PDF completo baixado (NFSe + RDF) |
| NF 13 (R$3.800, 18/02/2026) | não buscado | — | Fora da janela de 3 meses na varredura por nome |
| NF 17 (R$3.800, 18/03/2026) | não buscado | — | Fora da janela de 3 meses na varredura por nome |
| NF 22, 2, 5 (empenho 4814/2025) | não buscado | — | Mesma limitação de janela — varredura ainda não repetida com período maior |

Em ambos os casos confirmados (NF 21 e NF 27): `total_despachos: 2`, `/despachos` devolveu só 1 (mesma limitação da seção 2.6b), mas **irrelevante aqui** — o anexo já estava completo no nível raiz (2 arquivos: `NFSe_XX_Mafra.pdf` + `RDF_SMARTCITYTECXX.pdf`).

**Sequência de consulta validada (método novo, seção 2.6c):**
```
1. GET /processos-administrativos/assuntos                                       → confirmar id_assunto (cacheável)
2. GET /processos-administrativos?pagina=N&data_de=X&data_ate=Y                  → paginar listagem
3. Filtrar: id_assunto in {44519,...} AND "smartcitytec" no assunto_txt           → achou 2 hashes direto, sem busca-por-numero
4. GET /processos-administrativos/{hash}                                          → NF completa no nível raiz
```

**Pendência:** repetir a varredura com janela de 5-6 meses para fechar o quadro completo (NF 13, 17, 22, 2, 5).
