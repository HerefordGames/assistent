# assistent

Голосовой PC-ассистент на Python с локальной LLM (llama-server), инструментами и анализом журнала взаимодействий.

## Возможности

- **Оркестратор** (`assistant/core/orchestrator.py`) — обработка голосовых/текстовых команд
- **Email** — инструмент `send_email` через SMTP
- **Устойчивость к сбоям LLM** — перезапуск llama-server на CPU при CUDA/PTX ошибках
- **Локальные команды** — «Стоп», распознавание раздражения без вызова LLM
- **Журнал обучения** — анализ неудачных диалогов (`assistant/learning/`)

## Быстрый старт

```bash
pip install -r requirements.txt
python main.py --text "Стоп!"
python main.py --analyze-journal
python main.py   # интерактивный режим (stdin)
```

## Настройка почты

```bash
export ASSISTANT_EMAIL_USER="you@gmail.com"
export ASSISTANT_EMAIL_PASSWORD="app-password"
```

Параметры SMTP — в `config.yaml` → секция `email`.

## Исправления по журналу ошибок

| Проблема | Решение |
|----------|---------|
| `name 'asyncio' is not defined` на «Стоп!» | Команда обрабатывается локально; `import asyncio` в orchestrator |
| CUDA/PTX crash llama-server | Retry + CPU fallback в `LLMClient` |
| Запрос отправки email | Инструмент `EmailTool` + intent-распознавание |
