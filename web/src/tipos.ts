export interface Linha {
  id: number;
  objeto: string;
  demandante: string;
  onde: string;
  elo: string;
  ordem_elo: number;
  etapa: string;
  setor: string;
  pa: string;
  dias: number | null;
  normal: number | null;
  quieto: number | null;
  excesso: number | null;
  faixa: string | null;
  parcial: boolean;
  irmaos: number;
  secretaria: string;
  cobrado_ha: number | null;
  ano: number | null;
  hash: string;
  pessoa: string;
  aberta_em: string | null;          // AAAA-MM-DD da raiz
  com_requisitante: boolean;
  situacao: Situacao;
  concluida_em: string | null;
  lead: number | null;               // dias da abertura ao contrato
}

export type Situacao = "andamento" | "contratada" | "encerrada";

export interface ListaCompras {
  linhas: Linha[];
  conferir: number;
  arquivadas: number;
}

export type MotivoArquivo = "concluida" | "cancelada" | "duplicada" | "substituida" | "outro";

export interface EventoArquivo {
  id: number; id_emissao: number; acao: "arquivar" | "desarquivar";
  motivo: MotivoArquivo | null; texto: string | null; em: string; autor: string;
}

export interface LinhaArquivada { linha: Linha; arquivamento: EventoArquivo; }

export interface ComQuem {
  setor: string;
  pessoa: string | null;
  desde: string | null;
  despacho_texto: string | null;
  despacho_autor: string | null;
  despacho_em: string | null;
  despacho_privado: boolean;
}

export interface Resumo {
  em_andamento: number;
  esquecidas: number;
  a_conferir: number;
  sem_rastreio: number;
}

export interface ListaContratacoes {
  resumo: Resumo;
  linhas: Linha[];
}

export interface ColetaManual {
  rodando: boolean;
  iniciada_em: string | null;
  percentual: number | null;
  fase: string | null;
  falhou: boolean;
  liberada_em: string | null;
}

export interface Coleta {
  pronto: boolean;
  coletado_em: string | null;
  cadeias: number;
  manual: ColetaManual;
}

export interface Usuario {
  id: number;
  login: string;
  nome: string;
  admin: boolean;
}

export interface UsuarioAdmin extends Usuario {
  ativo: boolean;
  criado_em: string;
}

export interface Atividade {
  id: number; em: string; acao: string; autor: string; usuario_id: number;
  id_emissao: number | null; detalhe: string | null;
  pa: string | null; objeto: string | null;
}

export interface Passagem {
  etapa: string; setor: string; usuario: string;
  inicio: string; fim: string | null;
  dias: number | null; normal: number | null;
  excesso: number | null; faixa: string | null;
}

export interface Membro {
  id_emissao: number | null; id_emissao_base: number | null; hash: string; pa: string;
  assunto: string; elo: string; situacao: string; setor: string;
  etapa_atual: string | null; ultima_movimentacao: string | null; passagens: Passagem[];
}

export interface Anotacao {
  id: number; id_emissao: number; tipo: string; texto: string | null;
  quando: string; registrado_em: string; destino: string | null; autor: string;
}

export interface Detalhe {
  linha: Linha;
  com_quem: ComQuem | null;
  membros: Membro[];
  parcial: boolean;
  // False quando a contratação saiu do ciclo ativo (dormente ou em
  // Execução): a tela mostra o histórico preservado e avisa.
  ativa_no_ciclo: boolean;
  // Mesmo predicado do servidor que decide o POST: a tela pergunta em vez de
  // reimplementar a regra (consulta.py, aceita_registro).
  aceita_registro: boolean;
  anotacoes: Anotacao[];
  arquivada: EventoArquivo | null;
  historico_arquivo: EventoArquivo[];
  voltou_em: string | null;
}
