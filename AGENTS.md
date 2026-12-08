# Diretrizes de Desenvolvimento — Discord Music Bot

Este arquivo define a arquitetura, o estilo de código e o fluxo de trabalho deste repositório. Siga estas diretrizes em todas as sessões e alterações.

## 1. Idioma e Comunicação

- Comunique-se com o usuário em **português (PT-BR)**, de forma direta e objetiva.
- Escreva docstrings, comentários de código, mensagens de erro, títulos/descrições de issues e PRs em **português**.
- Em caso de ambiguidade ou decisão arquitetural relevante, pergunte antes de assumir.

## 2. Fluxo de Trabalho (Git & GitHub)

- **Planejamento antes da execução**: para tarefas não triviais ou issues, apresente primeiro o plano de ação resumido e aguarde aprovação.
- **Branch por issue**: crie uma branch dedicada (`issue-XX/descricao-curta`) a partir da branch de integração ativa (`refactor/base`, ou `main` quando não houver branch de integração aberta). **Não altere a `main` diretamente.**
- **Aprovação obrigatória antes de commitar**:
  - Após implementar e validar as alterações, adicione-as ao *stage* (`git add`) **sem fazer commit**.
  - Apresente um resumo objetivo do que foi alterado, o resultado dos testes e uma sugestão de mensagem de commit.
  - **Nunca execute `git commit` sem aprovação explícita do usuário.**
- **Padrão de commits**: Conventional Commits conciso em **uma única linha** (ex.: `fix(ffmpeg): corrige timeout e melhora reconexao tls`, `feat(cogs): adiciona comando previous`).
- **Fechamento após aprovação do commit**:
  1. Executar `git commit` e `git push -u origin <branch>`.
  2. Abrir Pull Request direcionado à branch base ativa (`refactor/base` ou `main`), referenciando a issue (`Closes #XX`).
  3. Mesclar o PR (`gh pr merge <num> --merge`).
  4. Conferir o status da issue e fechá-la explicitamente (`gh issue close <XX>`) caso o merge não seja na branch padrão.
  5. Atualizar a branch base local (`git checkout <base>` + `git pull`) e remover a branch da feature local (`git branch -d`) e remotamente (`git push origin --delete`).

## 3. Estilo de Código

- **Minimalismo e legibilidade**: escreva o mínimo de código necessário para resolver bem o problema, evitando verbosidade, abstrações artificiais e *boilerplate* desnecessário.
- **Espaçamento interno**: separe sempre blocos lógicos distintos dentro da mesma função/método com **linhas em branco**.
- **Comentários cirúrgicos**: comente apenas o *porquê* de decisões não óbvias; não adicione comentários óbvios descrevendo linha a linha.
- **Imports limpos**: não deixe imports não utilizados, código morto ou variáveis globais desnecessárias.

## 4. Arquitetura e Regras de Negócio

### Estrutura de pastas
- `cogs/music/` — comandos de reprodução e controle da fila (1 arquivo por comando; helpers internos com prefixo `_`, como `_player.py`, são ignorados pelo carregador em `main.py`).
- `cogs/voice/` — conexão, desconexão e saída por inatividade (`join.py`, `exit.py`, `exit_when_inactive.py`).
- `cogs/general/` — ajuda e logs gerais (`help.py`, `channel_log.py`).
- `core/` — estado de fila (`queue.py`: `TrackQueue`) e sessão por servidor (`session.py`: `GuildSession`, `GuildManager`, `guild_manager`).
- `providers/` — extração de metadados por plataforma (`YouTubeProvider`, `SpotifyProvider`, `DeezerProvider`) registrados em `providers/__init__.py` (`PROVIDERS`, `PROVIDER_BY_NAME`) como fonte única de verdade (nome, cor, ícone e detecção de URL).
- `resolvers/` — resolução de stream de áudio sob demanda (`YTDLPResolver`).
- `models/` — entidades de domínio (`Song`).
- `config/` e `utils/` — configurações (`settings.py`, `ffmpeg.py`, `ydl.py`, `colors.py`) e utilitários pontuais (`connect_channel.py`, `send_embed.py`).

### Invariantes de comportamento
- **Isolamento por servidor**: todo estado de fila, faixa atual, canal de voz e mensagem ativa pertence à `GuildSession` do servidor (nunca use estado global compartilhado entre guilds).
- **Canal de texto ativo**: embeds de *"Tocando agora"* e fim de fila devem sempre ser enviados no **canal de texto onde o último comando foi executado** (`guild_manager.get(guild_id, text_channel)`).
- **Preservação de fila ao desconectar**: desconexões manuais (`-exit`) ou quedas preservam a `GuildSession` e a fila em memória (devolvendo a música interrompida para o topo de `upcoming`) para retomada automática ao reconectar (`-join`).
- **Descarte de sessão**: a sessão e a fila do servidor são descartadas (`guild_manager.remove(guild_id)`) **apenas** quando o bot sai sozinho por inatividade em `cogs/voice/exit_when_inactive.py`.
- **Comandos dedicados + universal**: manter os comandos por plataforma (`-youtube`, `-spotify`, `-deezer`) além do roteador universal `-play`.
- **Dependências de voz**: manter `discord.py[voice]` e preservar restrições de compatibilidade (como `davey>=0.1.6,<0.2` enquanto o `discord.py 2.7.x` não suportar `davey 0.2+`).

## 5. Ambiente e Validação (Docker)

- As dependências Python do projeto vivem no ambiente Docker (`python:3.12-slim` + `ffmpeg` + `libopus0`); o host não precisa ter `discord.py` ou demais pacotes instalados.
- Valide código e imports dentro do container (`docker compose run --rm ...` ou `docker exec discord-music-bot ...`).
- Quando alterar `Dockerfile`, `docker-compose.yml`, `requirements.txt` ou comportamento de runtime, reconstrua com `docker compose up -d --build` e verifique `docker compose ps` e `docker compose logs`.
