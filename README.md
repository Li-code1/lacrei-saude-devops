# Lacrei Saúde — Desafio Técnico DevOps

API Django mínima (endpoint `/health`) com **pipeline de CI/CD seguro**, **container enxuto e sem root**, documentação de **deploy, rollback e segurança**, e um esqueleto de **Terraform** com monitoramento e alertas (diferencial).

> Código é cuidado. 💙 Como todos os dados da Lacrei Saúde são sensíveis, a segurança foi tratada como pilar em cada etapa.

## Sumário
1. [O que há neste repositório](#o-que-há-neste-repositório) · 2. [Como rodar](#como-rodar) · 3. [CI/CD](#cicd-github-actions)
4. [Checklist de segurança](#checklist-de-segurança) · 5. [Observabilidade](#observabilidade) · 6. [Como faria o deploy](#como-faria-o-deploy-aws)
7. [Rollback](#rollback) · 8. [Terraform](#terraform-bônus) · 9. [Erros, decisões e melhorias](#erros-encontrados-decisões-técnicas-e-melhorias-futuras)
10. [Uso de IA e Refatoração](#uso-de-ia-e-refatoração)

## O que há neste repositório
```
├── apps/health/            # endpoint /health + testes
├── config/                 # settings (tudo via variáveis de ambiente), urls, wsgi/asgi
├── Dockerfile              # multi-stage, usuário não-root, HEALTHCHECK, logs em stdout
├── .dockerignore · .gitignore · .env.example
├── docker-compose.yml      # execução local endurecida (read-only, sem capabilities)
├── pyproject.toml · poetry.lock
├── .github/workflows/      # ci.yml (lint, testes, auditoria, build + smoke test, deploy opcional) e rollback.yml
├── .github/dependabot.yml  # atualizações semanais (pip, GitHub Actions, Docker)
└── infra/terraform/        # ECR, CloudWatch, SNS e role OIDC com menor privilégio (bônus)
```

**Aplicação:** `GET /health` → `{"status": "ok", "version": "<sha do commit>"}`. A versão vem do build da imagem e permite confirmar **qual versão está no ar** após um deploy ou rollback. Outros métodos retornam `405`; rotas inexistentes retornam `404` em JSON.

## Como rodar
Pré-requisitos: Python 3.12+ (referência 3.13), Poetry e/ou Docker.

### Local
```bash
cp .env.example .env     # edite os placeholders (NUNCA versione o .env)
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"   # cole em DJANGO_SECRET_KEY
poetry install
poetry run python manage.py runserver
curl localhost:8000/health
```
Testes, cobertura e lint:
```bash
poetry run coverage run manage.py test && poetry run coverage report
poetry run ruff check . && poetry run ruff format --check .
```

### Docker
```bash
cp .env.example .env     # defina DJANGO_SECRET_KEY
docker compose up --build
curl localhost:8000/health
```
> **GitHub Codespaces:** a aplicação só aceita hosts listados em `DJANGO_ALLOWED_HOSTS`. Para abrir pelo endereço do Codespaces, use
> `DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,.app.github.dev` no `.env` e abra a porta 8000 na aba *Portas*.

Sem Compose:
```bash
docker build --build-arg APP_VERSION=local -t lacrei-devops .
docker run --rm -p 8000:8000 --env-file .env lacrei-devops
```

## CI/CD (GitHub Actions)

```mermaid
flowchart LR
    A[push / pull request] --> B[Lint<br/>Ruff]
    A --> C[Testes + cobertura<br/>mín. 80%]
    A --> D[Auditoria de dependências<br/>pip-audit · informativo]
    B --> E
    C --> E[Build da imagem<br/>+ smoke test do container]
    E -->|somente push| F[Publica no GHCR<br/>tag = SHA do commit]
    F -.->|DEPLOY_ENABLED=true| G[Deploy staging<br/>push em main]
    F -.->|DEPLOY_ENABLED=true| H[Deploy produção<br/>tag v* + aprovação manual]
    H -.->|falhou?| R[Workflow Rollback<br/>reimplanta SHA anterior]
```

| Etapa | O que faz |
|---|---|
| **Lint** | `ruff check` e `ruff format --check` |
| **Testes** | `manage.py check` + `coverage run manage.py test`, com cobertura mínima de 80% (`pyproject.toml`) |
| **Auditoria** | `pip-audit` somente nas dependências de produção exportadas do lockfile (informativa: não bloqueia hotfixes) |
| **Build** | Constrói a imagem, **sobe o container no próprio runner** e valida `/health` com a versão do commit **e** que o processo não roda como root; mostra os logs do container |
| **Publicação** | Em `push`, envia ao GHCR com tag imutável = SHA do commit (nunca em pull requests) |
| **Deploy (opcional)** | `staging` ao dar push em `main`; `production` ao criar tag `v*`, com *required reviewers* no environment. Autentica na AWS via **OIDC** (sem chaves de longa duração). Só roda com `DEPLOY_ENABLED=true`; os comandos são modelos comentados |

Logs do pipeline: aba **Actions** do GitHub (cada step e o `docker logs` do container de teste).
Boas práticas: `permissions` mínimas no topo, `concurrency` para cancelar execuções obsoletas, Dependabot semanal.

### Evidência: pipeline verde
Execução real no GitHub Actions: o Dependabot abriu um pull request (atualização do `gunicorn`) e o pipeline validou Lint, Testes + cobertura, Auditoria e Build da imagem Docker (com smoke test do container). Os jobs de deploy aparecem como pulados porque o deploy é opcional e só roda com `DEPLOY_ENABLED=true`.

![Pipeline do GitHub Actions verde](docs/img/github-actions-pipeline-pr.png)

## Checklist de segurança
| Item | Status | Como |
|---|---|---|
| Nenhum segredo no Git | ✅ | `.env` no `.gitignore` e `.dockerignore`; só `.env.example` com placeholders; `*.tfvars`/state do Terraform ignorados |
| Segredo obrigatório | ✅ | `DJANGO_SECRET_KEY` ausente → a aplicação **não inicia** fora de debug/testes |
| GitHub Secrets | ✅ | `DJANGO_SECRET_KEY` lido de `secrets.*` no workflow (com valor descartável só de CI como fallback); `GITHUB_TOKEN` para o GHCR; variáveis não sensíveis em `vars.*` |
| AWS Secrets Manager (estratégia) | 📝 | Ver abaixo |
| CORS | 📝 | Ver abaixo |
| HTTPS/TLS | 📝 | Ver abaixo |
| IAM / menor privilégio | ✅/📝 | Role OIDC no Terraform (ver abaixo) |
| Container | ✅ | Imagem `slim` multi-stage, usuário **não-root** (uid 1000), sem Poetry/compiladores na imagem final, `HEALTHCHECK`; no Compose: filesystem somente leitura, `cap_drop: ALL`, `no-new-privileges` |
| Dependências | ✅ | `poetry.lock` (build reproduzível), `pip-audit` no CI, Dependabot |
| Cabeçalhos HTTP | ✅ | `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, COOP; HSTS em produção |
| Logs sem dados pessoais | ✅ | Nenhum corpo de requisição, token ou dado pessoal é registrado (LGPD) |
| Imagens imutáveis e escaneadas | 📝 | Tag = SHA; ECR com `IMMUTABLE` e `scan_on_push` (Terraform) |

**Legenda:** ✅ aplicado neste repositório · 📝 descrito/arquitetado (o deploy real é opcional).

### Gerenciamento de secrets
- **CI:** GitHub Secrets (`DJANGO_SECRET_KEY`), nunca impressos em logs; o workflow usa `env` do step em vez de interpolar secrets em scripts.
- **AWS (estratégia):** valores sensíveis ficam no **AWS Secrets Manager** (ou SSM Parameter Store `SecureString`), criptografados com KMS. No ECS, a *task definition* referencia o secret em `secrets[].valueFrom` (ARN) e o ECS injeta como variável de ambiente no container; o segredo **não** entra na imagem nem no repositório. A **execution role** da task recebe apenas `secretsmanager:GetSecretValue` nos ARNs necessários. Rotação periódica e auditoria via CloudTrail.

### CORS
Esta API só expõe `/health` e não tem navegador como cliente, então **não habilita CORS** (o padrão do navegador — bloquear outras origens — é o mais seguro). Se uma API com frontend for criada, a estratégia é usar `django-cors-headers` com **lista explícita** de origens por ambiente (`CORS_ALLOWED_ORIGINS`), sem `CORS_ALLOW_ALL_ORIGINS`, restrita às rotas `/api/` e sem credenciais, a menos que necessário.

### HTTPS/TLS
Em produção o tráfego passa por um **Application Load Balancer** com certificado do **ACM**: listener 80 redireciona para 443; listener 443 com política TLS moderna (`ELBSecurityPolicy-TLS13-1-2-2021-06`, TLS ≥ 1.2). O TLS termina no ALB e o container recebe HTTP apenas dentro da VPC; o Django confia em `X-Forwarded-Proto` (`DJANGO_BEHIND_PROXY=True`), aplica HSTS e pode redirecionar HTTP→HTTPS (`DJANGO_SECURE_SSL_REDIRECT=True`).

### IAM e menor privilégio
- **GitHub → AWS via OIDC**, sem chaves de acesso salvas: a role (`infra/terraform/main.tf`) só pode ser assumida por **este repositório**, nas branches `main` e em tags `v*`, e a política permite apenas **enviar imagens ao ECR deste projeto** (`GetAuthorizationToken` + push no repositório específico).
- **Roles separadas no ECS:** *execution role* (puxar imagem, escrever logs, ler os secrets listados) e *task role* (sem permissões, pois a app não acessa serviços AWS).
- **Rede:** tasks em subnets privadas; security group do serviço aceita tráfego somente do security group do ALB.
- **Contas/ambientes separados** para staging e produção e proteção de branch (`main`) com revisão obrigatória.

## Observabilidade
- **Aplicação:** logs de acesso e de erro do gunicorn em `stdout`/`stderr` (`--access-logfile -`, `--error-logfile -`) e logs do Django no console. Local: `docker compose logs -f web`.
- **AWS (proposto e codificado em Terraform):** driver `awslogs` do ECS envia os logs ao CloudWatch Logs (`/ecs/lacrei-saude-devops`); um *metric filter* conta linhas `ERROR` e um **alarme** notifica um tópico **SNS** (e-mail; Slack via AWS Chatbot) quando passam de 5 em 5 minutos.
- **Pipeline:** logs de cada step na aba Actions, incluindo `docker logs` do container de teste.
- **Verificação de versão:** `/health` informa o SHA em execução.

## Como faria o deploy (AWS)
Opcional no desafio e **não realizado** (evita custos). Fluxo proposto, em **ECS Fargate**:
1. **Infra (uma vez):** `terraform apply` cria ECR, log group, SNS/alarme e a role OIDC. Ainda a criar com o mesmo Terraform ou à mão: VPC com subnets privadas, ALB + certificado ACM, cluster/serviço ECS e secrets no Secrets Manager.
2. **Build:** o CI constrói e testa a imagem (tag = SHA).
3. **Publicação:** o job de deploy assume a role via OIDC, faz login no ECR e envia a imagem (ou usa pull-through do GHCR).
4. **Deploy:** registra uma nova *task definition* com a imagem do SHA e atualiza o serviço ECS com *rolling update* (mín. 100% saudável) e **deployment circuit breaker** com rollback automático.
5. **Verificação:** smoke test em `GET /health` conferindo o SHA esperado; falhou → rollback.
6. **Ambientes:** `staging` automático ao integrar em `main`; `production` com tag `v*` e **aprovação manual** (*required reviewers*).
7. **Limpeza (desafio):** usar o free tier e `terraform destroy` ao final.

## Rollback
Proposta em camadas:
1. **Automático:** o *circuit breaker* do ECS reverte o serviço para a última task definition estável se a nova versão não ficar saudável (health check do ALB e do container).
2. **Manual rápido (sem rebuild):** workflow **Rollback** (`Actions → Rollback → Run workflow`) recebe `environment` e `image_tag` (SHA do último deploy saudável), valida a tag, reimplanta a imagem **imutável** anterior e confere no `/health` se a versão no ar é a esperada.
3. **Revert no Git:** `git revert <sha> && git push` aciona o pipeline completo e republica o estado anterior (lint + testes protegem o revert).
4. **Blue/Green (evolução):** com CodeDeploy, a nova versão sobe ao lado da atual, é validada e só então recebe o tráfego; se falhar, o tráfego nunca sai da versão antiga.
5. **Infra:** mudanças de Terraform são revertidas com `git revert` + `terraform apply` (o state remoto com versionamento permite recuperar versões anteriores).
6. **Local/Docker:** `git checkout <tag-estável> && docker compose up --build`.

Pré-requisitos do rollback: **tags de imagem imutáveis**, retenção das últimas 20 imagens no ECR e `/health` que informa a versão.

## Terraform (bônus)
Em `infra/terraform/`: ECR (imutável, scan on push, lifecycle), CloudWatch Logs, métrica + alarme de erros, tópico SNS com e-mail e a role OIDC do GitHub com menor privilégio. **Não foi aplicado** (nenhum recurso foi criado na AWS); a sintaxe foi validada, mas rode `terraform fmt`, `validate` e `plan` antes de usar.
```bash
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars   # preencha (arquivo ignorado pelo Git)
terraform init && terraform plan
# terraform apply   →   e, ao final do desafio:   terraform destroy
```

## Erros encontrados, decisões técnicas e melhorias futuras

### Erros encontrados
| # | Problema | Causa | Correção |
|---|---|---|---|
| 1 | `pkill -f gunicorn` encerrou o próprio shell durante o teste local | O padrão casava com a linha de comando do shell que o executava | Encerrar pelo PID e verificar o processo antes |
| 2 | `pip-audit` reportava vulnerabilidades que não eram do projeto | Auditava o ambiente inteiro (incluindo o `pip` do venv) | Auditar só as dependências de produção exportadas do lockfile (`poetry export` + `pip-audit -r`) |
| 3 | Teto de versão em dependências 0.x (`^0.28`) | Em 0.x o `^` trava a minor | Faixas `>=` para ferramentas de dev; versões fixadas no `poetry.lock` |

### Decisões técnicas
- **Sem banco de dados:** a app é stateless, o que reduz a superfície de ataque e simplifica o rollback.
- **GHCR no CI e ECR na AWS:** o GHCR é gratuito e integrado ao GitHub; o ECR (Terraform) é o destino do deploy.
- **Tags imutáveis (SHA):** garantem rollback previsível e rastreabilidade (o `/health` mostra o SHA).
- **Smoke test do container no CI:** valida a imagem de verdade (sobe, responde, sem root), não só o código.
- **Auditoria informativa:** uma CVE nova não deve impedir um hotfix; o resultado fica visível e o Dependabot abre PRs.
- **OIDC em vez de chaves de acesso:** elimina credenciais de longa duração no GitHub.
- **Deploy não realizado:** é opcional; o foco foi pipeline, container, segurança e documentação.

### Melhorias futuras
1. Escaneamento da imagem (Trivy/ECR) bloqueando vulnerabilidades críticas e SBOM/assinatura (cosign).
2. Pin das GitHub Actions por *commit SHA* e proteção de branch com revisão obrigatória.
3. Deploy real em staging com Terraform completo (VPC, ALB, ECS) e state remoto (S3 + DynamoDB/lock).
4. Blue/Green com CodeDeploy e testes de carga/integração no pipeline.
5. Dashboards (CloudWatch/Grafana), alertas de latência e disponibilidade (5xx no ALB) e integração com Slack.
6. Análise estática de segurança (Bandit/CodeQL) e verificação de IaC (tfsec/Checkov).

## Uso de IA e Refatoração

**Onde a IA foi usada:** o Claude (Anthropic) foi usado para gerar a estrutura do projeto (app Django, Dockerfile, workflows do GitHub Actions, Terraform) e a primeira versão desta documentação. Nenhum segredo, token ou dado pessoal real foi enviado nos prompts.

**Falhas/limitações encontradas e como foram refatoradas:**
- *CI/CD:* a primeira ideia de auditoria de dependências (`pip-audit` no ambiente inteiro) gerava falsos alertas do próprio `pip`; refatorada para auditar só o lockfile de produção.
- *Segurança/Terraform:* a IA não pode validar o Terraform sem o binário; a sintaxe foi verificada por um parser HCL, mas `terraform validate`/`plan` **não** foram executados e a infraestrutura **não** foi aplicada.
- *Verificação:* testes, lint, cobertura e execução real do gunicorn foram rodados no ambiente de geração; o build da imagem Docker e os workflows foram validados depois no GitHub Actions (pipeline verde, como mostra a seção [Evidência](#evidência-pipeline-verde)).
- *Revisão humana:* decisões de segurança (secrets, TLS, IAM, rollback) foram revisadas por mim; o que depende de AWS real está marcado como proposta.

## Licença
Projeto de avaliação técnica — uso educacional.
