<p align="center">
  <img src="recursos/logo.png" width="96" alt="BuscaPreco">
</p>

<h1 align="center">BuscaPreco</h1>

<p align="center">
  Terminal de consulta de preço (Gertec TC506 e parecidos) ligado direto ao banco do <b>WinThor</b>.<br>
  O cliente passa o produto e vê o mesmo preço que o caixa vai cobrar.
</p>

<p align="center">
  <a href="https://github.com/rubemalecks/BuscaPreco/releases/latest"><img alt="Versão" src="https://img.shields.io/github/v/release/rubemalecks/BuscaPreco?label=vers%C3%A3o&color=0A7CCB"></a>
  <img alt="Windows" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0A7CCB">
  <a href="LICENSE"><img alt="Licença MIT" src="https://img.shields.io/badge/licen%C3%A7a-MIT-0A7CCB"></a>
</p>

## Download

**Versão atual: 0.3.7**

**[⬇ Baixar BuscaPreco-Setup-0.3.7.exe](https://github.com/rubemalecks/BuscaPreco/releases/download/v0.3.7/BuscaPreco-Setup-0.3.7.exe)**

Outras versões e o que mudou em cada uma: [Releases](https://github.com/rubemalecks/BuscaPreco/releases) e
[CHANGELOG.md](CHANGELOG.md).

Na primeira execução o Windows pode mostrar "O Windows protegeu o computador" (o instalador não tem assinatura
digital): clique em **Mais informações** e **Executar assim mesmo**.

## O que faz

- **Preço igual ao do caixa**: usa a função de preço do próprio WinThor, como consumidor final e quantidade 1.
  Entram oferta, preço fixo (rotina 357), cesta básica e política de desconto (rotina 561).
- **Vários terminais**: todos apontam para o mesmo IP e porta; cada um recebe só a resposta da própria consulta.
  Pode ter loja diferente por terminal.
- **Avisos**: produto sem preço ou código não cadastrado gera um aviso do Windows (mesmo com tudo minimizado) e uma
  linha no log. O terminal mostra `NAO PRECIFICADO` ou que não encontrou.
- **Consultas ao vivo**: hora, terminal, código lido, produto, preço e resultado; guardadas por 30 dias.
- **Sem Oracle instalado**: o programa leva o próprio Oracle Instant Client.
- **Senha protegida**: criptografada pelo Windows, numa pasta só de administradores.
- **Roda sozinho**: o servidor sobe com o Windows, sem ninguém logado, e volta se cair.

## Instalar

1. Crie no banco o [usuário de leitura](#usuário-de-leitura-no-banco).
2. Rode o `BuscaPreco-Setup-x.y.z.exe` como administrador. No fim, o assistente abre em 4 passos:

| Passo | O que pede |
|---|---|
| **1. Banco** | Conexão: importa o `tnsnames.ora` (com várias conexões, você escolhe uma) ou servidor, porta e serviço. Usuário de leitura e senha. O teste confere a conexão, as tabelas do WinThor e a permissão na função de preço. |
| **2. Loja** | Filial, região de preço e cliente consumidor final, já sugeridos pelos caixas e cupons. Dá para testar o preço de um código de barras. |
| **3. Terminais** | Mostra o IP e a porta para configurar nos terminais. Durante o teste, cada terminal que conecta entra na lista; clique duplo para dar nome. |
| **4. Concluir** | Grava a configuração criptografada e inicia o servidor. |

<p align="center">
  <img src="docs/telas/1-banco.png" width="420" alt="Passo 1: banco">
  <img src="docs/telas/2-loja.png" width="420" alt="Passo 2: loja">
  <img src="docs/telas/3-terminais.png" width="420" alt="Passo 3: terminais">
  <img src="docs/telas/4-concluir.png" width="420" alt="Passo 4: concluir">
</p>

### Configurar o terminal

Em cada terminal, coloque o **IP do computador servidor** e a **porta 6500** (o assistente mostra os dois).

- **Gertec TC506**: desligue, ligue um teclado PS/2 na lateral, ligue, aperte **P**, senha `admin`, parte de rede.
- **Busca Preço G2 E**: pela página de configuração do terminal no navegador.

O computador servidor precisa de **IP fixo** e de ficar ligado: se o IP mudar, os terminais param de consultar.

## Usar

O ícone perto do relógio fica **verde** com o servidor no ar e **vermelho** com ele parado.

- **Clique duplo**: consultas de preço ao vivo.
- **Botão direito**: consultas, terminais (situação ao vivo), log, cadastrar e testar terminais, configurações,
  reiniciar o servidor.

<p align="center">
  <img src="docs/telas/bandeja-consultas.png" width="640" alt="Consultas de preço ao vivo">
</p>
<p align="center">
  <img src="docs/telas/bandeja-terminais.png" width="420" alt="Situação dos terminais">
  <img src="docs/telas/bandeja-log.png" width="420" alt="Log do servidor">
</p>

O servidor continua rodando mesmo com o ícone fechado. Os avisos de produto sem preço ou não cadastrado aparecem
enquanto o ícone estiver aberto (ele abre sozinho com o login).

## Usuário de leitura no banco

Crie um usuário só para o BuscaPreco. Troque `<dono>` pelo dono das tabelas do WinThor (ex.: `WINTHOR`).

```sql
CREATE USER BUSCAPRECO IDENTIFIED BY "senha";
GRANT CREATE SESSION TO BUSCAPRECO;

-- preço (função do próprio WinThor; ela só lê)
GRANT EXECUTE ON <dono>.BUSCAPRECOS TO BUSCAPRECO;

-- produto e código de barras
GRANT SELECT ON <dono>.PCEMBALAGEM TO BUSCAPRECO;
GRANT SELECT ON <dono>.PCPRODUT    TO BUSCAPRECO;

-- sugestões do assistente (filial, região de preço, consumidor final)
GRANT SELECT ON <dono>.PCFILIAL    TO BUSCAPRECO;
GRANT SELECT ON <dono>.PCCAIXA     TO BUSCAPRECO;
GRANT SELECT ON <dono>.PCPEDCECF   TO BUSCAPRECO;
GRANT SELECT ON <dono>.PCCLIENT    TO BUSCAPRECO;
```

O BuscaPreco **não grava nada** no banco.

## Onde ficam os dados

Tudo em `C:\ProgramData\BuscaPreco`:

| Arquivo | O que é |
|---|---|
| `config.dat` | Configuração e senha, **criptografadas** pelo Windows (DPAPI, chave da máquina). Não abre em outro computador nem no Bloco de Notas. Só administradores e o sistema leem. |
| `buscapreco.log` | Log do servidor (até 5 arquivos de 1 MB). |
| `consultas\AAAA-MM-DD.jsonl` | Consultas de cada dia, guardadas por 30 dias. |
| `status.json` | Situação dos terminais, lida pelo ícone. |

Limite da proteção: um administrador do computador consegue decifrar a senha. Por isso o usuário do banco deve ser
só de leitura.

## Atualizar e desinstalar

- **Atualizar**: rode o instalador novo por cima. Configuração, terminais, log e consultas continuam; não pede
  para configurar de novo.
- **Desinstalar**: pelo Windows ou pelo menu Iniciar. Ele pergunta se é **completa** (apaga também configuração,
  senha, log e consultas) ou se mantém os dados para reinstalar.
  Sem perguntas: `unins000.exe /SILENT /COMPLETO` apaga tudo; `unins000.exe /SILENT` mantém os dados.

## Terminais suportados

| Modelo | Situação |
|---|---|
| Gertec TC506 / TC506 E | testado (TC506 E, firmware 4.4.4 S) |
| Gertec TC501, TC502, TC505, Busca Preço G2 / G2S / G2E | mesmo protocolo, não testados |
| Tanca linha VP | mesmo protocolo sem `#alwayslive`, não testado |
| Elgin VP200 / VP231 | não suportados (protocolo não publicado) |

> **Não instale o ServUni da Gertec num computador com WinThor.** O instalador dele troca o BDE do Windows por
> um sem driver Oracle e o WinThor para de abrir ("SqlOra8.dll não foi encontrado"). Ele também ocupa a porta 6500.

## Problemas comuns

| Sintoma | O que fazer |
|---|---|
| Terminal não conecta | Confira IP e porta no terminal, o IP fixo do servidor e se o ícone está verde. A instalação já libera o firewall. |
| Ícone vermelho | **Reiniciar servidor** no menu do ícone; o motivo fica no **Ver log**. |
| "Porta 6500 ocupada" no log | Outro programa usa a porta (por exemplo, o ServUni). O servidor espera e sobe assim que ela liberar. |
| Terminal mostra preço indisponível | O banco não respondeu (fora do ar, senha trocada). O erro está no log. |
| `DPY-3015` ao testar o banco | O Instant Client não está na pasta do programa: reinstale. |

## Como funciona

O terminal é o **cliente** e o BuscaPreco é o **servidor** (TCP, porta 6500). As mensagens começam com `#` e não
têm terminador:

| Quem fala | Mensagem | Quando |
|---|---|---|
| servidor | `#ok` | ao aceitar a conexão |
| terminal | `#tc506e\|4.4.4 S` | modelo e versão |
| servidor | `#alwayslive` | pede conexão permanente (Gertec) |
| terminal | `#alwayslive_ok` | |
| terminal | `#7891234567890` | código de barras lido |
| servidor | `#NOME DO PRODUTO\|R$ 9,99` | encontrado (nome até 4 linhas de 20 colunas, sem acento) |
| servidor | `#nfound` | não cadastrado |
| servidor | `#live?` / terminal `#live` | a cada 2 minutos sem conversa |

O preço vem de uma consulta à `PCEMBALAGEM` pelo código de barras, que chama a função `BUSCAPRECOS` do WinThor com
a filial, a região de preço e o cliente consumidor final configurados. O primeiro valor da lista que ela devolve é o
preço de venda.

## Desenvolver

Python 3.10 ou mais novo, no Windows.

```
pip install -r requirements.txt pyinstaller
python ferramentas/baixar_instantclient.py        # Oracle Instant Client (fora do Git, licença da Oracle)
```

| Comando | Para quê |
|---|---|
| `python -m buscapreco.servidor --nome "ARROZ 5KG" --preco 12.90` | servidor de teste, sem banco |
| `python -m buscapreco.simulador 7891234567890` | terminal simulado (código `0` = não cadastrado) |
| `python -m buscapreco.assistente` | assistente de configuração |
| `python -m buscapreco.bandeja` | ícone da bandeja |
| `python -m buscapreco.conferir 7891234567890` | todos os preços do WinThor para um código, para comparar com o caixa |
| `ferramentas\gerar_instalador.bat` | gera o instalador em `dist\` (precisa do Inno Setup 6) |
| `python ferramentas/capturar_documentacao.py` | refaz as imagens de `docs/telas` com dados fictícios |

Testes: `python testes/teste_conversa.py`, `teste_terminais.py`, `teste_tns.py` e `teste_assistente.py` (este
precisa de um banco configurado).

| Pasta | Conteúdo |
|---|---|
| `buscapreco/` | servidor, protocolo, banco, assistente, ícone da bandeja |
| `instalador/` | PyInstaller (`BuscaPreco.spec`), Inno Setup (`BuscaPreco.iss`) e a tarefa do Windows |
| `ferramentas/` | Instant Client, logo, instalador, capturas de tela |
| `recursos/` | logo e ícones |
| `testes/` | testes automáticos |

## Licença

[MIT](LICENSE). O instalador inclui o Oracle Instant Client, distribuído sob os termos da Oracle.
WinThor é marca da TOTVS; este projeto não tem ligação com a TOTVS nem com a Gertec.
