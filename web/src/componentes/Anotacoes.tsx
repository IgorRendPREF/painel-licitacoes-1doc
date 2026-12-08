import { useEffect, useState } from "react";
import { ErroApi, registrarAnotacao } from "../api";
import type { Anotacao } from "../tipos";

interface Props {
  id: number;
  anotacoes: Anotacao[];
  aoGravar: () => void;
  aoPedirLogin: () => void;
  // Contratação fora do ciclo de compra: sem formulário, só o aviso. O
  // componente é quem sabe desenhar "Acompanhamento" — duplicar o título no
  // chamador foi o que gerou o `<h2>` repetido que este prop remove.
  bloqueado?: boolean;
}

const UM_DIA_MS = 24 * 60 * 60 * 1000;

function hoje(): string {
  return new Date().toISOString().slice(0, 10);
}

// Rascunho abandonado (digitou, fechou a aba) não pode ficar em texto puro
// por tempo indefinido numa estação compartilhada. Passou de um dia: descarta
// ao carregar, sem vínculo com quem estava logado quando escreveu.
function lerRascunho(chave: string): string {
  const bruto = localStorage.getItem(chave);
  if (!bruto) return "";
  try {
    const { texto, salvo_em } = JSON.parse(bruto);
    if (typeof texto === "string" && Date.now() - salvo_em < UM_DIA_MS) return texto;
  } catch {
    // formato antigo (string crua) ou corrompido: descarta.
  }
  localStorage.removeItem(chave);
  return "";
}

export function Anotacoes({ id, anotacoes, aoGravar, aoPedirLogin, bloqueado }: Props) {
  const chave = `rascunho:${id}`;
  const [tipo, setTipo] = useState("cobranca");
  // O rascunho sobrevive à sessão expirada: perder uma observação longa por
  // timeout é o jeito mais rápido de abandonarem o sistema.
  const [texto, setTexto] = useState(() => lerRascunho(chave));
  // Data do fato, não a de hoje: uma cobrança feita na quarta e só digitada
  // na segunda tem que carregar a quarta, senão o sinal de "cobrado e
  // parado" nunca dispara quando o processo andou no meio.
  const [quando, setQuando] = useState(hoje);
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    if (texto) localStorage.setItem(chave, JSON.stringify({ texto, salvo_em: Date.now() }));
    else localStorage.removeItem(chave);
  }, [chave, texto]);

  // Depois dos hooks (têm que rodar sempre), antes do resto: bloqueado não
  // usa nada do formulário nem do rascunho, só o título que este componente
  // já possui.
  if (bloqueado) {
    return (
      <section style={{ marginTop: "2rem" }}>
        <h2 style={{ fontSize: "1.05rem" }}>Acompanhamento</h2>
        <p style={{ color: "var(--tinta-fraca)" }}>
          Não é possível registrar cobrança ou observação aqui: a contratação já
          saiu do ciclo de compra.
        </p>
      </section>
    );
  }

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    setEnviando(true);
    try {
      await registrarAnotacao(id, { tipo, texto, quando });
      localStorage.removeItem(chave);
      setTexto(""); setErro(null); aoGravar();
    } catch (erro) {
      if (erro instanceof ErroApi && erro.status === 401) {
        setErro("Sua sessão expirou. Entre de novo; o texto foi guardado.");
        aoPedirLogin();
      } else if (erro instanceof ErroApi && erro.detalhe) {
        // O servidor explicou a recusa (ex.: contratação fora do ciclo de
        // compra). "Confira a conexão" aqui manda procurar defeito no lugar
        // errado — não há nada errado com a conexão.
        setErro(erro.detalhe);
      } else {
        // Cobre erro do servidor sem explicação e rede caída: sem este ramo,
        // a rejeição do fetch só reabilitava o botão em silêncio, e quem
        // registrou a cobrança saía da tela achando que tinha gravado.
        setErro("Não foi possível gravar. Confira a conexão e tente de novo.");
      }
    } finally {
      setEnviando(false);
    }
  }

  return (
    <section style={{ marginTop: "2rem" }}>
      <h2 style={{ fontSize: "1.05rem" }}>Acompanhamento</h2>
      <form onSubmit={enviar} style={{ display: "grid", gap: "0.6rem", margin: "0.8rem 0" }}>
        <div style={{ display: "flex", gap: "1rem" }}>
          <label className="radio"><input type="radio" checked={tipo === "cobranca"}
                        onChange={() => setTipo("cobranca")} /> Registrar cobrança</label>
          <label className="radio"><input type="radio" checked={tipo === "observacao"}
                        onChange={() => setTipo("observacao")} /> Observação</label>
        </div>
        <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
          Data em que aconteceu (pode ser retroativa)
          <input className="campo" type="date" value={quando} max={hoje()} required
                 onChange={(e) => setQuando(e.target.value)} />
        </label>
        <textarea className="campo" value={texto} onChange={(e) => setTexto(e.target.value)} rows={3} maxLength={4000}
                  placeholder={tipo === "cobranca" ? "Com quem falou, e o que disseram" : "O que precisa ficar registrado"} />
        <button type="submit" className="btn btn-primario" disabled={enviando} aria-busy={enviando}
                style={{ justifySelf: "start" }}>
          {enviando ? "Gravando…" : "Gravar"}
        </button>
        {erro && <p style={{ color: "var(--age-3)" }}>{erro}</p>}
      </form>

      {anotacoes.length === 0 && (
        <p style={{ color: "var(--tinta-fraca)" }}>
          Nada registrado ainda. Use o formulário acima para a primeira cobrança ou observação.
        </p>
      )}
      {anotacoes.map((a) => (
        <div key={a.id} className="anotacao">
          <div className="anotacao-meta">
            {a.tipo === "cobranca" ? "Cobrança" : "Observação"} · {a.quando} · {a.autor}
            {a.destino && ` · ${a.destino}`}
          </div>
          <div>{a.texto}</div>
        </div>
      ))}
    </section>
  );
}
