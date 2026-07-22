# Голосовой PC-ассистент

Ассистент для Windows с голосовым управлением и русской озвучкой всех действий.

## Возможности

- Голосовые команды через микрофон (toggle по горячей клавише)
- Русская озвучка всех действий (edge-tts)
- Распознавание речи на русском (faster-whisper)
- Управление файлами, приложениями, shell, клавиатурой и экраном
- **Полноценный AI-диалог** через DeepSeek / OpenAI / Ollama
- Поддержка DeepSeek API (рекомендуется), Ollama (локально) и OpenAI API
- Голосовое подтверждение опасных операций

## Установка

```powershell
cd c:\Users\Michael\Desktop\232
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

### Внешние зависимости

```powershell
winget install ffmpeg
winget install Ollama.Ollama
ollama pull qwen2.5:7b
```

Опционально для OCR экрана:

```powershell
winget install UB-Mannheim.TesseractOCR
```

## Настройка

Отредактируйте `.env`:

```
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=sk-...
DEEPSEEK_MODEL=deepseek-chat

# или локально без API:
LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen2.5:7b
```

Ключ DeepSeek: https://platform.deepseek.com/api_keys

И `config.yaml` — голос, hotkey, параметры записи.

## Запуск

```powershell
python main.py
```

По умолчанию hotkey: `Ctrl+Alt+Space`.

1. Нажмите hotkey — ассистент скажет «Слушаю»
2. Произнесите команду
3. Пауза ~1.5 сек завершит запись
4. Повторное нажатие hotkey во время записи — отмена

## Примеры команд

- «Открой блокнот»
- «Покажи файлы на рабочем столе»
- «Выполни команду ipconfig»
- «Что на экране?»
- «Найди погоду в Москве»

## Самообучение и саморазвитие

Ассистент ведёт журнал в SQLite (`data/learning.db`), запоминает факты и **сам модернизирует свой код** через Cursor SDK.

### Голосовые команды

| Команда | Действие |
|---------|----------|
| «Запомни это: …» | Сохранить факт в память |
| «Что ты запомнил?» | Озвучить сохранённые записи |
| «Улучши себя» / «Развивайся» | Запустить саморазвитие через Cursor |
| «Хочу чтобы ты…» / «Добавь функцию…» | Запрос сохраняется для будущей реализации |

Исправления («нет, не так», «исправь») и ошибки инструментов попадают в журнал.

### Автоматическое саморазвитие

Срабатывает автоматически, когда:
- накопилось **5** ошибок/исправлений
- **2+** запроса на новые возможности
- прошло **25** диалогов с последнего улучшения

Не чаще одного раза в **60 минут**. После улучшения перезапустите ассистента.

### Настройка Cursor

1. API-ключ: [Cursor Dashboard → Integrations](https://cursor.com/dashboard/integrations)

2. В `.env`:
```
CURSOR_API_KEY=cursor_...
```

3. В `config.yaml`:
```yaml
learning:
  enabled: true
  proactive_evolution: true
  auto_improve_threshold: 5
  auto_evolve_after_interactions: 25
  min_evolve_interval_minutes: 60
  cursor:
    enabled: true
    model: composer-2.5
```

### Как это работает

1. **Журнал** — диалоги, ошибки, исправления, запросы на функции → `data/learning.db`
2. **AI-анализ** — DeepSeek анализирует журнал и составляет план развития
3. **Cursor** — локальный агент вносит правки в код проекта (новые инструменты, исправления, UX)
4. **Память** — факты о пользователе подмешиваются в system prompt

Без `CURSOR_API_KEY` журнал и память работают; саморазвитие попросит настроить ключ.
