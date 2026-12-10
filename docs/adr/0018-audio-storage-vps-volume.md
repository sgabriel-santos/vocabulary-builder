# 0018 — Áudios no disco da VPS, servidos pela API

- **Status:** Aceita
- **Data:** 2026-12-07

## Contexto

A E4 grava um arquivo MP3 por texto com áudio (ADR 0017): ~3.000 arquivos de 3 a 10 KB no backlog (~30 MB) e ~2 MB por mês depois. O overview (§8) previa object storage compatível com S3 (MinIO em desenvolvimento) e o FRD, endereços assinados de expiração curta.

Verificado em 2026-12-07:

- O repositório do MinIO foi **arquivado em 2026-04-25** ("no longer maintained"); a edição comunitária só existe como código-fonte.
- O Cloudflare R2 (já usado no backup, ADR 0002) tem cota gratuita folgada e saída grátis, mas URLs assinadas só no domínio `<account>.r2.cloudflarestorage.com`: outra origem e mais um segredo na API.
- O `FileResponse` do Starlette trata `Range` e envia `accept-ranges: bytes`, que o Safari do iOS exige para `<audio>`.

## Decisão

- **Volume Docker `audio_data` na VPS.** O `worker` monta em `/data/audio` com escrita; a `api` monta só para leitura. A imagem cria `/data/audio` com dono `app`, que o volume nomeado herda.
- **Port `AudioStorage`** (`save`, `delete`, `file_path`) com o adapter `adapters/storage/filesystem.py`: gravação atômica (`.tmp` + `os.replace`), chaves `"{user_id}/{clip_id}.mp3"` e recusa de chaves fora do diretório base. Em desenvolvimento, `backend/.data/audio`.
- **Servido pela API** em `GET /api/v1/audio/{id}`, com a **sessão do dono**: o clip é buscado por `id` e `user_id`, e um id de outro usuário responde 404. A resposta é imutável (`Cache-Control: private, max-age=31536000, immutable`): o arquivo de um id nunca muda. Mesma origem do app, sem CORS e sem endereço assinado.
- **Arquivo ausente** (volume perdido, falha entre o commit e a gravação): a rota responde 404 e devolve o clip para a fila, que o regera.
- **Fora do backup externo:** todo áudio pode ser regerado a partir dos textos, dentro da franquia (runbook, seção 9.4).

## Alternativas consideradas

- **MinIO no compose:** era o plano do overview; descartado por estar arquivado.
- **Cloudflare R2 com URLs assinadas:** sem disco na VPS e sem tráfego pela API, mas com outra origem, mais um segredo e a validade dos endereços para tratar no cliente (pré-carregamento, cache). Para arquivos de poucos KB, o ganho não compensa. É o **caminho de migração** quando houver arquivos grandes (vídeos e áudios longos da F-17): outro adapter do mesmo port.
- **Bytes no Postgres (`bytea`):** simples, mas inflaria o banco e o backup diário com dados regeráveis.

## Consequências

- Nenhuma infraestrutura nova nem segredo a mais na API; o acesso a um áudio é revogado junto com a sessão.
- O FRD foi ajustado (RN-009): o acesso exige a sessão do dono, em vez de um endereço que expira.
- A API serve arquivos estáticos pequenos; com o volume previsto, irrelevante.
- Perder a VPS perde os áudios; a regeração leva cerca de 1 h, dentro da franquia.
- Arquivos órfãos (queda entre o commit e a remoção do arquivo) ficam no disco, com bytes desprezíveis; não há varredura automática.
- API e worker precisam rodar na mesma máquina (volume compartilhado). Separá-los exigiria object storage.

## Atualização (E5, 2026-12-09)

A prática de frases (F-20) guarda gravações da voz do usuário no mesmo volume, atrás do mesmo port `AudioStorage`, sem infraestrutura nova:

- **A `api` monta o volume com escrita:** grava as gravações e o áudio da versão sugerida (ADR 0017).
- **Chave** `recordings/{user_id}/{recording_id}.{m4a|webm|ogg}`, derivada e não gravada no banco. O arquivo fica **como o navegador gravou** (MP4/AAC no Safari, WebM/Opus no Chrome), sem conversão nem ffmpeg; o upload é o corpo binário cru, até 2 MB, e o servidor confere o tipo **e a assinatura dos bytes**, para não servir conteúdo arbitrário com tipo de áudio.
- **Servidas pela API** em `GET /api/v1/practice/recordings/{id}`, com a sessão do dono (id de outro usuário → 404), `Range` e resposta imutável: regravar gera um `recording_id` novo e apaga o arquivo anterior depois do commit.
- **Uma gravação por tentativa**; excluir a rodada apaga as gravações dela (travando todas as tentativas da rodada, para um upload em curso terminar antes e o arquivo novo também ser apagado). Sem limpeza automática: ~500 MB/ano estimados.
- **Não regeráveis e fora do backup, por decisão (RN-013 do [FRD da prática](../sentence-production/frd-sentence-production.md)):** perder o volume perde as gravações; as tentativas continuam, e ouvir a gravação responde 404. Incluí-las no backup no futuro é copiar o diretório `recordings/` no `backup.sh` (ADR 0002). A regeração dos MP3 (runbook, seção 9.4) não pode mais apagar o volume inteiro.
- Um arquivo de gravação ausente responde 404, sem regeração.
