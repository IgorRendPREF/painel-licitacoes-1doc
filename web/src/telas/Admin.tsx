import { useCallback, useEffect, useState } from "react";
import {
  criarUsuario, definirAtivo, ErroApi, listarAtividades, listarUsuarios, redefinirSenha,
} from "../api";
import { MOTIVOS } from "../componentes/Arquivo";
import { data } from "../formato";
import type { Atividade, MotivoArquivo, UsuarioAdmin } from "../tipos";

interface Props { aoVoltar: () => void; aoAbrir: (id: number) => void; aoPedirLogin: () => void; }

const ACOES: Record<string, string> = {
  cobranca: "Cobrança",
  observacao: "Observação",
  arquivar: "Arquivou",
  desarquivar: "Desarquivou",
  coleta: "Pediu atualização dos dados",
  usuario_criado: "Cadastrou usuário",
  usuario_desativado: "Desativou usuário",
  usuario_reativado: "Reativou usuário",
  senha_redefinida: "Redefiniu a senha de",
};

// O arquivamento guarda o motivo como chave ("concluida: texto").
const detalhe = (a: Atividade) => a.acao === "arquivar" && a.detalhe
  ? a.detalhe.replace(/^\w+/, (m) => MOTIVOS[m as MotivoArquivo] ?? m) : a.detalhe;

const hora = (s: string) => s.replace("T", " ").slice(11, 16);

export function Admin({ aoVoltar, aoAbrir, aoPedirLogin }: Props) {
  const [usuarios, setUsuarios] = useState<UsuarioAdmin[] | null>(null);
  const [atividades, setAtividades] = useState<Atividade[] | null>(null);
  const [filtro, setFiltro] = useState<number | "">("");
  const [erro, setErro] = useState<string | null>(null);
  const [novo, setNovo] = useState({ login: "", nome: "", senha: "", admin: false });
  const [senhaDe, setSenhaDe] = useState<number | null>(null);
  const [novaSenha, setNovaSenha] = useState("");

  const falhou = useCallback((e: unknown) => {
    if (e instanceof ErroApi && e.status === 401) { aoPedirLogin(); return; }
    setErro(e instanceof ErroApi && e.detalhe ? e.detalhe
      : e instanceof ErroApi && e.status === 422 ? "Confira os campos: login sem espaços, senha com 8 ou mais caracteres."
      : "Falha ao falar com o servidor.");
  }, [aoPedirLogin]);

  const carregar = useCallback(() => {
    listarUsuarios().then(setUsuarios).catch(falhou);
    listarAtividades(filtro || undefined).then(setAtividades).catch(falhou);
  }, [filtro, falhou]);

  useEffect(() => { carregar(); }, [carregar]);

  async function agir(acao: () => Promise<unknown>) {
    try { await acao(); setErro(null); carregar(); } catch (e) { falhou(e); }
  }

  return (
    <div className="pagina">
      <button type="button" className="btn btn-fantasma" onClick={aoVoltar}
              style={{ marginBottom: "1rem" }}>
        ← Voltar às compras
      </button>
      <header className="topo">
        <div>
          <div className="eyebrow">Administração</div>
          <h1 className="titulo">Usuários e atividades</h1>
        </div>
      </header>
      {erro && <p style={{ color: "var(--age-3)", marginTop: "1rem" }}>{erro}</p>}

      <h2 className="secao-titulo" style={{ marginTop: "1.5rem" }}>Cadastrar usuário</h2>
      <form className="lote-arquivo" onSubmit={(e) => {
        e.preventDefault();
        agir(() => criarUsuario(novo).then(() => setNovo({ login: "", nome: "", senha: "", admin: false })));
      }}>
        <input className="campo" placeholder="Nome" required value={novo.nome}
               onChange={(e) => setNovo({ ...novo, nome: e.target.value })} />
        <input className="campo" placeholder="Login" required pattern="[A-Za-z0-9._\-]+"
               title="Letras, números, ponto, hífen ou sublinhado" value={novo.login}
               onChange={(e) => setNovo({ ...novo, login: e.target.value })} />
        <input className="campo" type="password" placeholder="Senha (8+ caracteres)" required
               minLength={8} autoComplete="new-password" value={novo.senha}
               onChange={(e) => setNovo({ ...novo, senha: e.target.value })} />
        <label className="radio">
          <input type="checkbox" checked={novo.admin}
                 onChange={(e) => setNovo({ ...novo, admin: e.target.checked })} /> Administrador
        </label>
        <button type="submit" className="btn btn-primario">Cadastrar</button>
      </form>

      <table style={{ marginTop: "1rem" }}>
        <thead>
          <tr><th>Nome</th><th>Login</th><th>Situação</th><th>Desde</th><th /></tr>
        </thead>
        <tbody>
          {(usuarios ?? []).map((u) => (
            <tr key={u.id} style={{ cursor: "default" }}>
              <td>{u.nome}{u.admin && <span className="selo">admin</span>}</td>
              <td>{u.login}</td>
              <td>{u.ativo ? "ativo" : <span style={{ color: "var(--age-3)" }}>desativado</span>}</td>
              <td>{data(u.criado_em.replace("T", " "))}</td>
              <td className="num">
                {senhaDe === u.id ? (
                  <form style={{ display: "inline-flex", gap: "0.4rem" }} onSubmit={(e) => {
                    e.preventDefault();
                    agir(() => redefinirSenha(u.id, novaSenha).then(() => { setSenhaDe(null); setNovaSenha(""); }));
                  }}>
                    <input className="campo" type="password" minLength={8} required autoFocus
                           autoComplete="new-password" placeholder="Nova senha" value={novaSenha}
                           onChange={(e) => setNovaSenha(e.target.value)} />
                    <button type="submit" className="btn">Salvar</button>
                    <button type="button" className="btn btn-fantasma" onClick={() => setSenhaDe(null)}>Cancelar</button>
                  </form>
                ) : (
                  <>
                    <button type="button" className="btn btn-fantasma" onClick={() => setSenhaDe(u.id)}>
                      Redefinir senha
                    </button>
                    <button type="button" className="btn btn-fantasma"
                            onClick={() => agir(() => definirAtivo(u.id, !u.ativo))}>
                      {u.ativo ? "Desativar" : "Reativar"}
                    </button>
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <header className="topo" style={{ marginTop: "2.5rem" }}>
        <h2 className="secao-titulo">Registro de atividades</h2>
        <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
          Usuário
          <select className="campo" value={filtro}
                  onChange={(e) => setFiltro(e.target.value ? Number(e.target.value) : "")}>
            <option value="">Todos</option>
            {(usuarios ?? []).map((u) => <option key={u.id} value={u.id}>{u.nome}</option>)}
          </select>
        </label>
      </header>
      {atividades && atividades.length === 0 && (
        <p className="pa-meta" style={{ marginTop: "1rem" }}>Nenhuma atividade registrada.</p>
      )}
      {atividades && atividades.length > 0 && (
        <table style={{ marginTop: "1rem" }}>
          <thead>
            <tr><th>Quando</th><th>Quem</th><th>O quê</th><th>Sobre</th></tr>
          </thead>
          <tbody>
            {atividades.map((a) => (
              <tr key={a.id} style={{ cursor: a.id_emissao ? "pointer" : "default" }}
                  onClick={() => a.id_emissao && aoAbrir(a.id_emissao)}>
                <td>{data(a.em.replace("T", " "))} {hora(a.em)}</td>
                <td>{a.autor}</td>
                <td>
                  {ACOES[a.acao] ?? a.acao}
                  {a.detalhe && <div className="sub">{detalhe(a)}</div>}
                </td>
                <td>
                  {a.pa ? <>PA {a.pa}<div className="sub">{a.objeto}</div></>
                    : a.id_emissao ? <span className="pa-meta">PA fora do período coletado</span> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
