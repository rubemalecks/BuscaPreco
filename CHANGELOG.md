# Histórico de versões

## 0.3.7 (01/12/2026)

Primeira versão publicada.

- Servidor dos terminais Gertec TC506 (testado no TC506 E) e compatíveis, com vários terminais ao mesmo tempo.
- Preço do WinThor pela função de preço do próprio sistema, como consumidor final: oferta, preço fixo (357),
  cesta básica e desconto (561).
- Assistente de instalação em 4 passos: banco (importa `tnsnames.ora`), loja, terminais (teste ao vivo) e concluir.
- Configuração e senha criptografadas pelo Windows (DPAPI) em pasta só de administradores.
- Oracle Instant Client junto do programa: funciona mesmo com um Oracle Client antigo no computador.
- Ícone na bandeja: consultas ao vivo, situação dos terminais, log, configurações e reiniciar o servidor.
- Aviso do Windows e linha no log para produto **não precificado** e **não cadastrado**.
- Atualização por cima mantendo os dados; desinstalação completa opcional.
- Depois de reinstalar ou reiniciar, o servidor não cai se a porta ainda estiver presa: espera e sobe sozinho.
