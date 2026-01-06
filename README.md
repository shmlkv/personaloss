# PersonalOS Coach

Персональный AI-коуч с памятью, MCP-инструментами и интерактивным чатом в Telegram.

## Что это?

Две системы в одной:
1. **Coach Daemon** — интерактивный чат в Telegram с доступом к твоим данным (задачи, активность, здоровье, заметки)
2. **Daily Review** — автоматический вечерний обзор дня (cron 22:00)

Обе системы используют Claude CLI с MCP-инструментами и персональный контекст (`context.md`).

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           PERSONALOS COACH                               │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌─────────┐ │
│  │ActivityWatch│ │  Garmin    │ │  Obsidian  │ │  TickTick  │ │Telegram │ │
│  │ Screentime │ │Health Data │ │Daily Notes │ │   Tasks    │ │  Input  │ │
│  └─────┬──────┘ └─────┬──────┘ └─────┬──────┘ └─────┬──────┘ └────┬────┘ │
│        │              │              │              │             │      │
│        └──────────────┴──────────────┴──────────────┴─────────────┘      │
│                                    │                                     │
│                                    ▼                                     │
│                         ┌──────────────────┐                            │
│                         │   Data Collection │                            │
│                         │   (Screenshots /   │                            │
│                         │    Browser Mode)   │                            │
│                         └─────────┬─────────┘                            │
│                                   │                                      │
│                    ┌──────────────┴──────────────┐                       │
│                    ▼                             ▼                       │
│          ┌─────────────────┐          ┌─────────────────┐               │
│          │  Step 1: Summary │          │ Step 2: Analysis │               │
│          │  (Факты дня)     │          │ (Deep Insights)  │               │
│          └────────┬────────┘          └────────┬────────┘               │
│                   │                            │                        │
│                   │                    ┌───────┴───────┐                │
│                   │                    ▼               ▼                │
│                   │           ┌─────────────┐  ┌─────────────┐          │
│                   │           │ context.md  │◄─│  Update     │          │
│                   │           │  (Memory)   │  │  Context    │          │
│                   │           └──────┬──────┘  └─────────────┘          │
│                   │                  │ (читает)                         │
│                   ▼                  ▼                                  │
│          ┌─────────────────┐  ┌─────────────────┐                       │
│          │ daily_summaries/│  │    insights/    │                       │
│          └────────┬────────┘  └────────┬────────┘                       │
│                   │                    │                                │
│                   └──────────┬─────────┘                                │
│                              ▼                                          │
│                ┌──────────────────────────┐                             │
│                │  Telegram + Obsidian     │                             │
│                │  (Результаты)            │                             │
│                └──────────────────────────┘                             │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

## Источники данных

| Источник | Что собираем | Как |
|----------|--------------|-----|
| **ActivityWatch** | Время по приложениям, AFK | REST API / Screenshots |
| **Garmin (Grafana)** | Шаги, пульс, сон, стресс, Body Battery | InfluxDB / Screenshots |
| **Obsidian** | Mood, productivity, sport, заметки | Файловая система |
| **TickTick** | Задачи: просроченные, на сегодня, ближайшие | REST API |
| **Telegram** | Субъективная оценка дня | Bot API (интерактивно) |

## Coach Daemon (интерактивный чат)

Запусти когда хочешь поболтать с коучем:

```bash
./coach-daemon.sh
```

```
┌─────────────────────────────────────────────────────────────────┐
│                     COACH DAEMON                                  │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  You: Какие задачи горят?                                        │
│                                                                   │
│  Coach: [вызывает get_overdue_tasks]                             │
│         У тебя 2 просроченные:                                   │
│         • Оплатить счёт (вчера)                                  │
│         • Позвонить врачу (3 дня)                                │
│                                                                   │
│  You: Чем я сегодня занимался?                                   │
│                                                                   │
│  Coach: [вызывает get_today_activity]                            │
│         3.2ч VS Code, 1.5ч Safari, 45м Telegram.                 │
│         Продуктивный день кодинга!                               │
│                                                                   │
│  You: Запиши: понял что надо больше гулять                       │
│                                                                   │
│  Coach: [вызывает append_to_today_note]                          │
│         Записал в сегодняшнюю заметку.                          │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

### MCP инструменты (20 штук)

| Категория | Инструменты |
|-----------|-------------|
| **Контекст** | `read_context`, `get_active_experiments` |
| **TickTick** | `get_tasks`, `get_overdue_tasks`, `get_completed_tasks`, `create_task` |
| **ActivityWatch** | `get_today_activity`, `get_activity_for_date` |
| **Grafana** | `get_health_metrics`, `get_sleep_data`, `start_grafana` |
| **Obsidian (чтение)** | `read_today_note`, `read_note`, `get_recent_notes` |
| **Obsidian (запись)** | `append_to_today_note`, `append_to_note`, `update_note_frontmatter`, `save_insight` |
| **Саммари** | `get_today_summary`, `get_summary`, `generate_daily_summary`, `save_daily_summary` |
| **Twitter** | `post_tweet`, `reply_to_tweet`, `get_my_tweets`, `delete_tweet` |

### Команды в Telegram

- `/start`, `/help` — справка
- `/clear` — очистить историю диалога
- `/status` — статус daemon

### Session Memory

Daemon помнит контекст диалога пока работает. При перезапуске — история сбрасывается, но `context.md` остаётся.

## Ежедневный флоу (22:00)

```
┌─────────────────────────────────────────────────────────────────┐
│                    DAILY FLOW @ 22:00                            │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────────┐                                               │
│  │ 📸 Screenshots│  ActivityWatch + Grafana                     │
│  └──────┬───────┘                                               │
│         │                                                        │
│         ▼                                                        │
│  ┌──────────────┐                                               │
│  │ 🤖 Summary   │  Факты дня (экраны, шаги, сон)               │
│  └──────┬───────┘                                               │
│         │                                                        │
│         ▼                                                        │
│  ┌──────────────┐                                               │
│  │ 📱 Telegram  │  "📊 Вот твой день: 2ч экранов, 5000 шагов"  │
│  └──────┬───────┘                                               │
│         │                                                        │
│         ▼                                                        │
│  ┌──────────────┐                                               │
│  │ 💬 Ask User  │  "Как ощущался день? Настроение?"            │
│  └──────┬───────┘                                               │
│         │                                                        │
│         ▼                                                        │
│  ┌──────────────┐     ┌─────────────────────────────────┐       │
│  │ ⏳ Wait 1hr  │────▶│ Ответ ИЛИ таймаут — неважно    │       │
│  └──────────────┘     └─────────────┬───────────────────┘       │
│                                     │                            │
│                                     ▼                            │
│                        ┌──────────────────┐                     │
│                        │ 🧠 Deep Analysis │ + context.md        │
│                        └────────┬─────────┘                     │
│                                 │                                │
│                                 ▼                                │
│                        ┌──────────────────┐                     │
│                        │ 📱 Insight →     │                     │
│                        │    Telegram +    │                     │
│                        │    Obsidian      │                     │
│                        └──────────────────┘                     │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### Step 1: Summary (Факты)

Объективные данные без интерпретации:
- Экранное время по приложениям
- Физические метрики (шаги, пульс, сон, Body Battery)
- Тренировки

### Step 2: User Feedback (опционально)

После просмотра данных — субъективная оценка:
- Настроение (1-10)
- Продуктивность
- Что ещё было важного

**Таймаут 1 час** — если не ответил, анализ продолжится без субъективных данных.

### Step 3: Deep Analysis (Инсайты)

Claude анализирует summary + историю за 7 дней + **персональный контекст**:
- **Паттерны** — что определило день
- **Корреляции** — связи между метриками
- **Инсайты** — неочевидные наблюдения
- **Эксперименты** — что попробовать

## Память между сессиями (Context)

Система помнит паттерны и эксперименты через `context.md`:

```
┌─────────────────────────────────────────────────────────────────┐
│                         MEMORY SYSTEM                            │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │                     context.md                           │    │
│  ├─────────────────────────────────────────────────────────┤    │
│  │  ## Обо мне                                              │    │
│  │  - Имя, локация, профессия                               │    │
│  │                                                          │    │
│  │  ## Базовые метрики (мои нормы)                         │    │
│  │  - RHR 54-56, Body Battery 70-85, SpO2 95%+             │    │
│  │                                                          │    │
│  │  ## Паттерны                                             │    │
│  │  - Что влияет на сон/продуктивность/настроение/SpO2     │    │
│  │                                                          │    │
│  │  ## Активные эксперименты                               │    │
│  │  - [SpO2] Проветривание + движение (День 1/3)           │    │
│  │                                                          │    │
│  │  ## История инсайтов (последние 10)                     │    │
│  │  - 2025-12-28: SpO2 коррелирует с малоподвижностью      │    │
│  │                                                          │    │
│  │  ## Что работает / не работает                          │    │
│  │  ## Открытые вопросы                                    │    │
│  └─────────────────────────────────────────────────────────┘    │
│                              │                                   │
│              ┌───────────────┼───────────────┐                  │
│              ▼               ▼               ▼                  │
│       ┌───────────┐   ┌───────────┐   ┌───────────┐            │
│       │  Читает   │   │ Сравнивает│   │ Обновляет │            │
│       │  перед    │   │  с нормой │   │   после   │            │
│       │ анализом  │   │           │   │  инсайта  │            │
│       └───────────┘   └───────────┘   └───────────┘            │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### Как это работает

1. **Перед анализом** — Claude читает `context.md` и знает:
   - Твои базовые метрики (норма RHR, сна, и т.д.)
   - Активные эксперименты и их статус
   - Известные паттерны

2. **Во время анализа** — Claude:
   - Сравнивает текущие данные с нормой
   - Обновляет статус экспериментов
   - Ищет подтверждение/опровержение гипотез

3. **После анализа** — `context.md` обновляется:
   - Новый инсайт добавляется в историю
   - Паттерны уточняются
   - Эксперименты получают новые данные

### Пример эволюции контекста

```
День 1: "Обнаружен низкий SpO2 (90%)"
       → Создан эксперимент: открытое окно ночью

День 2: "SpO2 всё ещё 90% при закрытом окне"
       → Паттерн: малоподвижность + закрытое помещение → низкий SpO2
       → Новый эксперимент: прогулки + проветривание

День 3+: "SpO2 вырос до 94% после прогулок"
        → Паттерн подтверждён → переносится в "Что работает"
```

## Установка

### Требования

- macOS
- Python 3.10+
- Claude Code CLI
- ActivityWatch (запущен на localhost:5600)
- Grafana + InfluxDB с Garmin данными
- Telegram Bot

### Шаги

```bash
# 1. Клонировать репозиторий
git clone https://github.com/yourusername/personalos.git
cd personalos

# 2. Установить зависимости
pip install -r requirements.txt
playwright install chromium

# 3. Настроить окружение
cp .env.example .env
# Отредактируйте .env — добавьте токены и пути

# 4. Создать Telegram бота через @BotFather
# 5. Получить chat_id (написать боту, потом getUpdates)

# 6. Проверить доступ к сервисам
curl http://localhost:5600/api/0/buckets/  # ActivityWatch
curl -u admin:password http://localhost:3000/api/health  # Grafana
```

## Использование

### Ежедневный анализ

```bash
# Screenshot mode (быстрый)
./scripts/coach.sh daily

# Browser mode (Claude сам навигирует)
./scripts/coach-browser.sh
```

### Недельный обзор

```bash
./scripts/coach.sh weekly
```

### Ручной запуск отдельных компонентов

```bash
# Только спросить в Telegram
python3 scripts/ask_telegram.py 2025-12-27

# Только скриншоты
python3 scripts/capture.py

# Только deep analysis
python3 scripts/analyze.py 2025-12-27

# Только TickTick задачи
python3 scripts/ticktick.py              # Сводка для Claude
python3 scripts/ticktick.py --projects   # Список проектов
python3 scripts/ticktick.py --json       # JSON формат
```

## Автоматизация (cron)

```bash
crontab -e
```

```cron
# Ежедневно в 22:00 (ждёт ответ 1 час, инсайт ~23:00)
0 22 * * * cd /path/to/personalos && ./scripts/coach.sh daily >> /tmp/coach.log 2>&1

# Еженедельно в воскресенье 10:00
0 10 * * 0 cd /path/to/personalos && ./scripts/coach.sh weekly >> /tmp/coach.log 2>&1
```

## Структура проекта

```
personalos/
├── coach-daemon.sh           # Запуск интерактивного чата
├── twitter-daemon.sh         # 🆕 Запуск Twitter auto-post daemon
├── scripts/
│   ├── coach.sh              # Daily review (cron 22:00)
│   ├── coach_daemon.py       # Telegram polling + Claude MCP
│   ├── twitter_daemon.py     # 🆕 Twitter auto-post (каждые 3ч)
│   ├── twitter.py            # 🆕 Twitter API v2 клиент
│   ├── mcp/
│   │   └── personalos_mcp.py # MCP сервер (20 инструментов)
│   ├── capture.py            # Скриншоты ActivityWatch + Grafana
│   ├── ticktick.py           # TickTick задачи
│   ├── analyze.py            # Deep analysis + context
│   ├── ask_telegram.py       # Интерактивные вопросы
│   └── context.py            # Функции работы с памятью
│
├── prompts/
│   ├── coach-system.md       # Системный промпт для daemon
│   ├── daily-review.md       # Промпт для summary
│   ├── deep-insights.md      # Промпт для анализа
│   └── weekly-review.md      # Промпт для недельного обзора
│
├── data/
│   ├── daily_summaries/      # Факты (Step 1)
│   ├── insights/             # Инсайты (Step 2)
│   ├── screenshots/          # Скриншоты дашбордов
│   ├── tweets_posted.json    # 🆕 История опубликованных твитов
│   └── pending_tweet.json    # 🆕 Последний твит (для удаления)
│
├── config/
│   └── config.yaml           # Конфигурация
│
├── context.md                # 🧠 ПАМЯТЬ — персональный контекст
├── .env                      # Секреты
└── README.md
```

## Telegram Flow

```
┌─────────────────────────────────────────────────────────────┐
│                    TELEGRAM @ 22:00                          │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  Bot: 📊 Daily Summary за 27.12                             │
│       • Экранное время: 2ч 35м (Safari, Telegram)           │
│       • Шаги: 730 / Body Battery: 24→83                     │
│       • Сон: 7ч 36м / RHR: 55                               │
│                                                              │
│  ─────────────────────────────────────────────────────────  │
│                                                              │
│  Bot: 💬 Твоя оценка за 27.12                               │
│       Данные выше — а как ощущался день?                    │
│       • Настроение (1-10)                                   │
│       • Продуктивность                                      │
│       • Что ещё было важного?                               │
│                                                              │
│  You: 7, норм, вечером бег                                  │
│                                                              │
│  Bot: Бег вечером — отличный reset! 💪                      │
│                                                              │
│  ─────────────────────────────────────────────────────────  │
│                                                              │
│  Bot: 🔍 Deep Insight                                        │
│       Паттерн: Восстановительный день...                    │
│       Инсайт: Стресс растёт от экранов...                   │
│       Эксперимент: Сравни SpO2 после прогулок...            │
│                                                              │
│  ─────────────────────────────────────────────────────────  │
│                                                              │
│  ⏳ Если нет ответа за 1 час — инсайт придёт всё равно      │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

## Примеры выходных данных

### Daily Summary

```markdown
**📊 День в цифрах**
- Экранное время: 2ч 35м (топ: Safari 1ч38м, Telegram 47м)
- Шаги: 730 / Body Battery: 24→83 / Сон: 7ч 36м
- Resting HR: 55, SpO2: 90%

**💡 Наблюдения**
- Хорошее восстановление за ночь
- Много времени в Safari — день ресёрча

**🎯 На сегодня**
- Body Battery высокий — хороший день для тренировки
```

### Deep Insight

```markdown
**🔍 Паттерн дня**
Восстановительный день с минимальной физической активностью,
но высокой цифровой нагрузкой.

**📈 Корреляции**
Мало данных — нужны субъективные метрики за несколько дней.

**⚡ Инсайт**
Стресс растёт не от движения, а от экранов —
пики 95 при 730 шагах. SpO2 90% — проверь сон.

**🎯 Эксперимент**
Замерь стресс после скроллинга vs прогулки без телефона.
```

## Конфигурация

### Конфигурация через .env

```bash
# .env (скопируйте из .env.example)
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id
GRAFANA_USER=admin
GRAFANA_PASSWORD=your_password
GRAFANA_DASHBOARD_URL=http://localhost:3000/d/your-dashboard/stats
ACTIVITYWATCH_HOSTNAME=your-hostname
OBSIDIAN_DAILY_DIR=~/Documents/Obsidian/Daily
```

## Диаграммы (Mermaid)

### Архитектура системы

```mermaid
flowchart TB
    subgraph Sources["📊 Data Sources"]
        AW[ActivityWatch<br/>Screentime]
        GR[Garmin/Grafana<br/>Health Metrics]
        OB[Obsidian<br/>Daily Notes]
        TG[Telegram<br/>User Input]
    end

    subgraph Collection["📸 Data Collection"]
        SC[Screenshot Mode<br/>capture.py]
        BR[Browser Mode<br/>Claude navigates]
    end

    subgraph Memory["🧠 Memory"]
        CTX[(context.md<br/>Паттерны, эксперименты,<br/>история)]
    end

    subgraph Analysis["🧠 Analysis"]
        S1[Step 1: Summary<br/>Факты дня]
        S2[Step 2: Deep Analysis<br/>Паттерны + Инсайты]
    end

    subgraph Output["📤 Output"]
        DS[(daily_summaries/)]
        IN[(insights/)]
        TGO[Telegram Bot]
        OBO[Obsidian Note]
    end

    AW --> SC
    GR --> SC
    AW --> BR
    GR --> BR
    OB --> S1
    TG --> OB

    SC --> S1
    BR --> S1

    S1 --> DS
    S1 --> S2
    DS --> S2
    CTX --> S2
    S2 --> CTX

    S2 --> IN
    S1 --> TGO
    S2 --> TGO
    S1 --> OBO
    S2 --> OBO
```

### Ежедневный флоу

```mermaid
sequenceDiagram
    participant U as User
    participant T as Telegram Bot
    participant C as Coach System
    participant CL as Claude
    participant O as Obsidian
    participant CTX as context.md

    Note over C: 22:00 — cron запуск
    C->>C: Capture screenshots
    C->>CL: Generate Summary
    CL-->>C: Daily Summary
    C->>T: 📊 "Вот твой день: 2ч экранов, 5000 шагов..."

    C->>T: 💬 "Как ощущался день?"

    alt User responds within 1 hour
        U->>T: "7, норм, вечером бег"
        T->>C: User feedback
        C->>O: Update frontmatter
        C->>T: "Бег вечером — отличный reset! 💪"
    else Timeout (1 hour)
        C->>T: "⏰ Таймаут — продолжаю"
    end

    C->>CTX: Load context (память)
    CTX-->>C: Паттерны, эксперименты, нормы
    C->>CL: Deep Analysis<br/>(summary + history + context + feedback)
    CL-->>C: Deep Insight
    C->>T: 🔍 Insight

    C->>CL: Update context with insight
    CL-->>C: Updated context
    C->>CTX: Save updated context

    C->>O: Append Summary + Insight
```

### Структура данных

```mermaid
erDiagram
    CONTEXT {
        about_me json
        baseline_metrics json
        patterns json
        active_experiments json
        insight_history json
        what_works json
        open_questions json
        last_updated date
    }

    DAILY_SUMMARY {
        date string PK
        screentime_hours float
        top_apps json
        steps int
        body_battery string
        sleep_hours float
        resting_hr int
        activities json
    }

    DEEP_INSIGHT {
        date string PK
        pattern string
        correlations string
        insight string
        experiment string
    }

    OBSIDIAN_NOTE {
        date string PK
        mood string
        productivity string
        sport string
        diary text
    }

    WEEKLY_INSIGHT {
        week_start string PK
        week_end string
        trends json
        recommendations json
    }

    DAILY_SUMMARY ||--|| DEEP_INSIGHT : "analyzed_by"
    OBSIDIAN_NOTE ||--|| DAILY_SUMMARY : "enriches"
    DAILY_SUMMARY }|--|| WEEKLY_INSIGHT : "aggregated_into"
    CONTEXT ||--o{ DEEP_INSIGHT : "informs_and_updated_by"
```

### State машина

```mermaid
stateDiagram-v2
    [*] --> CollectData

    CollectData --> GenerateSummary
    GenerateSummary --> SendSummary
    SendSummary --> AskFeedback

    AskFeedback --> WaitReply
    WaitReply --> UpdateObsidian: reply received
    WaitReply --> LoadContext: timeout 1hr
    UpdateObsidian --> LoadContext

    LoadContext --> DeepAnalysis
    DeepAnalysis --> SendInsight
    SendInsight --> UpdateContext
    UpdateContext --> SaveToObsidian
    SaveToObsidian --> [*]
```

## Twitter Auto-Post Daemon

Автономный Twitter-агент, который анализирует персональные данные и публикует деперсонализированные "мудрые" твиты каждые 3 часа.

```
┌─────────────────────────────────────────────────────────────────┐
│                  TWITTER AUTO-POST DAEMON                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────────────────────────────────────────────────┐       │
│  │                   DATA SOURCES                        │       │
│  ├──────────────────────────────────────────────────────┤       │
│  │  context.md    │ Паттерны, эксперименты, история     │       │
│  │  insights/     │ Недавние инсайты (7 дней)           │       │
│  │  activity      │ Сегодняшняя активность              │       │
│  │  notes         │ Obsidian заметки                    │       │
│  └──────────────────────────────────────────────────────┘       │
│                              │                                   │
│                              ▼                                   │
│  ┌──────────────────────────────────────────────────────┐       │
│  │                   CLAUDE ANALYSIS                     │       │
│  ├──────────────────────────────────────────────────────┤       │
│  │  1. Analyze patterns and insights                     │       │
│  │  2. Extract universal wisdom                          │       │
│  │  3. Depersonalize completely                          │       │
│  │  4. Decide: post or skip?                             │       │
│  └──────────────────────────────────────────────────────┘       │
│                              │                                   │
│                    ┌─────────┴─────────┐                        │
│                    ▼                   ▼                        │
│             [Worth posting]     [Skip cycle]                    │
│                    │                                            │
│                    ▼                                            │
│  ┌──────────────────────────────────────────────────────┐       │
│  │                   VALIDATION                          │       │
│  ├──────────────────────────────────────────────────────┤       │
│  │  ✗ Numbers/metrics (hours, %, counts)                 │       │
│  │  ✗ App names, services                                │       │
│  │  ✗ Dates, times, days of week                         │       │
│  │  ✗ Data source hints ("tracked", "measured")          │       │
│  │  ✓ Abstract observations only                         │       │
│  └──────────────────────────────────────────────────────┘       │
│                              │                                   │
│                              ▼                                   │
│  ┌──────────────────────────────────────────────────────┐       │
│  │                   POST TO TWITTER                     │       │
│  │                   (Twitter API v2)                    │       │
│  └──────────────────────────────────────────────────────┘       │
│                              │                                   │
│                              ▼                                   │
│  ┌──────────────────────────────────────────────────────┐       │
│  │                TELEGRAM NOTIFICATION                  │       │
│  ├──────────────────────────────────────────────────────┤       │
│  │  📝 Новый твит опубликован                           │       │
│  │                                                       │       │
│  │  "The best insights come when..."                    │       │
│  │                                                       │       │
│  │  💡 Причина: Pattern about focus noticed             │       │
│  │  🔗 twitter.com/...                                  │       │
│  │                                                       │       │
│  │  [🗑 Удалить твит]  ← inline button                  │       │
│  └──────────────────────────────────────────────────────┘       │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### Запуск Twitter Daemon

```bash
# Запуск daemon (каждые 3 часа)
./twitter-daemon.sh

# Один цикл сразу
python3 scripts/twitter_daemon.py --now

# Тестовый режим (без публикации)
python3 scripts/twitter_daemon.py --test
```

### Depersonalization Rules (Paranoid Mode)

**ЗАПРЕЩЕНО:**
- Любые числа и метрики (часы сна, минуты, проценты)
- Названия приложений, сервисов, сайтов
- Дни недели, даты, время суток
- Проекты, задачи, цели
- Намёки на источник данных ("tracked", "measured", "data shows")
- Личные обстоятельства

**РАЗРЕШЕНО:**
- Абстрактные наблюдения о жизни и работе
- Универсальная мудрость применимая к любому
- Философские размышления
- Наблюдения о природе человека
- Инсайты о продуктивности и балансе (без конкретики)

### Twitter MCP Tools

| Инструмент | Описание |
|------------|----------|
| `post_tweet` | Опубликовать твит |
| `reply_to_tweet` | Ответить на твит |
| `get_my_tweets` | Получить свои твиты |
| `delete_tweet` | Удалить твит |

### Архитектура Twitter интеграции

```mermaid
sequenceDiagram
    participant D as Twitter Daemon
    participant MCP as MCP Tools
    participant C as Claude
    participant TW as Twitter API
    participant TG as Telegram

    loop Every 3 hours
        D->>MCP: Collect data
        MCP-->>D: context, activity, insights
        D->>C: Analyze + Generate tweet
        C-->>D: {should_post, tweet, reason}

        alt should_post = true
            D->>D: Validate (no PII)
            D->>TW: POST /tweets
            TW-->>D: tweet_id, url
            D->>TG: Notify + delete button

            loop Poll for delete
                TG-->>D: callback_query
                alt delete pressed
                    D->>TW: DELETE /tweets/{id}
                    D->>TG: "Твит удалён"
                end
            end
        else should_post = false
            D->>D: Skip cycle, log reason
        end
    end
```

## Roadmap

- [x] Память между сессиями (context.md)
- [x] Двухэтапный анализ (Summary → Deep Insights)
- [x] Smart Telegram replies (Claude анализирует ответы)
- [x] TickTick интеграция (задачи для контекста)
- [x] **Интерактивный Coach Daemon** (чат в Telegram с MCP)
- [x] **MCP-инструменты** (16 штук: чтение + запись)
- [x] **Запись в Obsidian** через чат
- [x] **Twitter Auto-Post Daemon** (деперсонализированные твиты)
- [x] **Twitter MCP-инструменты** (post, reply, delete)
- [ ] Twitter Reply Agent (автоответы на mentions)
- [ ] Утренний брифинг (план дня на основе календаря)
- [ ] Proactive alerts (предупреждения при аномалиях)
- [ ] Wakatime интеграция (coding time)
- [ ] Голосовые заметки через Telegram
- [ ] Месячные обзоры
- [ ] Extended thinking для сложных вопросов

## Лицензия

MIT
