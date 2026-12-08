import type {
  Anotacao, Coleta, Detalhe, LinhaArquivada, ListaCompras, ListaContratacoes,
  Atividade, MotivoArquivo, Usuario, UsuarioAdmin,
} from "./tipos";

// Carrega o status HTTP no erro: quem chama precisa distinguir "sessão
// expirou" (401, reabre login) de qualquer outra falha (erro genérico).
// Nenhuma tela pode confundir uma falha técnica (rede caída, 500, JSON
// inválido) com um fato de negócio ("não encontrado", "credenciais erradas").
export class ErroApi extends Error {
  status: number;
  /** Motivo que o servidor deu, quando deu. Indefinido quando não houve corpo
   *  JSON (rede caída, 502 de proxy): aí não há explicação de negócio, e quem
   *  trata mostra a mensagem de falha técnica. */
  detalhe?: string;
  constructor(status: number, url: string, detalhe?: string) {
    super(`${status} em ${url}`);
    this.status = status;
    this.detalhe = detalhe;
  }
}

// O FastAPI devolve {"detail": "..."} em HTTPException. Leitura tolerante de
// propósito: o tratamento de erro não pode quebrar por causa de um corpo
// inesperado, e o `detail` do 422 de validação vem como lista, não string.
async function motivoDe(r: Response): Promise<string | undefined> {
  try {
    const corpo: unknown = await r.json();
    const d = (corpo as { detail?: unknown })?.detail;
    return typeof d === "string" ? d : undefined;
  } catch {
    return undefined;
  }
}

async function pegar<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new ErroApi(r.status, url, await motivoDe(r));
  return r.json() as Promise<T>;
}

async function enviar<T>(url: string, corpo?: unknown): Promise<T> {
  const r = await fetch(url, {
    method: "POST",
    headers: corpo === undefined ? undefined : { "Content-Type": "application/json" },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
  });
  if (!r.ok) throw new ErroApi(r.status, url, await motivoDe(r));
  return r.status === 204 ? (undefined as T) : (r.json() as Promise<T>);
}

export interface FiltroConsulta {
  q?: string;
  secretaria?: string;
  setorDemandante?: string;
  setor?: string;
  so_atrasadas?: boolean;
  lista?: string;
  ano?: string;
}

export function listarContratacoes(f: FiltroConsulta): Promise<ListaContratacoes> {
  const p = new URLSearchParams();
  if (f.q) p.set("q", f.q);
  if (f.secretaria) p.set("secretaria", f.secretaria);
  if (f.setorDemandante) p.set("setor_demandante", f.setorDemandante);
  if (f.setor) p.set("setor", f.setor);
  if (f.so_atrasadas) p.set("so_atrasadas", "true");
  if (f.lista && f.lista !== "andamento") p.set("lista", f.lista);
  if (f.ano) p.set("ano", f.ano);
  return pegar(`/api/contratacoes?${p}`);
}

export const listarCompras = () => pegar<ListaCompras>("/api/compras");

export const listarArquivadas = () => pegar<LinhaArquivada[]>("/api/arquivadas");

export const arquivar = (id: number, motivo: MotivoArquivo, texto: string) =>
  enviar<void>(`/api/contratacoes/${id}/arquivar`, { motivo, texto });

export const desarquivar = (id: number) =>
  enviar<void>(`/api/contratacoes/${id}/desarquivar`);

export const executarColeta = () => enviar<void>("/api/coleta/executar");

export const lerColeta = () => pegar<Coleta>("/api/coleta");

export const lerDetalhe = (id: number) => pegar<Detalhe>(`/api/contratacoes/${id}`);

export const listarUsuarios = () => pegar<UsuarioAdmin[]>("/api/admin/usuarios");

export const criarUsuario = (u: { login: string; nome: string; senha: string; admin: boolean }) =>
  enviar<UsuarioAdmin>("/api/admin/usuarios", u);

export const definirAtivo = (id: number, ativo: boolean) =>
  enviar<void>(`/api/admin/usuarios/${id}/ativo`, { ativo });

export const redefinirSenha = (id: number, senha: string) =>
  enviar<void>(`/api/admin/usuarios/${id}/senha`, { senha });

export const listarAtividades = (usuarioId?: number) =>
  pegar<Atividade[]>(`/api/admin/atividades${usuarioId ? `?usuario_id=${usuarioId}` : ""}`);

export const lerEu = () => pegar<Usuario>("/api/eu");

export const entrar = (login: string, senha: string) =>
  enviar<Usuario>("/api/login", { login, senha });

export const sair = () => enviar<void>("/api/logout");

export function registrarAnotacao(
  id: number, dados: { tipo: string; texto: string; quando: string },
) {
  return enviar<Anotacao>(`/api/contratacoes/${id}/anotacoes`, dados);
}
