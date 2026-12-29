# 0023 — Cadastro por convite e identidade com o Google

- **Status:** Aceita
- **Data:** 2026-12-28
- **Revê:** [ADR 0003](0003-auth-password-server-side-sessions.md) (contas só pela CLI, sem OAuth)

## Contexto

O beta fechado (F-22, [FRD](../accounts/frd-accounts.md), [blueprint](../accounts/blueprint-accounts.md)) precisa que a pessoa convidada crie a conta sozinha, com senha ou com o Google. O ADR 0003 só previa contas criadas pela CLI e descartou OAuth porque, na PWA do iOS, o retorno autentica o navegador e não o app.

As forças em jogo:

- Um convite para N contas não pode criar N+1, mesmo com cadastros simultâneos, e abandonar o cadastro não pode gastá-lo.
- O cadastro tem passos, e a conta só nasce no segundo. A senha e a identidade do Google precisam sobreviver entre eles sem virar conta.
- Um e-mail igual não prova que a conta é da mesma pessoa.
- Os usuários usam Android, onde o retorno ao app instalado é descrito pela documentação do Chrome, mas não garantido.

## Decisão

- **Continuam a senha com Argon2id e a sessão server-side em cookie** do ADR 0003. O Google só confirma a identidade: não guardamos tokens dele nem os usamos como sessão.
- **Convite com contador, gasto na mesma transação da conta.** Um `UPDATE` condicional (`used_accounts < max_accounts`, não vencido, não cancelado) trava a linha e decide quem fica com o último uso. O banco guarda só o hash do token; o link aparece uma vez.
- **Senha só na memória da página entre os passos.** O servidor a recebe junto com o idioma e o nível, ao criar a conta.
- **Identidade do Google em `google_flows`**, uma linha temporária ligada a um cookie `HttpOnly`: 10 minutos para ir e voltar, 30 para concluir. A linha guarda também `state`, `nonce` e o verificador do PKCE.
- **OpenID Connect com código de autorização, todo no servidor**, com `httpx`, atrás do port `GoogleIdentityProvider`. Escopos `openid` e `email`. As declarações do ID token são conferidas; a assinatura não, porque ele vem direto do Google por HTTPS, com o segredo do cliente.
- **A conta é reconhecida pelo `sub`, nunca pelo e-mail.** E-mail igual ao de uma conta com senha pede essa senha uma vez. E-mail de uma conta já ligada a outro Google é recusado.
- **Toda conta tem senha ou Google**, garantido por `CHECK`.
- **O botão só aparece no app instalado onde o retorno foi testado.** No iPhone instalado, nunca.

## Alternativas consideradas

- **Criar a conta no passo 1, incompleta:** simplificaria os passos, mas gastaria o convite de quem desiste e deixaria contas sem idioma.
- **Guardar os dados do passo 1 no servidor ou no `sessionStorage`:** exigiria guardar a senha, ainda que por pouco tempo, para evitar só a redigitação após recarregar.
- **Identidade do Google num cookie assinado:** dispensaria a tabela, mas não garante uso único e traria uma chave de assinatura para administrar.
- **Contar as contas do convite em vez de um contador:** excluir uma conta devolveria o uso (RN-015).
- **SDK do Google no navegador ou One Tap:** script de terceiro na página de login, e a validação no servidor continuaria necessária.
- **Biblioteca de OAuth (Authlib):** o fluxo tem duas chamadas e um provedor; `httpx` e `google-auth` já estão no projeto.
- **Ligar pelo e-mail verificado, sem senha:** quem tivesse cadastrado antes o endereço de outra pessoa dividiria a conta com ela.

## Consequências

- Um segredo novo na `api`, que precisa existir na VPS **antes** do merge. Sem as credenciais, o app funciona e o botão some.
- `users.password_hash` passa a aceitar nulo: todo código que verifica senha precisa tratar esse caso.
- Conta só com Google não tem como entrar se perder o acesso a ele, até existir a criação de senha por e-mail (entrega B).
- O projeto no Google fica em "Testing": sem lista de usuários nem aviso para esses escopos, mas a tela do Google mostra o domínio, e não "Nexo", até a verificação da marca (entrega C).
- O ADR 0003 continua valendo para sessão, CSRF e hash de senha.
