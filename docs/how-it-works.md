# Como funciona por dentro

Diagramas do que está construído, uma seção curta por funcionalidade. O desenho segue o código de dezembro de 2026. Cada seção termina com links para o FRD (o que a funcionalidade deve fazer) e os [ADRs](adr/README.md) (por que foi construída assim). O FRD registra o que foi combinado na época; onde ele divergir daqui, vale o que está aqui.

## Visão geral

```mermaid
flowchart LR
    subgraph cel["Celular ou computador"]
        APP["App (PWA)<br/>e service worker"]
    end

    subgraph vps["VPS"]
        CH["Caddy do host<br/>(HTTPS)"]
        WEB["web<br/>arquivos do app<br/>e repasse de /api"]
        API["api<br/>responde ao app"]
        WK["worker<br/>filas de IA e áudio,<br/>lembretes"]
        DB[("PostgreSQL<br/>dados e filas")]
        VOL[("Volume<br/>áudios e gravações")]
    end

    subgraph ext["Serviços externos"]
        IA["Gemini (textos) e<br/>Google Cloud TTS (voz)"]
        PUSH["Serviço de push"]
    end

    APP <--> CH
    CH <--> WEB
    WEB <--> API
    API <--> DB
    API <--> VOL
    WK <--> DB
    WK --> VOL
    WK --> IA
    WK --> PUSH
    API -->|"só na prática"| IA
    PUSH -.->|"notificação"| APP
```

- **A API e o worker não conversam entre si.** Os dois se encontram no banco: a API grava o que precisa ser feito, e o worker procura trabalho a cada 5 segundos. A fila é o próprio dado: um termo "pendente" já é um item da fila.
- **O que pode esperar vai para o worker.** Só a prática chama a IA direto da API, porque ali a pessoa está esperando a resposta na tela.
- **O worker faz uma coisa por vez, nesta ordem de prioridade:** enriquecer termos, traduzir frases de contexto, preparar exercícios e gerar áudio. Os lembretes correm em paralelo, para não esperar essa fila.
- **O gasto com IA tem dois limites, definidos pelo operador:** um diário por conta e um mensal para todas, no horário de Brasília. Com o da conta atingido, as filas dela param e continuam no dia seguinte; com o global (ou limite zero), a IA fica em pausa. Nos dois casos a prática e os pedidos de nova geração são recusados com um aviso, e a revisão e a captura continuam ([ADR 0024](adr/0024-ai-spending-limits.md)). Conta suspensa não entra e não consome IA.

Saiba mais: ADRs [0001](adr/0001-hosting-vps-compose-caddy.md) e [0013](adr/0013-shared-edge-caddy-on-host.md) (hospedagem), [0014](adr/0014-postgres-queue-and-worker-service.md) (fila e worker), [0015](adr/0015-llm-provider-gemini.md) (Gemini).

## Contas e convites

### Criar e gastar um convite

```mermaid
sequenceDiagram
    actor OP as Operador
    participant CLI as CLI
    participant DB as Postgres
    actor P as Convidado
    participant API as API
    OP->>CLI: create-invite --days 7 --accounts 1
    CLI->>CLI: sorteia o token (32 bytes aleatórios)
    CLI->>DB: grava o hash do token, o prazo e o número de contas
    CLI-->>OP: link /invite/token, só desta vez
    OP->>P: envia o link
    P->>API: abre o link
    API->>DB: procura o hash do token (só leitura)
    API-->>P: cadastro ou "Este convite não vale mais"
    P->>API: "Criar conta" (fim do passo 2)
    API->>DB: soma um uso, se o convite ainda vale
    API->>DB: cria a conta e a sessão, na mesma transação
    API-->>P: passo 3, já com a sessão
```

O convite é uma linha da tabela `invites`. A situação não é gravada: sai dos dados a cada leitura, nesta ordem.

| Situação | Quando |
|---|---|
| Cancelado | O operador rodou `cancel-invite` |
| Esgotado | O número de contas criadas chegou ao limite |
| Vencido | O prazo passou |
| Válido | Nenhum dos anteriores |

- **O link é a chave:** quem o tiver entra, até o limite de contas. Ele não fica preso a um e-mail.
- **O link não pode ser recuperado:** o banco guarda só o hash (SHA-256) do token. Perdeu, cancele e crie outro.
- **Duas pessoas no último uso:** o `UPDATE` do convite só soma se ainda houver uso, e a trava da linha põe os cadastros em fila. A segunda vê o convite inválido.
- **Tudo ou nada:** se a conta não puder ser criada (e-mail já usado, por exemplo), o uso volta.
- **Cancelar não afeta as contas já criadas,** e excluir uma conta não devolve o uso.

Comandos: `just cli create-invite` em desenvolvimento; em produção, [runbook, 13.1](../deploy/README.md#131-convidar-e-cancelar).

### Passos do cadastro

```mermaid
flowchart TD
    OP["Operador: create-invite (CLI)"] --> LINK["Link /invite/token<br/>prazo e número de contas"]
    LINK --> CONF{"Convite vale?"}
    CONF -->|"não"| NAO["Este convite não vale mais"]
    CONF -->|"sim"| P1["Passo 1: Google ou<br/>e-mail e senha"]
    P1 --> P2["Passo 2: idioma e nível"]
    P2 --> CRIA["Cria a conta, gasta um uso<br/>do convite e abre a sessão"]
    CRIA --> P3["Passo 3: interesses<br/>(opcional)"]
    P3 --> FIM["Boas-vindas e<br/>entrada no app"]
```

- **Nada é gravado como conta antes do "Criar conta".** Abrir o link ou parar no meio não gasta o convite. A validade é conferida de novo na criação.
- **A senha só sai do navegador na criação.** O passo 1 envia apenas o e-mail, para avisar se ele já tem conta.
- **Google:** o retorno passa pela API, que confere o `state` e troca o código. Quem já tem conta com o mesmo e-mail digita a senha uma única vez para ligar as duas. Sem conta e sem convite, nada é criado.

Saiba mais: [FRD](accounts/frd-accounts.md), ADRs [0003](adr/0003-auth-password-server-side-sessions.md) (sessões), [0023](adr/0023-invite-signup-google-identity.md) (convite e Google) e [0024](adr/0024-ai-spending-limits.md) (limites).

## Captura e enriquecimento de um termo

A pessoa anota uma palavra ou expressão, com a frase onde a encontrou se quiser (F-01). A IA completa com sentidos, tradução e exemplos (F-02).

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuário
    participant App
    participant API
    participant DB as Banco
    participant W as Worker
    participant IA as Gemini

    U->>App: Anota o termo e a frase de contexto
    App->>API: Envia a captura
    API->>DB: Grava o termo como pendente e a frase
    API-->>App: Salvo
    Note over U,App: Já pode anotar o próximo.<br/>O app consulta até o termo ficar pronto.

    rect rgba(124, 92, 255, 0.12)
        Note over DB,IA: Enriquecer o termo
        W->>DB: Reserva o próximo pendente
        W->>IA: Termo, frases, nível e interesses
        IA-->>W: Sentidos, traduções e exemplos
        Note over W: Confere o formato da resposta
        alt Termo reconhecido
            W->>DB: Grava o resultado e cria o cartão de revisão
        else Não reconhecido
            W->>DB: Marca o termo, sem criar cartão
        end
    end

    opt Termo enriquecido, com frase de contexto
        rect rgba(0, 130, 220, 0.12)
            Note over DB,IA: Traduzir a frase, em outra chamada
            W->>DB: Reserva a frase
            W->>IA: Frase, termo e sentido usado nela
            IA-->>W: Tradução
            W->>DB: Grava a tradução
        end
    end
```

- **Capturar nunca espera a IA.** Se o termo já existe, a nova anotação se junta a ele, e ele volta para a fila. Se a pessoa editou o conteúdo à mão, o app só avisa que há contexto novo, para não apagar a edição.
- **A IA pode ajustar o texto**, corrigindo a grafia ou levando à forma do dicionário. Se o resultado for igual a outro termo da conta, o app propõe juntar os dois.
- **A tradução vem depois porque usa o resultado do enriquecimento:** o sentido em que o termo aparece naquela frase.
- **Quando algo falha:** erro passageiro tem até 3 tentativas, e resposta fora do formato, um pedido de correção. Depois disso, o termo fica marcado com erro e a pessoa pode reprocessar. A tradução volta sozinha no dia seguinte, em até 3 dias diferentes.

### Escrever em português

Quem não sabe escrever a palavra escreve em português o que quer dizer, escolhe uma sugestão e salva com um toque (F-24).

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuário
    participant App
    participant API
    participant DB as Banco
    participant IA as Gemini

    U->>App: Escreve em português
    App->>API: Busca no idioma ativo
    API->>IA: Na própria requisição (até 2 chamadas)
    IA-->>API: De 1 a 3 sugestões, nada reconhecido ou frase inteira
    API->>DB: Registra o custo das chamadas
    API-->>App: Sugestões, marcando os termos que a pessoa já tem
    U->>App: Escolhe e salva
    App->>API: Termo, texto em português e distinção
    API->>DB: Grava o termo pendente e a ocorrência
    Note over DB: Daqui em diante, a mesma fila do enriquecimento
```

- **A busca não grava termo nem texto.** Só o salvamento guarda o que a pessoa escreveu. Se o termo já existe, ele fica como está.
- **O enriquecimento recebe o sentido pretendido** (o texto em português e a distinção) e destaca o sentido correspondente.
- **Na revisão,** enquanto o cartão usa frases da IA, ele prefere as do sentido pretendido.

Saiba mais: FRDs da [captura em português](portuguese-capture/frd-portuguese-capture.md), da [captura](term-capture/frd-term-capture.md), do [enriquecimento](term-enrichment/frd-term-enrichment.md) e da [tradução do contexto](context-translation/frd-context-translation.md); ADRs [0014](adr/0014-postgres-queue-and-worker-service.md) (fila) e [0015](adr/0015-llm-provider-gemini.md) (Gemini).

## Áudio

Termos já enriquecidos, seus exemplos e suas frases de contexto ganham áudio automaticamente (F-11).

```mermaid
sequenceDiagram
    autonumber
    participant W as Worker
    participant DB as Banco
    participant TTS as Google Cloud TTS
    participant VOL as Volume da VPS
    participant API
    participant App

    rect rgba(124, 92, 255, 0.12)
        Note over W,DB: Descobrir o que falta
        W->>DB: Compara os textos que devem ter áudio<br/>com os áudios que existem
        W->>DB: Cria os que faltam, remove os sem uso
    end

    rect rgba(0, 160, 120, 0.12)
        Note over W,VOL: Gerar, um por vez
        W->>DB: Reserva o próximo pendente
        W->>TTS: Texto e voz do idioma
        TTS-->>W: MP3
        W->>VOL: Salva o arquivo
        W->>DB: Marca como pronto
    end

    rect rgba(0, 130, 220, 0.12)
        Note over VOL,App: Tocar
        App->>API: Pede o áudio, com a sessão
        API->>DB: O áudio é desta conta e está pronto?
        API->>VOL: Lê o arquivo
        API-->>App: MP3, que fica no cache do navegador
    end
```

- **Comparar em vez de avisar.** Ninguém pede um áudio ao salvar um termo. O worker compara o que deveria existir com o que existe, e isso cobre texto novo, texto editado, termo excluído e troca de voz.
- **O áudio é do texto, não do termo.** O mesmo texto na mesma conta e voz é gerado uma vez só. Texto alterado ganha outro áudio, por isso o navegador pode guardar o arquivo sem risco de tocar a versão antiga.
- **Na revisão, o app baixa antes** o áudio do cartão seguinte, para tocar sem espera.
- **O gasto tem trava:** perto do fim da franquia gratuita do mês, a geração para e volta no mês seguinte.
- **Quando algo falha:** depois de 3 tentativas, o áudio fica com erro e a pessoa pode pedir para gerar de novo.

Saiba mais: [FRD do áudio](term-audio/frd-term-audio.md); ADRs [0017](adr/0017-tts-google-cloud-chirp3.md) (voz e custo) e [0018](adr/0018-audio-storage-vps-volume.md) (armazenamento).

## Revisão

Cada termo enriquecido tem um cartão. A nota que a pessoa dá decide quando ele volta (F-06).

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuário
    participant App
    participant API
    participant FSRS as Agendador (FSRS)
    participant DB as Banco

    App->>API: Pede a sessão
    API->>DB: Lê os cartões e o que já foi feito hoje
    API->>FSRS: Quanto daria cada uma das 4 notas?
    API-->>App: Cartão, exercício e os 4 intervalos

    loop Até acabar a fila do dia
        U->>App: Responde
        opt Múltipla escolha, escuta ou lacuna
            App->>API: Pede a correção ou o verso
            API-->>App: Verso e, se houver resposta certa,<br/>a nota sugerida
        end
        U->>App: Dá a nota: Again, Hard, Good ou Easy

        App->>API: Envia a nota
        API->>FSRS: Estado do cartão e nota
        FSRS-->>API: Novo estado e próxima data
        API->>DB: Grava o cartão, o histórico<br/>e o dia estudado
        API-->>App: Próximo cartão, com a sessão recalculada
    end
```

- **O FSRS estima a memória de cada cartão.** O número principal é a estabilidade: em quantos dias a chance de lembrar cai para 90%. Acertar aumenta a estabilidade, e o cartão volta mais tarde. Errar reduz, e ele volta logo.
- **O intervalo escrito no botão é o que será gravado,** porque a prévia e a nota fazem a mesma conta.
- **Não há sessão guardada no servidor.** A cada nota, a API escolhe o próximo cartão de novo: primeiro os que voltam em minutos e já venceram, depois os vencidos intercalados com os novos, dentro dos limites do dia.
- **Desfazer** devolve o cartão ao estado anterior e desconta a nota do dia em que ela contou.

Saiba mais: [FRD da revisão](spaced-repetition/frd-spaced-repetition.md); ADRs [0016](adr/0016-review-scheduling-and-session.md) (agendamento), [0020](adr/0020-study-days-recorded.md) (dias estudados) e [0022](adr/0022-account-time-zone.md) (quando o dia vira).

## Escada de exercícios

O exercício fica mais difícil conforme a memória do cartão se firma (F-08). O degrau sai da estabilidade, em dias.

```mermaid
stateDiagram-v2
    state "Degrau 1: menos de 7 dias" as D1 {
        MC: Múltipla escolha
    }
    state "Degrau 2: de 7 a menos de 14 dias" as D2 {
        ES: Escuta
        RE: Reconhecimento
        [*] --> ES
        ES --> RE: na revisão seguinte
        RE --> ES: na revisão seguinte
    }
    state "Degrau 3: 14 dias ou mais" as D3 {
        LA: Lacuna
    }

    [*] --> D1: cartão novo
    D1 --> D2: chega a 7 dias
    D2 --> D3: chega a 14 dias
    D3 --> D2: cai abaixo de 14
    D2 --> D1: cai abaixo de 7
```

| Exercício | O que a pessoa faz |
|---|---|
| Múltipla escolha | Escolhe a tradução certa entre quatro |
| Escuta | Ouve a frase e tenta entender antes de ler |
| Reconhecimento | Lê o termo e a frase e tenta lembrar o significado |
| Lacuna | Escreve o termo que falta na frase |

- **O degrau não é gravado:** é calculado na hora de mostrar o cartão. Uma nota pode pular um degrau, para cima ou para baixo.
- **Reconhecimento é o plano B.** Se as opções, o áudio ou a frase de lacuna ainda não estão prontos, o cartão aparece como reconhecimento. A pessoa também pode trocar para ele.
- **O worker prepara o material com a IA:** opções erradas para os cartões do degrau 1, frases de lacuna para os do degrau 3.
- **A resposta certa fica no servidor** até a pessoa responder. A correção só sugere a nota, e quem decide é a pessoa.

Saiba mais: [FRD da escada](exercise-ladder/frd-exercise-ladder.md); ADRs [0016](adr/0016-review-scheduling-and-session.md) (escolha do exercício) e [0014](adr/0014-postgres-queue-and-worker-service.md) (material no worker).

## Prática com avaliação da IA

A pessoa escreve uma frase usando de 2 a 4 termos sorteados, e a IA avalia (F-20). Depois, se quiser, grava a própria voz para comparar com a versão sugerida.

### Escrever e receber a avaliação

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuário
    participant App
    participant API
    participant DB as Banco
    participant IA as Gemini
    participant TTS as Google Cloud TTS

    App->>API: Pede um sorteio
    API->>DB: Escolhe entre os termos já revisados
    API-->>App: Termos sorteados (nada é gravado)
    U->>App: Escreve a frase e envia
    App->>API: Envia a frase
    API->>DB: Termos ainda valem?<br/>Limite de IA atingido?
    API->>IA: Frase, termos, sentidos e nível
    alt Avaliou
        IA-->>API: Uso de cada termo, correções<br/>e versão sugerida
        API->>DB: Grava a tentativa e o dia estudado
        API->>TTS: Versão sugerida
        TTS-->>API: MP3, salvo no volume
        API-->>App: Avaliação e áudio
        App->>U: Mostra o resultado
    else Não conseguiu avaliar
        API-->>App: Não foi possível avaliar
        Note over U,App: Nada é gravado.<br/>O texto continua no campo.
    end
```

- **Aqui a IA roda na própria requisição,** porque a pessoa está esperando. São no máximo duas chamadas por envio.
- **Sair da tela não perde a avaliação:** ela termina e aparece no histórico.
- **O áudio não atrapalha.** Se a voz falhar, a avaliação aparece do mesmo jeito e o worker gera o áudio depois.
- **A prática não mexe nos cartões de revisão,** mas conta como dia estudado.

### Gravar a própria voz e comparar

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuário
    participant App
    participant API
    participant VOL as Volume da VPS
    participant DB as Banco

    Note over U,App: Com a avaliação na tela
    U->>App: Ouve a versão sugerida
    U->>App: Toca em "Gravar e comparar"
    App->>U: Navegador pede o microfone, se preciso
    U->>App: Lê em voz alta e toca em "Parar"
    Note over App: Para sozinho em 30 segundos

    App->>API: Envia a gravação
    Note over API: Confere o formato, o tamanho<br/>e se a tentativa é desta conta
    API->>VOL: Salva o arquivo
    API->>DB: Liga a gravação à tentativa
    opt Já havia uma gravação
        API->>VOL: Apaga a anterior
    end
    API-->>App: Gravação salva

    U->>App: Toca a própria gravação
    App->>API: Pede o arquivo, com a sessão
    API->>VOL: Lê o arquivo
    API-->>App: Áudio
    Note over U,App: Compara de ouvido com a versão sugerida
```

- **Quem compara é a pessoa.** Nenhuma IA ouve a gravação, e ela não vai para nenhum serviço externo. A avaliação automática da pronúncia é outra funcionalidade (F-09), ainda não construída.
- **Fica uma gravação por tentativa.** Regravar substitui a anterior, e excluir a rodada apaga as gravações dela.
- **Não há cópia de segurança.** As gravações ficam fora do backup: se o volume se perder, elas se perdem também. Foi uma escolha, registrada no ADR 0018.
- **Sair da tela durante a gravação a descarta.** O envio só começa depois de parar.

Saiba mais: [FRD da prática](sentence-production/frd-sentence-production.md); ADRs [0014](adr/0014-postgres-queue-and-worker-service.md) (por que na API), [0015](adr/0015-llm-provider-gemini.md) (Gemini) e [0018](adr/0018-audio-storage-vps-volume.md) (gravações).

## Lembretes por notificação

O app avisa o celular de quem ainda não estudou no dia (F-25), no horário de onde a pessoa está (F-26). São duas partes: ativar o celular, uma vez, e enviar os avisos, todo dia.

### Ativar o celular

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuário
    participant App as App no celular
    participant Push as Serviço de push<br/>(Google, no Android)
    participant API
    participant DB as Banco

    App->>API: Busca os lembretes da conta
    API-->>App: Horário e chave VAPID pública
    U->>App: Toca em "Quero o lembrete"<br/>ou liga nas configurações
    App->>U: Android pede a permissão
    alt Permitiu
        U-->>App: Permitir
        App->>Push: Registra o aparelho com a chave pública
        Push-->>App: Endereço e chaves deste aparelho
        App->>API: Envia o endereço e as chaves
        API->>DB: Guarda o aparelho nesta sessão de login<br/>e liga os lembretes da conta
        API-->>App: Lembretes ligados
    else Bloqueou
        U-->>App: Não permitir
        Note over App: Nada é registrado.<br/>As configurações ensinam a liberar.
    end
```

- **Permissão e registro são coisas diferentes.** A permissão deixa o Android mostrar avisos. O registro cria o endereço para onde o servidor envia.
- **As chaves VAPID provam quem está enviando.** A pública vai para o app e fica ligada ao registro. A privada só existe no worker, que assina cada envio com ela. O serviço de push recusa quem não tiver a privada correspondente.
- **O aparelho pertence ao login.** Sair da conta apaga o registro. Ao abrir, o app confere o registro e o refaz se preciso.

### Enviar o aviso

```mermaid
sequenceDiagram
    participant W as Worker<br/>(tarefa dos lembretes)
    participant DB as Banco
    participant Push as Serviço de push
    participant SW as Service worker<br/>(no celular)
    actor U as Usuário

    loop A cada 30 segundos, para cada conta com lembretes ligados
        W->>DB: Lê o horário escolhido e o fuso da conta
        Note over W: Está na hora, no fuso da conta?<br/>Se não, espera a próxima volta.

        rect rgba(124, 92, 255, 0.12)
            Note over W,DB: 1. Decidir
            W->>DB: Este horário já foi decidido hoje?
            Note over W: Se já foi, para aqui.
            W->>DB: Já estudou hoje? Ofensiva, cartões, aparelhos
            Note over W: Escolhe o aviso, ou decide não avisar
        end

        rect rgba(255, 170, 0, 0.12)
            Note over W,DB: 2. Gravar
            W->>DB: Grava a decisão, mesmo a de não avisar
            Note over DB: Só cabe uma por conta, dia e horário
        end

        opt Decidiu avisar
            rect rgba(0, 160, 120, 0.12)
                Note over W,Push: 3. Enviar, uma vez por aparelho
                W->>Push: Aviso cifrado, assinado e com validade
                Push-->>W: Aceito (ainda não é entregue)
            end

            rect rgba(0, 130, 220, 0.12)
                Note over Push,U: 4. Entregar
                Push->>SW: Entrega quando o celular tem conexão,<br/>dentro da validade
                alt App aberto na frente
                    Note over SW: Não mostra nada
                else App fechado ou em segundo plano
                    SW->>U: Mostra a notificação
                    U->>SW: Toca
                    SW->>U: Abre o app na tela do aviso
                end
            end
        end
    end
```

São quatro passos separados, e cada um pode dar certo sem o seguinte:

| Passo | O que significa | O que ainda não garante |
|---|---|---|
| Decidir | O worker escolheu o aviso do horário, ou nenhum | Que algo foi enviado |
| Gravar | A decisão está em `reminder_slots` e não será refeita | Que algo foi enviado |
| Enviar | O serviço de push aceitou (`reminder_sent` no log) | Que chegou ao celular |
| Entregar | O celular recebeu e o service worker tratou | Nada volta ao servidor: ele não sabe se apareceu |

**No máximo um aviso de cada tipo por dia.** Há dois horários: o do **lembrete**, escolhido pelo usuário, e o da **ofensiva**, às 21h30, só para quem tem 2 dias seguidos ou mais em risco. Cada um é decidido uma única vez por dia. Por isso, mudar o horário depois que o lembrete do dia já foi decidido não gera outro: o novo vale a partir do dia seguinte. Com o lembrete às 20h ou mais tarde e a ofensiva em risco, os dois viram um só, o da ofensiva, no horário do lembrete.

**Quem para de estudar recebe cada vez menos.** O lembrete sai todo dia até 2 dias depois do último estudo; a partir daí, só ao completar 3 e 7 dias. Quem ainda não adicionou nenhum termo recebe no máximo três convites, espalhados numa semana.

**O fuso é o da conta.** O celular o informa ao abrir o app, e tanto o horário quanto a virada do dia o seguem. Ativar, mudar o horário ou trocar de fuso não dispara um horário que já passou.

**Gravar antes de enviar é de propósito.** Se o worker cair entre os dois passos, aquele aviso se perde, mas nunca sai em dobro.

**Quando algo falha:**

- **Worker parado na hora:** ele ainda envia se voltar em até 1 hora (e, no lembrete, antes das 21h30).
- **Recusa temporária do serviço de push ou falha ao conectar:** tenta de novo dentro desse mesmo prazo, se a pessoa ainda não estudou.
- **Resposta incerta, como tempo esgotado depois de conectar:** não repete, porque o aviso pode ter saído.
- **Aparelho que não existe mais:** o registro é apagado.
- **Celular sem conexão:** o serviço de push guarda o aviso até ele vencer: 21h30 para o lembrete, meia-noite para o da ofensiva.

Saiba mais: FRDs dos [lembretes](reminders/frd-reminders.md) e do [horário local](local-time/frd-local-time.md); ADRs [0021](adr/0021-scheduled-reminders-web-push.md) (chaves, agendamento e envio) e [0022](adr/0022-account-time-zone.md) (fuso da conta).
