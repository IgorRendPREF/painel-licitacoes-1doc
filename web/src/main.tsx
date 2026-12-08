import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import { lerEu, sair as sairApi } from "./api";
import { Admin } from "./telas/Admin";
import { Contratacao } from "./telas/Contratacao";
import type { Usuario } from "./tipos";
import { Gargalos } from "./telas/Gargalos";
import { Login } from "./telas/Login";
import "./estilo.css";

function limparRascunhos() {
  // Estação compartilhada: nenhum rascunho de anotação (texto puro) pode
  // sobrar depois que a sessão que o escreveu termina.
  Object.keys(localStorage)
    .filter((k) => k.startsWith("rascunho:"))
    .forEach((k) => localStorage.removeItem(k));
}

// Um cabeçalho só, em toda tela (login incluso): brasão e nome do sistema não
// se repetem por página, e a tela de login também precisa dizer "você está no
// lugar certo" antes mesmo de o usuário digitar a senha.
function CabecalhoApp({ aoSair, aoAdmin }: { aoSair?: () => void; aoAdmin?: () => void }) {
  return (
    <header className="cabecalho-app">
      <div className="marca-sistema">
        <img src="/brasao.png" alt="Brasão do Município de Mafra" className="brasao" />
        <div>
          <div className="marca-orgao">Prefeitura Municipal de Mafra</div>
          <div className="marca-produto">Painel de Acompanhamento de Compras</div>
        </div>
      </div>
      {aoSair && (
        <div>
          {aoAdmin && (
            <button type="button" className="btn btn-fantasma" onClick={aoAdmin}>
              Administração
            </button>
          )}
          <button type="button" className="btn btn-fantasma" onClick={aoSair}>
            Sair
          </button>
        </div>
      )}
    </header>
  );
}

function App() {
  const [aberta, setAberta] = useState<number | null>(null);
  // Sobe a cada volta do detalhe: lá se pode arquivar ou desarquivar, e a
  // lista montada por baixo precisa buscar de novo sem perder os filtros.
  const [versao, setVersao] = useState(0);
  // null = ainda não sabemos se há sessão (evita piscar a lista antes de
  // saber); false = sem sessão, mostra login; true = autenticado.
  const [logado, setLogado] = useState<boolean | null>(null);
  const [eu, setEu] = useState<Usuario | null>(null);
  const [vendoAdmin, setVendoAdmin] = useState(false);

  const conferirSessao = () =>
    lerEu().then((u) => { setEu(u); setVendoAdmin(false); setLogado(true); })
      .catch(() => { setEu(null); setLogado(false); });

  useEffect(() => { conferirSessao(); }, []);

  function sair() {
    // Falha ao chamar /api/logout (rede caída, por exemplo) não pode
    // impedir o usuário de sair no navegador: a sessão local é encerrada de
    // qualquer forma.
    sairApi().catch(() => {}).finally(() => {
      limparRascunhos();
      setVendoAdmin(false);
      setLogado(false);
    });
  }

  // Toda a API exige sessão agora: o detalhe carrega texto de cobrança, quem
  // cobrou e o setor cobrado; a lista expõe `cobrado_ha`. Por isso a tela
  // decide se mostra login ANTES de deixar Gargalos disparar qualquer
  // consulta — sem isso a lista chegaria a piscar vazia ou com erro cru de
  // 401 enquanto ainda não se sabe se há sessão.
  if (logado === null) {
    return (
      <>
        <CabecalhoApp />
        <div className="pagina">Carregando…</div>
      </>
    );
  }
  if (!logado) {
    return (
      <>
        <CabecalhoApp />
        <Login aoEntrar={conferirSessao} />
      </>
    );
  }

  return (
    <>
      <CabecalhoApp aoSair={sair}
                    aoAdmin={eu?.admin ? () => { setAberta(null); setVendoAdmin(true); } : undefined} />
      {/* A lista fica montada, só escondida, enquanto o detalhe está aberto:
          desmontar perderia o período e os filtros escolhidos e baixaria todas
          as compras de novo na volta. */}
      {vendoAdmin && aberta === null && (
        <Admin aoVoltar={() => { setVendoAdmin(false); setVersao((v) => v + 1); }}
               aoAbrir={setAberta} aoPedirLogin={() => setLogado(false)} />
      )}
      <div hidden={aberta !== null || vendoAdmin}>
        <Gargalos aoAbrir={setAberta} aoPedirLogin={() => setLogado(false)} versao={versao} />
      </div>
      {aberta !== null && (
        <Contratacao id={aberta} aoVoltar={() => { setAberta(null); setVersao((v) => v + 1); }}
                     aoPedirLogin={() => setLogado(false)} />
      )}
    </>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><App /></React.StrictMode>
);
