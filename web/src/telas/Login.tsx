import { useState } from "react";
import { entrar, ErroApi } from "../api";

export function Login({ aoEntrar }: { aoEntrar: () => void }) {
  const [login, setLogin] = useState("");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  // O login verifica a senha com scrypt propositalmente caro (~450ms): sem
  // sinal visual nesse intervalo a tela parece travada e o clique se repete.
  const [enviando, setEnviando] = useState(false);

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    setEnviando(true);
    setErro(null);
    try {
      await entrar(login, senha);
      aoEntrar();
    } catch (e) {
      if (e instanceof ErroApi) {
        setErro(e.status === 429
          ? "Tentativas demais. Aguarde quinze minutos."
          : "Credenciais inválidas.");
      } else {
        setErro("Falha ao contatar o servidor.");
      }
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="pagina" style={{ maxWidth: 380, marginTop: "10vh" }}>
      <h1 className="titulo">Entrar</h1>
      <form onSubmit={enviar} style={{ display: "grid", gap: "0.8rem", marginTop: "1.5rem" }}>
        <input className="campo" placeholder="usuário" value={login}
               onChange={(e) => setLogin(e.target.value)}
               autoFocus disabled={enviando} />
        <input className="campo" type="password" placeholder="senha" value={senha}
               onChange={(e) => setSenha(e.target.value)} disabled={enviando} />
        <button type="submit" className="btn btn-primario" disabled={enviando} aria-busy={enviando}>
          {enviando ? "Entrando…" : "Entrar"}
        </button>
        {erro && <p style={{ color: "var(--age-3)" }}>{erro}</p>}
      </form>
    </div>
  );
}
