# -*- coding: utf-8 -*-
"""Contrato HTTP. Só forma de dado; nenhuma regra mora aqui."""
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class Credenciais(BaseModel):
    login: str
    senha: str


class Usuario(BaseModel):
    id: int
    login: str
    nome: str
    admin: bool = False


class UsuarioAdmin(Usuario):
    ativo: bool
    criado_em: str


class NovoUsuario(BaseModel):
    login: str = Field(min_length=2, max_length=60, pattern=r"^[A-Za-z0-9._-]+$")
    nome: str = Field(min_length=2, max_length=120)
    senha: str = Field(min_length=8, max_length=200)
    admin: bool = False


class NovaSenha(BaseModel):
    senha: str = Field(min_length=8, max_length=200)


class Ativo(BaseModel):
    ativo: bool


class Atividade(BaseModel):
    id: int
    em: str
    acao: str
    autor: str
    usuario_id: int
    id_emissao: Optional[int] = None
    detalhe: Optional[str] = None
    pa: Optional[str] = None          # "123/2026", quando a ação é sobre um PA
    objeto: Optional[str] = None


class ColetaManual(BaseModel):
    """A coleta pedida pelo painel. Tudo None enquanto ninguém pediu."""
    rodando: bool = False
    iniciada_em: Optional[str] = None
    percentual: Optional[int] = None
    fase: Optional[str] = None
    falhou: bool = False
    liberada_em: Optional[str] = None   # None = pode pedir de novo


class Coleta(BaseModel):
    pronto: bool
    coletado_em: Optional[str] = None
    cadeias: int = 0
    manual: ColetaManual = ColetaManual()


class Linha(BaseModel):
    id: int
    objeto: str
    demandante: str
    onde: str
    elo: str
    # Posição do elo no fluxo. O cliente ordena por este número sem saber o
    # que ele significa; a ordem em si mora em cadeias.ORDEM_ELO.
    ordem_elo: int = 9
    etapa: str
    setor: str
    pa: str
    dias: Optional[int] = None
    normal: Optional[float] = None
    quieto: Optional[int] = None
    excesso: Optional[float] = None
    faixa: Optional[str] = None
    parcial: bool
    irmaos: int
    secretaria: str
    cobrado_ha: Optional[int] = None
    ano: Optional[int] = None          # ano do PA inicial, o que o filtro usa
    hash: str = ""                     # identidade do 1Doc, para o link da faxina
    pessoa: str = ""                   # com quem está, na última tramitação
    aberta_em: Optional[str] = None    # AAAA-MM-DD da raiz: o filtro de período
    com_requisitante: bool = False
    situacao: str = "andamento"        # andamento | contratada | encerrada
    concluida_em: Optional[str] = None # AAAA-MM-DD do primeiro PA de contrato
    lead: Optional[int] = None         # dias da abertura ao contrato


class ListaCompras(BaseModel):
    linhas: list[Linha]
    conferir: int                      # tamanho da fila de faxina, para o rodapé
    arquivadas: int = 0                # arquivadas no painel, para o rodapé


class ComQuem(BaseModel):
    """Onde a compra está e o último despacho, da última tramitação."""
    setor: str = ""
    pessoa: Optional[str] = None
    desde: Optional[str] = None
    despacho_texto: Optional[str] = None
    despacho_autor: Optional[str] = None
    despacho_em: Optional[str] = None
    despacho_privado: bool = False


class Resumo(BaseModel):
    # Contagens do universo inteiro, não do filtrado: alimentam os blocos e a
    # linha de honestidade do rodapé.
    em_andamento: int
    esquecidas: int
    a_conferir: int
    sem_rastreio: int


class ListaContratacoes(BaseModel):
    resumo: Resumo
    linhas: list[Linha]


class Passagem(BaseModel):
    """Uma permanência numa etapa, do `entrou` ao `saiu`. A faixa vem pronta:
    os limiares moram em consulta.FAIXAS e não se repetem no cliente."""
    etapa: str
    setor: str
    usuario: str
    inicio: str
    fim: Optional[str] = None          # None = ainda está nela
    dias: Optional[float] = None
    normal: Optional[float] = None
    excesso: Optional[float] = None
    faixa: Optional[str] = None


class Membro(BaseModel):
    id_emissao: Optional[int] = None
    # Quem gerou este PA. É o que permite a tela desenhar a hierarquia; sem
    # ele, a ordem da lista é convenção implícita que o cliente não conhece.
    id_emissao_base: Optional[int] = None
    # Identidade do 1Doc, não do nosso banco: é o que monta o link "abrir no
    # 1Doc" (https://mafra.1doc.com.br/?pg=doc/ver&hash=...), não usado pra
    # nenhuma lógica de domínio aqui.
    hash: str
    pa: str
    assunto: str
    elo: str
    situacao: str
    setor: str
    etapa_atual: Optional[str] = None
    ultima_movimentacao: Optional[str] = None
    passagens: list[Passagem]


class Anotacao(BaseModel):
    id: int
    id_emissao: int
    tipo: str
    texto: Optional[str] = None
    quando: str
    registrado_em: str
    destino: Optional[str] = None
    autor: str


class NovaAnotacao(BaseModel):
    tipo: Literal["cobranca", "observacao"]
    # 4000 caracteres é folgado para uma observação e barra abuso (upload de
    # texto gigante); nem a coluna SQLite nem middleware limitam, então o
    # piso é aqui.
    texto: Optional[str] = Field(default=None, max_length=4000)
    quando: Optional[str] = None

    @field_validator("quando")
    @classmethod
    def _quando_valida(cls, v):
        if v is None:
            return v
        try:
            d = datetime.strptime(v, "%Y-%m-%d").date()
        except ValueError:
            raise ValueError("Data inválida. Use o formato AAAA-MM-DD.")
        if d > date.today():
            raise ValueError("Data não pode ser no futuro.")
        return v


MotivoArquivo = Literal["concluida", "cancelada", "duplicada", "substituida", "outro"]


class EventoArquivo(BaseModel):
    id: int
    id_emissao: int
    acao: Literal["arquivar", "desarquivar"]
    motivo: Optional[str] = None
    texto: Optional[str] = None
    em: str
    autor: str


class NovoArquivo(BaseModel):
    # Lista fechada para dar para filtrar e contar depois; "outro" exige texto.
    motivo: MotivoArquivo
    texto: Optional[str] = Field(default=None, max_length=4000)

    @field_validator("texto")
    @classmethod
    def _limpa(cls, v):
        return (v or "").strip() or None

    @model_validator(mode="after")
    def _outro_exige_texto(self):
        if self.motivo == "outro" and not self.texto:
            raise ValueError("Em \"Outro\", descreva o motivo.")
        return self


class LinhaArquivada(BaseModel):
    linha: Linha
    arquivamento: EventoArquivo


class Detalhe(BaseModel):
    linha: Linha
    com_quem: Optional[ComQuem] = None   # None sem ponta viva
    membros: list[Membro]
    parcial: bool
    # False quando a ponta saiu do ciclo ativo (dormente há 90 dias, ou
    # chegou em Execução): a tela mostra o histórico preservado e avisa,
    # em vez de fazer a anotação sumir junto com a contratação.
    ativa_no_ciclo: bool = True
    # Mesmo predicado que decide o POST (consulta.aceita_registro): a tela
    # pergunta ao servidor se pode mostrar o formulário em vez de
    # reimplementar a regra e arriscar divergir dela de novo. Sem valor
    # padrão de propósito: "pode escrever" é o tipo de campo que não deve
    # falhar aberto quando alguém esquecer de preenchê-lo na rota.
    aceita_registro: bool
    anotacoes: list[Anotacao] = []
    arquivada: Optional[EventoArquivo] = None      # arquivamento que vale agora
    historico_arquivo: list[EventoArquivo] = []
    # Tramitação que desfez sozinha o último arquivamento, se foi o caso.
    voltou_em: Optional[str] = None
