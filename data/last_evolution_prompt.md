Ты улучшаешь собственный код — голосовой PC-ассистент на Python.
Проект: assistant/core/orchestrator.py, assistant/tools/, assistant/learning/, config.yaml.
Задача: модернизировать, дополнить и развить ассистента по плану ниже.
Минимальные сфокусированные правки. Сохраняй существующие соглашения.
Не редактируй plan-файлы. Проверь синтаксис после правок.

## План развития (от AI-анализа)


## Журнал использования
Проанализируй журнал взаимодействий голосового PC-ассистента и внеси улучшения в код.
Проект: Python voice assistant (assistant/core/orchestrator.py, assistant/tools/, config.yaml).
Минимальные, сфокусированные правки. Сохраняй существующие соглашения.

## Неудачные диалоги
- Пользователь: Хочу, чтобы ты умел отправлять e-mail.
  Ошибка: llama-server process has terminated: exit status 0xc0000409: The system detected an overrun of a stack-based buffer in this application. This overrun could potentially allow a malicious user to gain control of this application.: CUDA error: the provided PTX was compiled with an unsupported toolchain. (status code: 500)
- Пользователь: да заебал ты меня слушать
  Ошибка: llama-server process has terminated: exit status 0xc0000409: The system detected an overrun of a stack-based buffer in this application. This overrun could potentially allow a malicious user to gain control of this application.: CUDA error: the provided PTX was compiled with an unsupported toolchain.
CUDA error (status code: 500)
- Пользователь: Нот.
  Ошибка: llama-server process has terminated: exit status 0xc0000409: The system detected an overrun of a stack-based buffer in this application. This overrun could potentially allow a malicious user to gain control of this application.: CUDA error: the provided PTX was compiled with an unsupported toolchain. (status code: 500)
- Пользователь: Стоп!
  Ошибка: name 'asyncio' is not defined

Внеси конкретные изменения в код. Не редактируй plan-файлы. Добавляй новые возможности, а не только исправляй баги. Проверь синтаксис после правок.

Внеси конкретные изменения в код: новые инструменты, исправления, улучшения UX.