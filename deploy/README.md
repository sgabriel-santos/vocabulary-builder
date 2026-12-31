# Runbook de produção

Tudo que o Vocabulary Builder roda na VPS. A VPS é **compartilhada** com as stacks do GBS Ops Flow (Ubuntu 26.04, operada como `root`). Sistema, Docker, Caddy do host, firewall, SSH e convenções de porta são descritos no **guia da VPS** (`GUIA-VPS.md`, fora deste repositório). Este runbook cobre só o que é do vocab, seguindo a receita "Outra aplicação" do guia.

Decisões: [ADR 0001](../docs/adr/0001-hosting-vps-compose-caddy.md) (VPS + Compose), [0013](../docs/adr/0013-shared-edge-caddy-on-host.md) (Caddy de borda no host), [0002](../docs/adr/0002-postgres-on-vps-with-offsite-backup.md) (Postgres e backup), [0010](../docs/adr/0010-docker-images-and-compose-layout.md) (imagens e compose), [0011](../docs/adr/0011-ci-cd-auto-deploy-with-rollback.md) (deploy e rollback).

```
Internet ──HTTPS──▶ Caddy do host (systemd, :80 :443, Let's Encrypt; compartilhado)
                     └── nexo.gbs-software.com.br ──▶ 127.0.0.1:9001
                                                       │
Projeto compose `vocab`:                               ▼
                    web (Caddy + SPA, só HTTP :80)   ← único serviço com porta, só em loopback
                     ├── /api/*  → api:8000
                     └── /*      → SPA (fallback index.html)
                    api ──▶ db (postgres:18, volume vocab_db_data)
                     └── prática (E5): avaliação ──▶ Gemini, versão sugerida ──▶ Cloud TTS, na própria requisição
                    migrate (one-off: alembic upgrade head, antes da api e do worker)
                    worker (enriquecimento por IA e áudio: fila no db ──▶ Gemini e Cloud TTS; sem porta)
                     └── grava os áudios no volume vocab_audio_data, que a api serve;
                         a api grava ali as gravações do usuário e o áudio da versão sugerida
```

| Item | Valor |
|---|---|
| Domínio | `nexo.gbs-software.com.br` |
| Porta no host | `127.0.0.1:9001` (faixa 9001+ do guia da VPS) |
| Diretório | `/opt/vocab` (fora de `/opt/gbs`, que é varrido pelo backup do GBS) |
| Projeto compose | `vocab` (containers `vocab-<serviço>-1`, rede `vocab_default`, volume `vocab_db_data`) |

## Layout no VPS

```
/opt/vocab/                          # dono: deploy
├── .env                             # configuração de produção (chmod 600, não versionado)
├── current_tag                      # SHA em produção (gravado pelo deploy.sh após o smoke test e o worker healthy)
├── backup.env                       # configuração do backup (chmod 600, não versionado; seção 6)
├── backup/                          # chmod 700
│   ├── age-recipients.txt           # chave pública do age (a privada fica fora do VPS)
│   └── tmp/                         # temporários do backup.sh (apagados ao fim de cada execução)
└── deploy/                          # copiado do repositório a cada deploy (rsync --delete, exceto secrets/)
    ├── compose.prod.yaml
    ├── deploy.sh
    ├── backup.sh                    # executado pelo vocab-backup.service
    ├── backup.env.example
    ├── restore-test.sh              # usado na máquina local, não no VPS
    ├── systemd/                     # units do backup (instaladas em /etc/systemd/system/; seção 6.2)
    ├── README.md
    └── secrets/                     # chmod 700, dono deploy; criado à mão, nunca sobrescrito pelo deploy
        ├── postgres_password        # chmod 444 (ver "Segredos")
        ├── gemini_api_key           # chmod 444, worker e api (seções 7 e 10)
        ├── gcp_tts_credentials      # chmod 444, JSON da service account do TTS, worker e api (seções 9 e 10)
        ├── vapid_private_key        # chmod 444, só o worker (seção 11)
        └── google_client_secret     # chmod 444, só a api (seção 13)
```

Fora de `/opt/vocab`: `~deploy/.config/rclone/rclone.conf` (credencial do R2, `chmod 600`) e as units em `/etc/systemd/system/vocab-backup.{service,timer}`.

## 1. Setup inicial na VPS (uma vez)

Execute como `root` na VPS (`ssh root@<ip da VPS>`). Docker, Compose, Caddy do host e atualizações automáticas já existem (guia da VPS). Hardening do host (firewall, SSH) é pendência do guia da VPS, fora deste runbook.

### 1.1 Pré-checagem

```bash
ss -tlnp | grep :9001 || echo "9001 livre"   # porta reservada para o vocab
docker compose version
free -h && df -h /                            # o compose do vocab limita ~2,8 GB no total
apt-get install -y rsync curl                 # o CI usa rsync; o deploy.sh usa curl
```

### 1.2 Usuário `deploy`

O GitHub Actions entra na VPS como `deploy`, dono de `/opt/vocab`. Ele fica no grupo `docker` (o que equivale a root no host) e **sem sudo**.

```bash
adduser --disabled-password --gecos "" deploy
usermod -aG docker deploy
mkdir -p /opt/vocab/deploy/secrets
chown -R deploy:deploy /opt/vocab
chmod 700 /opt/vocab/deploy/secrets
```

> O grupo `docker` dá ao `deploy` controle sobre **todos** os containers da VPS, inclusive os do GBS. A chave dele é exclusiva do CI e fica só no Environment `production` do GitHub.

Gere, **na sua máquina**, um par de chaves exclusivo do deploy (sem passphrase, já que o CI o usa):

```bash
ssh-keygen -t ed25519 -C vocab-deploy -f ~/.ssh/vocab-deploy -N ""
```

No VPS, coloque a chave **pública** em `~deploy/.ssh/authorized_keys` com restrições (sem `command=`: o CI precisa rodar `rsync` e o `deploy.sh`):

```bash
sudo -u deploy mkdir -p -m 700 /home/deploy/.ssh
echo 'no-port-forwarding,no-agent-forwarding,no-X11-forwarding ssh-ed25519 AAAA... vocab-deploy' \
  | sudo -u deploy tee /home/deploy/.ssh/authorized_keys
chmod 600 /home/deploy/.ssh/authorized_keys
```

A chave **privada** vai só para o secret `DEPLOY_SSH_KEY` do Environment `production` (seção 2). Para revogar o acesso do CI, basta remover essa linha do `authorized_keys`.

### 1.3 Configuração e segredos

`/opt/vocab/.env` (dono `deploy`, `chmod 600`; crie com `sudo -u deploy sh -c 'umask 077; cat > /opt/vocab/.env'` e cole o conteúdo):

```dotenv
APP_ENV=production
APP_DOMAIN=nexo.gbs-software.com.br
LOG_LEVEL=INFO
LOG_FORMAT=json
POSTGRES_HOST=db
POSTGRES_PORT=5432
POSTGRES_DB=vocab
POSTGRES_USER=vocab
SESSION_COOKIE_SECURE=true
SESSION_TTL_DAYS=60
LOGIN_RATE_LIMIT=5/minute
SIGNUP_RATE_LIMIT=20/minute
GOOGLE_CLIENT_ID=<client ID de produção; seção 13>
GOOGLE_TIMEOUT_SECONDS=10
```

> **Não** coloque `POSTGRES_PASSWORD` no `.env`: variável de ambiente tem precedência sobre `/run/secrets` no pydantic-settings. A senha vem só do arquivo de secret.

Senha do Postgres:

```bash
sudo -u deploy sh -c 'umask 077; openssl rand -base64 32 | tr -d "\n" > /opt/vocab/deploy/secrets/postgres_password'
chmod 444 /opt/vocab/deploy/secrets/postgres_password
```

Chave do Gemini e variáveis do LLM: seção [7](#7-gemini-enriquecimento-por-ia). Credencial e variáveis do áudio: seção [9](#9-áudio-e4). Chaves dos lembretes: seção [11](#11-lembretes-f-25). Secret do login com o Google: seção [13](#13-contas-e-convites-f-22). Sem os arquivos `secrets/gemini_api_key`, `secrets/gcp_tts_credentials`, `secrets/vapid_private_key` e `secrets/google_client_secret`, o `docker compose up` falha.

**Por que 444 e não 600:** sem Swarm, o Compose monta o arquivo de secret por bind mount, preservando dono e modo do host. O processo da `api` roda como `app` (uid 1000) dentro do container. Com `600`, ele só conseguiria ler o arquivo se o `deploy` também tivesse uid 1000. A proteção fica no diretório `secrets/` (`700`, dono `deploy`): nenhum outro usuário do host chega ao arquivo. A senha só é usada pelo Postgres na **primeira** inicialização do volume `db_data`; trocá-la depois exige `ALTER USER` no banco.

### 1.4 DNS (Registro.br)

Na zona `gbs-software.com.br`: registro `A` `nexo` → IP da VPS. Confira antes de seguir: `dig +short nexo.gbs-software.com.br`. O Caddy do host só consegue emitir o certificado quando o domínio já aponta para a VPS.

### 1.5 Caddy do host

Acrescente ao `/etc/caddy/Caddyfile` (sem o snippet `gbs_cliente`, que é do GBS):

```caddy
nexo.gbs-software.com.br {
	reverse_proxy 127.0.0.1:9001
}
```

```bash
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile && systemctl reload caddy
```

Se a config for inválida, o reload falha e a anterior continua no ar (o GBS não cai). Até o primeiro deploy, `https://nexo.gbs-software.com.br` responde `502`, porque ainda não há nada na `9001`. O certificado é emitido mesmo assim (`journalctl -u caddy --since "5 min ago"`).

HTTPS, redirect HTTP → HTTPS e HTTP/3 são do Caddy do host. Headers de segurança, cache e fallback da SPA ficam no `frontend/Caddyfile` (versionado, dentro da imagem `web`).

### 1.6 Registrar no guia da VPS

O guia da VPS manda registrar toda aplicação nova. Atualize as seções 3 (`/opt/vocab`), 4 (stack `vocab`), 6 (porta 9001, registro DNS, bloco do Caddy) e o histórico. Atualize também a cópia de referência do Caddyfile do host.

## 2. GitHub (uma vez)

1. **Settings → Environments → `production`**, com *deployment branch rule* permitindo só a `main`.
2. Secrets do Environment:

   | Secret | Valor |
   |---|---|
   | `DEPLOY_HOST` | IP ou hostname do VPS |
   | `DEPLOY_SSH_KEY` | conteúdo de `~/.ssh/vocab-deploy` (chave privada) |
   | `DEPLOY_KNOWN_HOSTS` | saída de `ssh-keyscan -t ed25519 <host>`, **conferida** contra a fingerprint vista no console do VPS (`ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`) |

3. Variáveis do Environment: `APP_DOMAIN` = `nexo.gbs-software.com.br` e `DEPLOY_USER` = `deploy`. O `DEPLOY_USER` é variável, não secret: o GitHub mascara nos logs todo texto igual ao valor de um secret, e "deploy" apareceria como `***`.
4. Depois do primeiro push de imagens, conferir em **Packages** que `vocab-api` e `vocab-web` estão ligados ao repositório (o `LABEL org.opencontainers.image.source` das imagens faz isso). Sem a ligação, o `GITHUB_TOKEN` do deploy não consegue fazer `pull`.

## 3. Deploy

Automático a cada merge na `main` (`.github/workflows/deploy.yml`): CI → build e push de `vocab-api:<sha>` e `vocab-web:<sha>` no GHCR → `rsync` de `deploy/` → `deploy.sh <sha>` via SSH.

O `deploy.sh`:

1. Valida o SHA (`^[0-9a-f]{40}$`) e faz `docker login ghcr.io` com o token recebido pelo stdin.
2. `docker compose pull` e `up -d --remove-orphans` com `IMAGE_TAG=<sha>`. O `migrate` roda antes da `api` (`depends_on`).
3. Smoke test: até 10 tentativas, a cada 6 s, de `https://$APP_DOMAIN/api/v1/health`.
4. Espera o `worker` ficar `healthy` (até 12 checagens, a cada 5 s).
5. Sucesso: grava `/opt/vocab/current_tag`, remove imagens antigas (mantém as duas tags mais recentes de cada imagem) e faz `docker logout`.
6. Falha (smoke test ou worker): `docker logout`, mensagem de erro e `exit 1` (job vermelho). **Não há rollback automático** e `current_tag` não muda.

Todos os comandos abaixo rodam no VPS, como `deploy`, a partir de `/opt/vocab/deploy`. Para encurtar:

```bash
cd /opt/vocab/deploy
export IMAGE_TAG="$(cat /opt/vocab/current_tag)"
alias dc='docker compose --env-file /opt/vocab/.env -f compose.prod.yaml'
```

### Primeiro usuário

Não há cadastro público: as outras contas entram por convite (seção [13](#13-contas-e-convites-f-22)). A primeira é criada pela CLI, depois do primeiro deploy:

```bash
dc run --rm api python -m app.cli create-user <seu-email>   # senha via prompt (mínimo 8 caracteres)
```

O mesmo comando cria outra conta sem convite. A conta criada pela CLI começa estudando inglês (A1, 10 novos e 100 revisões por dia); a pessoa adiciona outro idioma pelo seletor do cabeçalho. No cadastro por convite, o idioma e o nível são escolhidos na tela.

### Operação do dia a dia

```bash
dc ps                       # estado dos serviços
dc logs -f --tail=100 api   # logs da api (JSON); também: worker, web, db, migrate
curl -s http://127.0.0.1:9001/api/v1/health   # direto no web, sem o Caddy do host
dc exec db psql -U vocab vocab
```

Confira nos logs da `api` que o IP real do cliente aparece nas linhas de acesso. O rate limit de login depende disso. O Caddy do host monta o `X-Forwarded-For`, o Caddy do `web` o repassa (`trusted_proxies`) e a `api` o lê (`--proxy-headers`). Se aparecer sempre o mesmo IP interno do Docker, todos os clientes estão dividindo um único limite.

### Contas e limites de IA

Cada conta tem um limite **diário** de gasto com IA (padrão US$ 0,20), e a soma de todas as contas, um limite **mensal** (padrão US$ 20,00), os dois no fuso de Brasília. Só o operador muda os limites; no app, a pessoa vê apenas a porcentagem do dia. Com um deles atingido, termos e materiais novos esperam na fila e a prática e os pedidos de nova geração são recusados; revisão, captura e o que já foi gerado continuam ([ADR 0024](../docs/adr/0024-ai-spending-limits.md)).

```bash
dc run --rm api python -m app.cli list-accounts                      # situação, limite, gasto do dia e do mês, total global
dc run --rm api python -m app.cli set-account-limit <email> 0.30     # US$ por dia; 0 pausa a IA da conta
dc run --rm api python -m app.cli set-global-limit 20                # US$ por mês; 0 pausa a IA de todos
dc run --rm api python -m app.cli suspend-account <email>            # derruba as sessões e para a IA e os lembretes
dc run --rm api python -m app.cli reactivate-account <email>
```

A fila volta sozinha quando o período vira ou o limite aumenta, sem reiniciar o `worker`. A conta suspensa não entra e nada é apagado; depois de reativada, a pessoa entra de novo e reativa os lembretes no aparelho.

## 4. Rollback (manual)

Reimplanta uma tag já publicada no GHCR, sem rebuild:

- **GitHub:** Actions → *Deploy* → *Run workflow* → `sha` = SHA anterior (veja o histórico de deploys ou `current_tag` antes do deploy ruim); ou
- **Terminal:** `just deploy-rollback <sha>` (requer `gh` autenticado).

O `workflow_dispatch` faz checkout da `main` **atual**, então o `compose.prod.yaml` copiado é o da `main`, não o da época do `<sha>`. Se o compose mudou de forma incompatível nesse intervalo, reverta o compose num PR em vez de usar o rollback.

**Rollback depois de uma migração:** o rollback não reverte o schema, e o `migrate` da imagem anterior não conhece a migração nova e falha (`Can't locate revision`). Por isso o *Deploy* por `workflow_dispatch` não sobe a `api`. O caminho depende da migração:

- **Compatível com a versão anterior** (o caso comum, spec §4.4): reimplante na VPS sem o `migrate`. A imagem anterior roda no schema novo:

  ```bash
  IMAGE_TAG=<sha anterior> dc up -d --no-deps api worker web
  echo <sha anterior> > /opt/vocab/current_tag
  ```

  As duas tags mais recentes ficam na VPS. O próximo merge na `main` volta ao fluxo normal.

- **Destrutiva ou incompatível:** antes, rode o `downgrade` com a imagem **nova**, a única que conhece a migração. Depois, faça o rollback normal para a tag anterior:

  ```bash
  IMAGE_TAG=<sha com falha> dc run --rm migrate alembic downgrade <revisão anterior>
  ```

**Rollback da F-21 (vários idiomas):** as migrações `0007` a `0009` não são compatíveis com a versão anterior. Voltar para uma imagem de antes da F-21 exige `alembic downgrade 0006` com a imagem da F-21, e o downgrade **apaga os termos e as rodadas em coreano** (nível e limites do inglês voltam para `user_settings`). Faça um backup manual antes do deploy da F-21 (seção 6.3).

**Rollback da F-22 (contas):** as migrações `0017` (limites) e `0018` (convites e Google) são compatíveis: use o caminho sem o `migrate`. Voltar para antes da `0017` desliga o limite global de IA. Voltar para antes da `0018` deixa sem acesso quem só entra com o Google; não rode o downgrade dela havendo contas assim: ele para com uma mensagem, em vez de apagá-las.

## 5. Volumes (cuidado)

| Volume | Conteúdo | Perder significa |
|---|---|---|
| `vocab_db_data` | Banco de dados | Restaurar o último backup diário (seção 6.5); perda de até 24 h de dados |
| `vocab_audio_data` | Áudios dos termos e frases (MP3) e, em `recordings/`, as gravações da prática (E5) | MP3: regerar (seção 9.4). Gravações: **perdidas**, não há como regerar (seção 10). O volume fica fora do backup de propósito |

Os certificados ficam com o Caddy do host (`/var/lib/caddy/`), fora deste projeto.

Nunca rode `docker compose down -v` em produção.

## 6. Backup e restore

Desenho: [ADR 0002](../docs/adr/0002-postgres-on-vps-with-offsite-backup.md) e spec §11.7. O backup do vocab é próprio, fora do `backup-gbs.sh` do GBS, que só varre `/opt/gbs/*`.

```
vocab-backup.timer (06:30 UTC) ─▶ backup.sh (como deploy)
  pg_dump -Fc (dentro do container db) → pg_restore --list (dump legível)
  → age (chave pública) → rclone → R2 vocab-backups/daily/AAAA-MM-DD.dump.age
                                   (+ monthly/AAAA-MM.dump.age no dia 1)
  → ping no Healthchecks.io (/start, sucesso ou /fail)
```

| Item | Valor |
|---|---|
| Bucket | Cloudflare R2 `vocab-backups` |
| Retenção | lifecycle do bucket: `daily/` 14 dias, `monthly/` 186 dias (o script não apaga nada) |
| Criptografia | `age`; chave pública no VPS, chave privada **só** no gerenciador de senhas |
| Alerta | Healthchecks.io: período de 1 dia, tolerância de 2 h, notificação por e-mail |

**Peças do backup:**

| Peça | Papel | Configuração | Se falhar |
|---|---|---|---|
| `vocab-backup.timer` e `.service` (systemd) | Disparam o `backup.sh` todo dia às 06:30 UTC (+ até 15 min aleatórios). Com `Persistent=true`, uma execução perdida (VPS desligada no horário) roda no boot seguinte | `/etc/systemd/system/`, cópia de `deploy/systemd/` (6.2) | Nada roda e nenhum ping chega; o Healthchecks alerta pelo atraso |
| `backup.sh` | Encadeia as etapas, apaga os temporários e envia os pings | `/opt/vocab/deploy/backup.sh` e `/opt/vocab/backup.env` | Sai com erro e envia `/fail` |
| `pg_dump -Fc` e `pg_restore --list` | Geram o dump no formato *custom* do Postgres (compactado) dentro do container `db`; o `--list` confere que o arquivo é legível antes de seguir | `POSTGRES_USER` e `POSTGRES_DB` do `/opt/vocab/.env` | Dump vazio ou ilegível: `/fail`, nada é enviado |
| `age` | Criptografa o dump com a chave **pública**. Só a chave **privada** descriptografa: nem a VPS nem a Cloudflare conseguem ler o conteúdo | Pública em `/opt/vocab/backup/age-recipients.txt`; privada só no gerenciador de senhas | Chave pública ausente ou inválida: `/fail`. Perder a privada torna **todos** os backups irrecuperáveis |
| `rclone` | Cliente de armazenamento em nuvem; envia o arquivo ao R2 pela API compatível com S3. Instalado pelo `.deb` oficial (6.1) | `/home/deploy/.config/rclone/rclone.conf` (remote `r2`) | Credencial, endpoint ou rede: `/fail` |
| Cloudflare R2 | Armazenamento de objetos fora da VPS (compatível com S3, sem cobrança por download). Bucket privado `vocab-backups`, acessado por um token restrito a ele | Painel da Cloudflare: bucket, lifecycle e token *Object Read & Write* | — |
| Lifecycle do bucket | Apaga sozinho `daily/` após 14 dias e `monthly/` após 186. O script nunca apaga, então um bug nele não destrói backups antigos | Painel: bucket → *Settings* → *Object lifecycle rules* | Sem as regras, os backups só se acumulam (custo, não perda) |
| Healthchecks.io | Monitor do tipo *dead man's switch*: espera um ping de sucesso por dia e manda e-mail se receber `/fail` **ou** se nenhum ping chegar no prazo (1 dia + 2 h). Cobre também timer parado e VPS fora do ar | Check `vocab-backup` no painel; URL em `HC_PING_URL` | O script ignora falha no próprio ping; a ausência dele já gera o alerta |
| `restore-test.sh` | Prova que o backup restaura: descriptografa num Postgres descartável na sua máquina e imprime as contagens | Sua máquina (Docker e `age`), 6.4 | — |

**Pings do Healthchecks:** o `backup.sh` envia `/start` logo antes do `pg_dump` e a URL sem sufixo depois do último upload. Um `trap` no `EXIT` envia `/fail` se o script terminar com erro em qualquer etapa, e o Healthchecks alerta na hora. Se o script falhar antes de ler o `backup.env`, nenhum ping sai e o alerta vem pelo atraso. O alerta por atraso também dispara se o sucesso não chegar até 1 dia + 2 h após o último sucesso, ou até 2 h após um `/start`. Falha no envio do ping não derruba o backup (`|| true`).

### 6.1 Setup (uma vez)

**Chave `age` (na sua máquina):**

```bash
age-keygen -o vocab-backup-key.txt   # imprime a chave pública (age1...)
```

Guarde o conteúdo de `vocab-backup-key.txt` (a chave privada, `AGE-SECRET-KEY-...`) no gerenciador de senhas e apague o arquivo. Sem ela, nenhum backup pode ser restaurado. Ela **nunca** vai para o VPS.

**Cloudflare R2 (painel):**

1. Crie o bucket `vocab-backups` (acesso privado, sem domínio público).
2. Em *Settings → Object lifecycle rules*, crie duas regras: prefixo `daily/` → excluir objetos após 14 dias; prefixo `monthly/` → excluir após 186 dias.
3. Em *Manage API tokens*, crie um token **Object Read & Write** restrito ao bucket `vocab-backups`. Anote o *Access Key ID*, o *Secret Access Key* e o *Account ID* (endpoint `https://<account_id>.r2.cloudflarestorage.com`).

**Healthchecks.io:** crie o check `vocab-backup` com período de 1 dia e tolerância de 2 h, e a notificação por e-mail. Anote a URL de ping (`https://hc-ping.com/<uuid>`).

**VPS (como `root`):**

Nos comandos e no `rclone.conf` abaixo, troque os valores entre `<...>` pelos reais antes de colar.

O `rclone` vem do `.deb` oficial: o pacote do apt do Ubuntu (1.60.1) faz o upload para o R2 falhar com `501 NotImplemented`. Para atualizar, repita o download e o `apt-get install`.

```bash
apt-get install -y age
curl -fsSL -o /tmp/rclone.deb https://downloads.rclone.org/rclone-current-linux-amd64.deb
apt-get install -y /tmp/rclone.deb && rm /tmp/rclone.deb
rclone version | head -1

# Diretório do backup e chave pública (a linha "Public key: age1..." do age-keygen)
sudo -u deploy mkdir -p -m 700 /opt/vocab/backup/tmp
echo '<age1...>' | sudo -u deploy tee /opt/vocab/backup/age-recipients.txt

# Credencial do R2 para o rclone
sudo -u deploy mkdir -p -m 700 /home/deploy/.config/rclone
sudo -u deploy sh -c 'umask 077; cat > /home/deploy/.config/rclone/rclone.conf'
```

Conteúdo do `rclone.conf` (cole e finalize com Ctrl+D). Use o *Access Key ID* (32 caracteres) e o *Secret Access Key* (64), não o *Token value*:

```ini
[r2]
type = s3
provider = Cloudflare
access_key_id = <Access Key ID>
secret_access_key = <Secret Access Key>
region = auto
endpoint = https://<account_id>.r2.cloudflarestorage.com
acl = private
# O token é restrito ao bucket e não pode checar/criar buckets
no_check_bucket = true
```

Confira o acesso: `sudo -u deploy -H rclone lsd r2:vocab-backups; echo $?` (sem erro, lista vazia, `0`).

Crie `/opt/vocab/backup.env` a partir do [`backup.env.example`](backup.env.example), preenchendo `HC_PING_URL`:

```bash
sudo -u deploy sh -c 'umask 077; cp /opt/vocab/deploy/backup.env.example /opt/vocab/backup.env'
sudo -u deploy nano /opt/vocab/backup.env
```

### 6.2 Units do systemd

As units vêm do repositório (`/opt/vocab/deploy/systemd/`), mas o `deploy` não tem permissão para instalá-las. Como `root`:

```bash
install -m 644 /opt/vocab/deploy/systemd/vocab-backup.service /opt/vocab/deploy/systemd/vocab-backup.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now vocab-backup.timer
systemctl list-timers vocab-backup.timer   # próxima execução
```

Repita o `install` e o `daemon-reload` sempre que um deploy alterar os arquivos de `deploy/systemd/`. Mudanças no `backup.sh` valem no próximo deploy, sem reinstalar nada.

Registre o timer no guia da VPS (estado da máquina: unit, horário, destino do backup).

### 6.3 Execução manual e logs

```bash
systemctl start vocab-backup.service       # roda agora e espera terminar
journalctl -u vocab-backup.service -n 50   # saída da última execução
sudo -u deploy -H rclone ls r2:vocab-backups
```

**Testar o alerta** (o backup falha antes do upload e envia `/fail`; o Healthchecks deve mandar o e-mail):

```bash
sudo -u deploy sh -c 'umask 077; sed "s|^AGE_RECIPIENTS_FILE=.*|AGE_RECIPIENTS_FILE=/nao/existe|" /opt/vocab/backup.env > /tmp/backup-fail.env'
sudo -u deploy -H BACKUP_ENV_FILE=/tmp/backup-fail.env /opt/vocab/deploy/backup.sh; echo "saída: $?"
rm /tmp/backup-fail.env
```

Depois, rode um backup normal (`systemctl start vocab-backup.service`) para o check voltar ao verde.

### 6.4 Restore de teste (na sua máquina)

Faça no setup e sempre que o procedimento de backup mudar. Requer Docker e `age` locais.

1. Baixe um backup pelo painel do R2 (bucket `vocab-backups` → `daily/` → *Download*).
2. Grave a chave privada temporariamente: `(umask 077; cat > /tmp/vocab-backup-key.txt)` e cole o conteúdo do gerenciador de senhas.
3. Rode:

   ```bash
   deploy/restore-test.sh ~/Downloads/AAAA-MM-DD.dump.age /tmp/vocab-backup-key.txt
   rm /tmp/vocab-backup-key.txt
   ```

O script descriptografa, restaura num `postgres:18.7-alpine` descartável (sem porta publicada, removido ao final) e imprime as contagens de `users`, `terms` e `occurrences` e a revisão do Alembic. Confira se batem com a produção (`dc exec db psql -U vocab vocab -c 'select count(*) from terms'`).

### 6.5 Restore em produção

Sobrescreve o banco de produção com o backup escolhido. Tudo o que foi gravado depois dele se perde.

1. No VPS, pare quem escreve no banco: `dc stop api` (o `web` passa a responder `502` em `/api/*`).
2. Na sua máquina, com a chave em `/tmp/vocab-backup-key.txt` (passo 2 da 6.4), descriptografe localmente e envie o dump pelo SSH direto para o `pg_restore`. Assim nem a chave nem o dump em claro chegam ao disco do VPS:

   ```bash
   age -d -i /tmp/vocab-backup-key.txt ~/Downloads/AAAA-MM-DD.dump.age \
     | ssh root@<ip da VPS> 'docker exec -i vocab-db-1 pg_restore --clean --if-exists --single-transaction -U vocab -d vocab'
   rm /tmp/vocab-backup-key.txt
   ```

   `--single-transaction`: se algo falhar, nada é alterado.
3. No VPS: `dc up -d` (o `migrate` roda de novo e aplica as migrações que o backup ainda não tinha; depois sobe a `api`). Confira `curl -s http://127.0.0.1:9001/api/v1/health` e a lista de termos.

Se o volume foi perdido (`vocab_db_data` vazio), suba só o banco (`dc up -d db`) e siga os passos 2 e 3. O usuário e o banco são recriados pela primeira inicialização do container, e o `--clean --if-exists` não encontra nada para apagar.

### 6.6 Problemas comuns

| Sintoma | Causa | Solução |
|---|---|---|
| `rclone`: `Failed to copy: NotImplemented` (`status code: 501`), às vezes seguido de `Attempt 2/3 succeeded` | `rclone` antigo (1.60.1, do apt do Ubuntu): depois do upload, faz uma operação que o R2 não suporta | Instalar o `.deb` oficial (6.1) |
| `rclone`: `lookup <account_id>.r2.cloudflarestorage.com: no such host` | Marcador `<account_id>` colado literalmente no `rclone.conf` | Regravar o `rclone.conf` com os valores reais (6.1) |
| `rclone`: `Credential access key has length 53, should be 32` | *Token value* colado no lugar do *Access Key ID* | Usar o *Access Key ID* (32 caracteres) e o *Secret Access Key* (64). Eles só aparecem na criação do token: se não foram anotados, recrie o token |
| `rclone`: `AccessDenied` (403) | Token sem escrita ou restrito a outro bucket | Recriar o token: *Object Read & Write*, só no bucket `vocab-backups` |
| `age` não consegue ler o arquivo de recipients | `age-recipients.txt` com o marcador `age1...` ou chave incompleta | Regravar com a linha `age1...` completa (~62 caracteres). Para recuperar a pública a partir da privada, na sua máquina: `age-keygen -y` |
| `restore-test.sh`: `no identity matched any of the recipients` | A chave privada usada não é o par da pública que está na VPS | Rodar `age-keygen -y` com a privada e comparar com `/opt/vocab/backup/age-recipients.txt` |
| `docker compose`: `stat .: permission denied` numa execução manual | Versão antiga do `backup.sh` (sem `cd /`) rodada a partir de `/root`, que o `deploy` não acessa | Atualizar pelo deploy ou rodar a partir de `/` |
| Check do Healthchecks não recebe pings | `HC_PING_URL` vazia ou errada no `backup.env` | Colar a *Ping URL* do check, sem `/start` nem `/fail` no fim |

## 7. Gemini (enriquecimento por IA)

O serviço `worker` consome a fila de termos (colunas em `terms`, [ADR 0014](../docs/adr/0014-postgres-queue-and-worker-service.md)) e chama a API do Gemini ([ADR 0015](../docs/adr/0015-llm-provider-gemini.md)). Desde a E5, a `api` também recebe a chave: a avaliação das frases da prática é feita na requisição (seção 10).

### 7.1 Conta e chave (uma vez)

1. No [Google AI Studio](https://aistudio.google.com/), ative o faturamento do projeto (pré-pagamento de US$ 5; o saldo precisa ficar acima de zero). Plano pago: os dados não são usados para treino.
2. Na aba de gasto, defina um limite mensal de gasto. É a proteção externa; os limites do app (por conta e global, seção 3, "Contas e limites de IA") são a interna.
3. Crie uma chave de API restrita à Generative Language API.

### 7.2 Segredo e variáveis na VPS

```bash
# Cole a chave e tecle Enter (o printf grava sem quebra de linha)
sudo -u deploy sh -c 'umask 077; IFS= read -r k && printf %s "$k" > /opt/vocab/deploy/secrets/gemini_api_key'
chmod 444 /opt/vocab/deploy/secrets/gemini_api_key
```

O modo `444` segue o mesmo motivo do `postgres_password` (seção 1.3).

Acrescente ao `/opt/vocab/.env`:

```dotenv
LLM_MODEL=gemini-3.5-flash-lite
LLM_INPUT_USD_PER_MTOK=0.30
LLM_OUTPUT_USD_PER_MTOK=2.50
LLM_TIMEOUT_SECONDS=60
LLM_TEMPERATURE=0.4
LLM_THINKING_LEVEL=minimal
WORKER_POLL_SECONDS=5
ENRICHMENT_RETRY_BASE_SECONDS=2
```

> **Não** coloque `GEMINI_API_KEY` no `.env`, nem vazia: variável de ambiente tem precedência sobre `/run/secrets`, e `GEMINI_API_KEY=` vira "sem chave". Todos os termos terminariam `failed`.

### 7.3 Trocar de modelo ou de preço

Os preços em `LLM_*_USD_PER_MTOK` alimentam o custo gravado em `provider_call_logs` e os limites de gasto; mantenha-os iguais à tabela de preços do modelo em `LLM_MODEL` (saída inclui os tokens de raciocínio). Depois de editar o `.env`:

```bash
dc up -d worker api    # recria os containers com o novo .env (a api avalia as frases da prática)
```

### 7.4 Pausar e conferir

- **Pausar:** `set-account-limit <email> 0` (uma conta) ou `set-global-limit 0` (todas); os termos ficam na fila e voltam quando o limite subir. Parar o processo: `dc stop worker`; retomar: `dc start worker`.
- **Estado:** `dc ps worker` (`healthy` = heartbeat com menos de 60 s) e `dc logs -f --tail=100 worker`.
- **Gasto:** `list-accounts` (por conta e total do mês) ou `provider_call_logs`:

```bash
dc exec db psql -U vocab vocab -c "select date(created_at), count(*), sum(estimated_cost_usd) from provider_call_logs group by 1 order by 1 desc limit 7"
```

- **Tradução das frases de contexto:** a fila esvazia sozinha (`ready`); `failed` volta no dia seguinte, por até 3 dias. Um `translation_queue_paused` nos logs do `worker` indica erro de configuração do Gemini (seção 7.2): a fila para por 10 minutos e tenta de novo.

```bash
# Fila de tradução por estado e código do último erro
dc exec db psql -U vocab vocab -c "select status, last_error_code, count(*) from occurrence_translations group by 1, 2 order by 1, 2"
# Chamadas, falhas e custo das traduções por dia
dc exec db psql -U vocab vocab -c "select date(created_at), count(*), count(*) filter (where not success), sum(estimated_cost_usd) from provider_call_logs where operation like 'translate%' group by 1 order by 1 desc limit 7"
```

## 8. Reprocessamento do backlog (E3)

Na E3, cada frase de exemplo da IA passou a indicar o sentido que usa (prompt `enrich_term.v2`), e o verso do cartão destaca esse sentido. Os termos enriquecidos antes disso (`enrich_term.v1`) são reprocessados **uma vez** pelo comando `reenrich-legacy` (RF-019 do [FRD](../docs/spaced-repetition/frd-spaced-repetition.md)), rodado depois do deploy da E3. Os cartões continuam revisáveis durante o reprocessamento.

- Entram só termos `ready`, com o enriquecimento em v1 e **sem edições manuais** (`edited_by_user = false`); os editados ficam como estão.
- O comando só põe os termos no fim da fila (`status = pending`); o `worker` processa com as regras da E2 (limite diário de custo, lema, fusão, troca das frases da IA).
- É idempotente: repetir não reenfileira termos já na fila nem os já em v2. Rodar de novo também cobre algum termo que o worker antigo tenha processado em v1 durante o deploy.

```bash
dc run --rm api python -m app.cli reenrich-legacy --dry-run   # quantidade e custo estimado, sem alterar nada
dc run --rm api python -m app.cli reenrich-legacy             # enfileira; imprime quantos
```

Com o limite padrão de US$ 0,20 por conta ao dia e ~US$ 0,0016 por termo, a fila anda cerca de 120 termos por dia (o `set-account-limit` muda o ritmo); o que sobra continua no dia seguinte. Acompanhe o gasto e o worker como na seção 7.4. Para conferir o que falta reprocessar (zero ao fim):

```bash
dc exec db psql -U vocab vocab -c "select count(*) from terms t join term_enrichments e on e.term_id = t.id where t.status = 'ready' and e.prompt_version = 'enrich_term.v1' and not e.edited_by_user"
```

### 8.1 Reprocessamento por idioma (prompt novo)

Quando o prompt de um idioma muda de versão (ex.: `enrich_term.v4` com as traduções revistas e as formas por nível de fala do coreano, FRD da F-21 §12), `--language` enfileira **só os termos daquele idioma** cujo enriquecimento não está na versão atual. Valem as mesmas regras de cima: só `ready`, sem edições manuais, idempotente, limite diário respeitado. Termos de outros idiomas não entram, nem os do idioma já na versão atual.

```bash
dc run --rm api python -m app.cli reenrich-legacy --language ko --dry-run   # quantidade e custo estimado
dc run --rm api python -m app.cli reenrich-legacy --language ko             # enfileira; imprime quantos
```

Os termos com edição manual ficam de fora; quem quiser atualizá-los usa o botão Reprocessar no detalhe do termo, que pede confirmação. Para conferir o que falta (zero ao fim):

```bash
dc exec db psql -U vocab vocab -c "select e.prompt_version, count(*) from terms t join term_enrichments e on e.term_id = t.id where t.language = 'ko' and t.status = 'ready' group by 1"
```

## 9. Áudio (E4)

O `worker` gera o áudio dos termos e das frases com o Google Cloud Text-to-Speech, voz `en-US-Chirp3-HD-Achird` ([ADR 0017](../docs/adr/0017-tts-google-cloud-chirp3.md)), e grava os MP3 no volume `vocab_audio_data`. A `api` serve cada arquivo em `GET /api/v1/audio/{id}`, com a sessão do dono ([ADR 0018](../docs/adr/0018-audio-storage-vps-volume.md)). A fila é a tabela `audio_clips`: com a fila de enriquecimento vazia, no máximo a cada `WORKER_POLL_SECONDS`, o worker compara os textos com áudio com os clips existentes, enfileira os que faltam e apaga os sem uso. O enriquecimento sempre vem antes do áudio.

### 9.1 Credencial (uma vez)

O Cloud TTS não aceita chave de API, só service account. A conta `vocab-tts` já existe no projeto `gen-lang-client-0005564064` (o mesmo do Gemini) e não precisa de papel IAM: basta a API **Cloud Text-to-Speech** ativada no projeto. Para uma credencial nova: Console do Google Cloud → IAM → Contas de serviço → `vocab-tts` → Chaves → Adicionar chave → JSON.

### 9.2 Segredo e variáveis na VPS

**Antes do merge da E4, as duas coisas.** Sem o arquivo do segredo, o `docker compose up` falha e o deploy fica vermelho. Sem as variáveis, o deploy passa, mas a fila de áudio fica parada.

Copie o JSON da sua máquina com `scp`. Colar no terminal falha fácil: o arquivo fica incompleto ou com outro conteúdo.

```bash
# Na sua máquina
scp ~/.config/vocab/gcp-tts.json root@<ip da VPS>:/opt/vocab/deploy/secrets/gcp_tts_credentials
```

```bash
# Na VPS, como root
chown deploy:deploy /opt/vocab/deploy/secrets/gcp_tts_credentials
chmod 444 /opt/vocab/deploy/secrets/gcp_tts_credentials
wc -c /opt/vocab/deploy/secrets/gcp_tts_credentials   # cerca de 2.400 bytes
python3 -m json.tool /opt/vocab/deploy/secrets/gcp_tts_credentials > /dev/null && echo "JSON ok"
```

O modo `444` segue o mesmo motivo do `postgres_password` (seção 1.3).

Acrescente ao `/opt/vocab/.env`:

```dotenv
GCP_TTS_CREDENTIALS_FILE=/run/secrets/gcp_tts_credentials
AUDIO_STORAGE_DIR=/data/audio
TTS_VOICE_EN=en-US-Chirp3-HD-Achird
TTS_VOICE_KO=ko-KR-Chirp3-HD-Achernar
TTS_USD_PER_MCHAR=30
TTS_FREE_CHARS_PER_MONTH=900000
TTS_STOP_AT_FREE_TIER=true
```

Os demais `TTS_*` têm padrão no código (`.env.example`). Sem o `AUDIO_STORAGE_DIR`, worker e `api` gravariam os arquivos dentro do container, fora do volume, e a `api` não acharia os áudios do worker.

Depois de mudar o segredo ou o `.env` com o app no ar: `dc up -d --force-recreate worker api` (a `api` também sintetiza, seção 10). Confira com `dc logs --tail=20 worker | grep -E "audio_generated|gcp_tts|error"`: o esperado são linhas `audio_generated` com custo zero.

Com problema na credencial, o worker sobe e o enriquecimento segue; só a fila de áudio pausa (10 min por vez), sem gastar tentativas:

| Log do worker | Causa | Correção |
|---|---|---|
| `gcp_tts_credentials_missing` na partida, `credentials_missing` nas chamadas | `GCP_TTS_CREDENTIALS_FILE` ausente ou vazio no `.env` | Acrescentar as variáveis acima e recriar `worker` e `api` |
| `credentials_invalid` (`Expecting value: line 1 column 1`) | O arquivo do segredo não é o JSON da service account | Copiar de novo com `scp` e recriar `worker` e `api` |
| `http_403`/`http_401` em `provider_call_logs` | API Cloud Text-to-Speech desativada no projeto ou chave revogada | Ativar a API ou gerar uma chave nova (seção 9.1) |

### 9.3 Custo e acompanhamento

- **Custo real:** o Chirp 3 HD tem franquia de 1M de caracteres por mês por conta de faturamento. Dentro dela, cada chamada é gravada com custo zero; acima, a US$ 30/1M. O custo do áudio entra nos mesmos limites do enriquecimento.
- **Trava mensal:** com `TTS_STOP_AT_FREE_TIER=true`, o worker não começa nenhuma geração depois de 900 mil caracteres no mês (de Brasília); os textos ficam "gerando" até o mês seguinte. A folga cobre a diferença entre o mês do Google e o de Brasília e outro uso de Chirp 3 HD na mesma conta.
- **Backlog na entrada da E4:** todos os textos dos termos enriquecidos entram na fila no primeiro ciclo do worker novo (cerca de 3.000 textos, ~1 h, custo zero).

```bash
# Fila de áudio por estado (ready ao fim; failed = 3 falhas, ver o detalhe do termo)
dc exec db psql -U vocab vocab -c "select status, count(*) from audio_clips group by 1"
# Caracteres sintetizados no mês de Brasília (a trava compara com TTS_FREE_CHARS_PER_MONTH)
dc exec db psql -U vocab vocab -c "select coalesce(sum(input_characters), 0) from provider_call_logs where operation = 'synthesize_speech' and success and created_at >= date_trunc('month', now() at time zone 'America/Sao_Paulo') at time zone 'America/Sao_Paulo'"
# Erros recentes do TTS
dc exec db psql -U vocab vocab -c "select created_at, error_code, error_message from provider_call_logs where operation = 'synthesize_speech' and not success order by created_at desc limit 10"
```

Confira a cobrança no console do Google (Faturamento → Relatórios, SKU `F977-2280-6F1B`, Chirp 3 HD): deve ficar em zero. Um alerta de orçamento no console é uma segunda proteção opcional.

### 9.4 Volume perdido ou corrompido

O volume `vocab_audio_data` fica fora do backup. Os MP3 podem ser regerados a partir dos textos, dentro da franquia; as gravações da prática, em `recordings/`, **não** (seção 10). Um MP3 ausente pedido pelo app responde 404 e o clip volta sozinho para a fila; uma gravação ausente só responde 404.

Para regerar todos os MP3 **sem apagar as gravações** (não use `docker volume rm`, que levaria as gravações junto):

```bash
dc stop worker api
dc run --rm --no-deps api sh -c 'find /data/audio -mindepth 1 -maxdepth 1 ! -name recordings -exec rm -rf {} +'
dc exec db psql -U vocab vocab -c "delete from audio_clips"   # a reconciliação recria todos
dc up -d
```

Volume perdido de vez (VPS nova, disco corrompido): `dc exec db psql -U vocab vocab -c "delete from audio_clips"` e `dc up -d` regeram os MP3; as gravações se perdem, e as tentativas continuam apontando para elas (o botão de ouvir responde 404; regravar resolve).

Até o worker terminar, os botões ficam em "Áudio sendo gerado". Se o volume de texto passar da trava do mês, o restante fica para o mês seguinte.

### 9.5 Trocar de voz

`TTS_VOICE_EN` e `TTS_VOICE_KO` (F-21) são configuração do operador (sem opção na interface); o código do idioma vem do nome da voz. Mudar a voz de um idioma e recriar o worker (`dc up -d worker api`) faz a reconciliação apagar os áudios da voz antiga **daquele idioma** e gerar de novo (~176 caracteres por termo, dentro da trava mensal). `TTS_VOICE_KO=` vazio deixa o coreano sem áudio ("falhou", sem "Gerar de novo"); o inglês segue. Manter os áudios antigos durante a troca é a ideia [I-06](../docs/ideas.md#i-06--troca-da-voz-do-áudio).

**Deploy da F-21:** antes do merge, troque no `/opt/vocab/.env` o `TTS_VOICE` por `TTS_VOICE_EN` (ou apague a linha: o padrão é a mesma voz) e remova `TTS_LANGUAGE_CODE`, que não é mais lida. `TTS_VOICE_KO` só é necessária para outra voz que não a Achernar.

### 9.6 Pausar

- **Só o áudio:** `TTS_STOP_AT_FREE_TIER=true` com `TTS_FREE_CHARS_PER_MONTH=0` no `.env` e `dc up -d worker api`.
- **Áudio e enriquecimento:** `set-account-limit <email> 0` ou `set-global-limit 0` (seção 7.4), ou `dc stop worker`.

## 10. Prática (E5)

A tela "Praticar" sorteia termos, o usuário escreve uma frase e a `api` a avalia **na própria requisição**, com o usuário esperando ([FRD](../docs/sentence-production/frd-sentence-production.md), [blueprint](../docs/sentence-production/blueprint-sentence-production.md)). Na mesma requisição, a `api` sintetiza o áudio da versão sugerida; se não conseguir, o clip fica na fila e o worker o gera ([ADR 0014](../docs/adr/0014-postgres-queue-and-worker-service.md), [0017](../docs/adr/0017-tts-google-cloud-chirp3.md)). O usuário pode gravar a própria leitura; a `api` guarda o arquivo no volume `vocab_audio_data` ([ADR 0018](../docs/adr/0018-audio-storage-vps-volume.md)).

### 10.1 Segredos e variáveis

Nada novo para criar: a `api` passa a montar os segredos que já existem (`gemini_api_key`, `gcp_tts_credentials`) e o volume com escrita, pelo `compose.prod.yaml`. O `.env` é o mesmo do worker; confira que tem as variáveis das seções 7.2 e 9.2 (em especial `GCP_TTS_CREDENTIALS_FILE` e `AUDIO_STORAGE_DIR=/data/audio`).

As variáveis da prática têm padrão no código; acrescente ao `.env` só para mudar algum valor (e recrie a `api`):

```dotenv
PRACTICE_LLM_TIMEOUT_SECONDS=15      # por chamada; no máximo 2 chamadas por envio
PRACTICE_LLM_THINKING_LEVEL=minimal  # low se a avaliação inventar correções
PRACTICE_RETRY_DELAY_SECONDS=1
PRACTICE_TTS_TIMEOUT_SECONDS=8
PRACTICE_RECORDING_MAX_BYTES=2000000
```

Escada de exercícios (F-08), também com padrão no código: `EXERCISE_TIER2_DAYS=7` e `EXERCISE_TIER3_DAYS=14` (estabilidade que abre os degraus 2 e 3; `0 < TIER2 < TIER3`, senão a API e o worker não sobem). Recrie `api` e `worker` ao mudar.

### 10.2 Gravações

- Ficam em `/data/audio/recordings/{user_id}/{recording_id}.{m4a|webm|ogg}`, no formato em que o navegador gravou (MP4/AAC no iPhone, WebM/Opus no Chrome), até 30 s (~240 KB).
- Uma por tentativa: regravar apaga a anterior; excluir a rodada apaga as gravações dela.
- **Fora do backup por decisão (RN-013):** perder o volume perde as gravações. Para incluí-las no futuro, basta o `backup.sh` copiar o diretório `recordings/` (ADR 0018).
- Sem limpeza automática; a estimativa é de ~500 MB/ano.

```bash
# Tentativas com gravação e espaço ocupado
dc exec db psql -U vocab vocab -c "select count(*) from practice_attempts where recording_id is not null"
dc exec api du -sh /data/audio/recordings
```

### 10.3 Custo e acompanhamento

Cada envio faz uma ou duas chamadas ao Gemini (`evaluate_sentence` e, se a resposta vier inválida, `evaluate_sentence_repair`), cerca de US$ 0,001 a 0,002, nos mesmos limites do enriquecimento: praticar muito pode atrasar o enriquecimento do dia. O áudio da versão sugerida entra como `synthesize_speech`, dentro da franquia.

```bash
# Avaliações por dia: chamadas, falhas e custo
dc exec db psql -U vocab vocab -c "select date(created_at), count(*), count(*) filter (where not success), sum(estimated_cost_usd) from provider_call_logs where operation like 'evaluate_sentence%' group by 1 order by 1 desc limit 7"
# Latência e desfecho das avaliações e do áudio sugerido (sem texto do usuário nos logs)
dc logs --tail=200 api | grep -E "practice_evaluated|practice_evaluation_failed|practice_suggestion_audio"
```

### 10.4 Problemas comuns

| Sintoma | Causa | Correção |
|---|---|---|
| Toda frase responde "Não foi possível avaliar agora" e `provider_call_logs` mostra `missing_api_key` em `evaluate_sentence` | A `api` não recebeu a chave do Gemini (segredo ausente ou `GEMINI_API_KEY` no `.env`, seção 7.2) | Corrigir o segredo ou o `.env` e `dc up -d --force-recreate api` |
| A versão sugerida demora a ficar pronta em todo envio ("Áudio sendo gerado") | A síntese na `api` falha e o worker assume na vez dele | Ver `dc logs api \| grep practice_suggestion_audio` e a tabela da seção 9.2 |
| Versão sugerida "Áudio sendo gerado" por muito tempo, com o clip em `generating` | A `api` caiu no meio de uma síntese; só a partida do worker devolve o clip para a fila | `dc restart worker` |
| "Não foi possível salvar a gravação" | Volume sem escrita para a `api` ou disco cheio | `dc exec api touch /data/audio/.w && dc exec api rm /data/audio/.w`; `df -h` |

## 11. Lembretes (F-25)

Notificações por Web Push, enviadas pelo `worker` numa tarefa própria, fora das filas de IA ([ADR 0021](../docs/adr/0021-scheduled-reminders-web-push.md)). Precisam de um par de chaves VAPID: a privada só no `worker` (arquivo de secret), a pública na `api` e no `worker` (`.env`). Não há custo nem cadastro no serviço de push.

### 11.1 Gerar e instalar as chaves (uma vez)

**Antes do primeiro deploy com os lembretes:** sem o arquivo do secret, o `docker compose up` falha.

Na sua máquina, na raiz do repositório:

```bash
mkdir -p ~/.config/vocab
(cd backend && uv run python -m app.cli generate-vapid-keys --out ~/.config/vocab/vapid-prod)
```

O comando grava a privada no arquivo (não sobrescreve um existente) e imprime `VAPID_PUBLIC_KEY=...`. Guarde a pública e uma cópia da privada no gerenciador de senhas. Não reutilize o par de desenvolvimento.

Copie o arquivo para `/opt/vocab/deploy/secrets/vapid_private_key` e, na VPS, como root:

```bash
chown deploy:deploy /opt/vocab/deploy/secrets/vapid_private_key
chmod 444 /opt/vocab/deploy/secrets/vapid_private_key    # motivo na seção 1.3
```

Acrescente ao `/opt/vocab/.env`:

```dotenv
VAPID_PUBLIC_KEY=<a chave pública impressa>
PUSH_TIMEOUT_SECONDS=10
```

**Não** ponha `VAPID_PRIVATE_KEY` no `.env`, nem vazia: a variável tem precedência sobre o arquivo de secret.

### 11.2 Conferir

```bash
dc up -d worker api    # só se o .env mudou depois do deploy
dc logs worker | grep -E 'reminders_started|vapid_keys'
```

Esperado: `reminders_started`. `vapid_keys_missing` indica chave ausente; `vapid_keys_mismatch`, privada e pública de pares diferentes. Nos dois casos, nada é enviado e o resto do worker segue. Sem `VAPID_PUBLIC_KEY`, o app esconde os lembretes.

Para enviar um aviso de teste na hora, sem esperar o horário:

```bash
dc run --rm --no-deps worker python -m app.cli send-test-push <email>   # --delay muda a espera de 20 s
```

O comando mostra a situação da conta (fuso e hora atual nele, ligado, horário, estudou hoje, avisos do dia, aparelhos) e envia a todos os aparelhos dela. Feche o app antes do envio: em foco, o aviso não aparece. Não grava nada nem conta como o lembrete do dia. `accepted (201)` quer dizer que o serviço de push aceitou; se nada aparecer no celular, ver 11.6. Só o `worker` tem a chave privada, por isso não funciona com `api`.

Os horários valem no fuso da conta ([ADR 0022](../docs/adr/0022-account-time-zone.md)). Para consultar o fuso (vazio quer dizer Brasília):

```bash
dc exec db psql -U vocab vocab -c "select email, time_zone, time_zone_changed_at from users"
```

### 11.3 Trocar o par

Só em caso de vazamento ou perda da chave: a troca invalida o registro de todos os aparelhos. Gere o par novo (11.1, com outro nome de arquivo), substitua o arquivo do secret e a `VAPID_PUBLIC_KEY` e recrie os containers:

```bash
dc up -d --force-recreate api worker
```

Cada aparelho se registra de novo, sem outra pergunta, na próxima vez que o app for aberto; até lá, não recebe avisos.

### 11.4 Pausar

Acrescente `VAPID_PRIVATE_KEY=` (vazia) ao `/opt/vocab/.env` e rode `dc up -d worker`: a variável vazia passa na frente do arquivo, o `worker` registra `vapid_keys_missing` e não envia. As telas continuam iguais. Para retomar, apague a linha e rode `dc up -d worker`. Os horários que passaram na pausa não são enviados depois.

### 11.5 Consultas

```bash
# Avisos decididos por dia e tipo (kind vazio: decidido não avisar)
dc exec db psql -U vocab vocab -c "select day, kind, count(*) from reminder_slots group by 1, 2 order by 1 desc, 2 limit 30"
# Aparelhos registrados por conta, sem o endereço de envio
dc exec db psql -U vocab vocab -c "select u.email, count(*) from push_devices d join sessions s on s.id = d.session_id join users u on u.id = s.user_id group by 1 order by 1"
# Desfecho dos envios
dc logs worker | grep -E '"reminder_'
```

Uma linha em `reminder_slots` quer dizer que o aviso foi reservado, não que chegou ao celular: o desfecho do envio está nos logs. Nunca copie o `endpoint` de `push_devices` para fora do banco.

### 11.6 Problemas comuns

| Sintoma | Causa | Correção |
|---|---|---|
| `docker compose up` falha citando `vapid_private_key` | Arquivo do secret ausente | 11.1 |
| `vapid_keys_missing` | Arquivo vazio, `VAPID_PUBLIC_KEY` ausente ou `VAPID_PRIVATE_KEY=` no `.env` | 11.1; `dc up -d --force-recreate worker api` |
| `vapid_keys_mismatch` | Privada e pública de pares diferentes | Restaurar o par guardado no gerenciador de senhas ou trocar o par (11.3) |
| `reminder_rejected` com `status_code` 401 ou 403 | O serviço de push recusou a assinatura (par trocado, relógio errado) | Se o par mudou, abrir o app no aparelho; conferir o relógio da VPS (`timedatectl`) |
| `reminder_sent`, mas nada no celular | Aviso com o app em foco, economia de bateria, sem rede ou notificações desligadas no Android | Conferir Configurações do Android › Apps › Nexo › Notificações e a situação em Configurações do app |
| `reminder_device_gone` | Permissão removida ou app desinstalado: o registro foi apagado | Abrir o app e ativar de novo |
| `reminder_uncertain` | Sem resposta do serviço de push; o aviso não é repetido, para não duplicar | Nenhuma |
| Conta sem aviso nenhum | Lembretes desligados, já estudou no dia, silêncio após o 7º dia sem estudo ou nenhum aparelho registrado (sair da conta apaga o registro) | `send-test-push` (11.2) mostra a situação da conta; consultas em 11.5 |

## 12. Monitoramento (F-27)

Erros, tempos e logs do app, da `api` e do `worker` vão ao Sentry ([ADR 0025](../docs/adr/0025-monitoring-sentry.md)). Sem DSN, nada é enviado.

### 12.1 Criar os projetos (uma vez)

1. Criar a organização em [sentry.io](https://sentry.io) com a região de dados na **União Europeia** (não dá para trocar depois).
2. Criar dois projetos: `nexo-api` (FastAPI, usado pela `api` e pelo `worker`) e `nexo-web` (React, o app).
3. Em cada projeto, em **Settings → Security & Privacy**, ativar *Prevent Storing of IP Addresses*.
4. Criar um *organization auth token* para o envio dos source maps.
5. Criar um monitor de disponibilidade para `https://nexo.gbs-software.com.br/api/v1/health` e conferir que os alertas chegam ao seu e-mail.

### 12.2 Variáveis

Na VPS, em `/opt/vocab/.env`:

```dotenv
SENTRY_DSN=<DSN do projeto FastAPI>
```

Depois, `dc up -d --force-recreate api worker` (seção [3](#3-deploy)). O `SENTRY_RELEASE` vem do `compose.prod.yaml`.

No GitHub, em **Settings → Secrets and variables → Actions**, no nível do **repositório** (o job que constrói as imagens não usa o Environment `production`):

| Nome | Tipo | Valor |
|---|---|---|
| `SENTRY_DSN_WEB` | variável | DSN do projeto React (vai no JavaScript; não é segredo) |
| `SENTRY_ORG` | variável | slug da organização |
| `SENTRY_PROJECT` | variável | slug do projeto React |
| `SENTRY_AUTH_TOKEN` | secret | token do passo 4 |

Os valores do app entram no build: valem a partir do próximo deploy por push (um rollback por `workflow_dispatch` usa a imagem já publicada). Sem o token, o build funciona e não envia source maps. Uma falha no envio não derruba o build: confira o passo `build-push-action` do `vocab-web` se as pilhas aparecerem minificadas.

### 12.3 Ler um erro

- **Issues:** agrupa os erros. A tag `service` separa `api` e `worker`; o app fica no projeto React. A mensagem das exceções não é enviada: use o tipo, a pilha e os logs do mesmo rastro (*trace*).
- **`request_failed`** (app): requisição que estourou o tempo, falhou na rede ou respondeu 5xx. Ver as tags `kind`, `method` e `route` e, no contexto `request_failure`, `waited_ms` (quanto esperou), `since_visible_ms` (tempo desde que o app voltou à tela; baixo indica conexão morta no segundo plano) e `connection`. No máximo um evento por grupo por minuto em cada aparelho; sem internet, nada é relatado.
- **`server_error_response`** (API): resposta 5xx sem exceção não tratada.
- **Conta:** o usuário é só o id interno; para saber quem é, consultar a tabela `users`.

### 12.4 Desligar

- `api` e `worker`: esvaziar `SENTRY_DSN` no `.env` e `dc up -d --force-recreate api worker`.
- App: apagar a variável `SENTRY_DSN_WEB` e refazer o último deploy por push (**Re-run all jobs**).

## 13. Contas e convites (F-22)

O cadastro é só por convite, com senha ou com a conta do Google ([FRD](../docs/accounts/frd-accounts.md), [ADR 0023](../docs/adr/0023-invite-signup-google-identity.md)). Os comandos usam o `dc` da seção [3](#3-deploy). Limites de gasto, suspensão e reativação: [Contas e limites de IA](#contas-e-limites-de-ia).

### 13.1 Convidar e cancelar

```bash
dc run --rm api python -m app.cli create-invite --note "Ana, inglês"            # 7 dias, 1 conta
dc run --rm api python -m app.cli create-invite --days 30 --accounts 5 --note "turma"
dc run --rm api python -m app.cli list-invites                                   # id, anotação, prazo, situação, usos e e-mails
dc run --rm api python -m app.cli cancel-invite <id>
```

O link aparece **só na criação**: o banco guarda apenas o hash. Se ele se perder ou for para a conversa errada, cancele e crie outro. Quem tiver o link entra. Cancelar não afeta as contas já criadas; para elas, use `suspend-account`.

### 13.2 Console do Google (uma vez)

1. Em `console.cloud.google.com`, projeto **Nexo Login** (separado do Gemini e do áudio; sem faturamento).
2. **Google Auth Platform:** nome Nexo, público **External**, em **Testing**, sem usuários de teste. **Data Access:** só `openid` e `.../auth/userinfo.email`.
3. **Clients**, tipo **Web application**, um por ambiente, sem "Authorized JavaScript origins":

   | Cliente | Authorized redirect URI |
   |---|---|
   | Nexo produção | `https://nexo.gbs-software.com.br/api/v1/auth/google/callback` |
   | Nexo desenvolvimento | `http://localhost:5173/api/v1/auth/google/callback` |

4. Guarde o client ID e o secret no gerenciador de senhas na criação: o secret só aparece ali. Mudanças levam de 5 minutos a algumas horas para valer.

O Google apaga um cliente sem uso por 6 meses, avisando por e-mail 30 dias antes. Afeta sobretudo o de desenvolvimento.

### 13.3 Secret e variáveis na VPS

Antes do primeiro deploy com o login do Google, como root:

```bash
read -rs SECRET && printf %s "$SECRET" > /opt/vocab/deploy/secrets/google_client_secret && unset SECRET
chown deploy:deploy /opt/vocab/deploy/secrets/google_client_secret
chmod 444 /opt/vocab/deploy/secrets/google_client_secret    # motivo na seção 1.3
```

Em `/opt/vocab/.env`: `GOOGLE_CLIENT_ID=<client ID de produção>`, `GOOGLE_TIMEOUT_SECONDS=10` e `SIGNUP_RATE_LIMIT=20/minute` (tentativas por minuto e por IP nas rotas de convite e cadastro).

> **Não** coloque `GOOGLE_CLIENT_SECRET` no `.env`, nem vazio: a variável tem precedência sobre o arquivo.

Sem uma das duas credenciais, o botão não aparece, o resto funciona e a `api` registra `google_login_disabled` ao iniciar. Falhas do login ficam no log `google_login_failed`, só com o motivo.

### 13.4 Trocar o secret

No console, no cliente de produção, crie um secret novo, repita o primeiro bloco da 13.3 e rode `dc up -d --force-recreate api`. Teste o login e só então apague o secret antigo no console.

### 13.5 Desligar o botão do Google

Esvazie `GOOGLE_CLIENT_ID` no `.env` e rode `dc up -d --force-recreate api`. Mantenha o arquivo do secret: sem ele, o `docker compose up` falha. Quem só tem o Google como acesso fica sem entrar enquanto o botão estiver desligado.

## 14. Captura em português (F-24)

A busca é feita pela `api` na própria requisição, com a chave do Gemini que ela já recebe ([ADR 0015](../docs/adr/0015-llm-provider-gemini.md)). Não há segredo nem cadastro novo.

As variáveis têm padrão no código; acrescente ao `.env` só para mudar algum valor (e recrie a `api`):

```dotenv
SUGGESTION_LLM_TIMEOUT_SECONDS=12    # por chamada; no máximo 2 chamadas por busca
SUGGESTION_LLM_THINKING_LEVEL=minimal # vazio: não envia
SUGGESTION_RETRY_DELAY_SECONDS=1
```

Buscas, chamadas, correções, erros do provedor, custo e tempo por dia, sem dado de estudo (o tempo é a soma das chamadas de cada busca, sem a espera entre elas; a data é a de UTC).

`failed_calls` conta só os erros do provedor. Uma resposta inválida da IA conta como chamada com sucesso: a primeira gera uma correção (`repairs`), e a busca que falha por isso aparece só nos logs, como `term_suggestion_failed` com `invalid_response`.

```bash
dc exec db psql -U vocab vocab -c "select day, count(*) as searches, sum(calls) as calls, sum(repairs) as repairs, sum(failed) as failed_calls, sum(cost) as cost_usd, round(avg(ms)) as avg_ms, max(ms) as max_ms from (select date(min(created_at)) as day, count(*) as calls, count(*) filter (where operation = 'suggest_term_repair') as repairs, count(*) filter (where not success) as failed, sum(estimated_cost_usd) as cost, sum(latency_ms) as ms from provider_call_logs where operation like 'suggest_term%' group by processing_id) s group by day order by day desc limit 7"
# Desfechos e falhas nos logs (sem o texto digitado)
dc logs --tail=200 api | grep -E "term_suggested|term_suggestion_failed"
```
