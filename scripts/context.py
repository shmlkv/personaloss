#!/usr/bin/env python3
"""Context management for PersonalOS - memory across sessions."""

import subprocess
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
ROOT_DIR = SCRIPT_DIR.parent
CONTEXT_FILE = ROOT_DIR / "context.md"


def load_context() -> str:
    """Load the personal context file."""
    if CONTEXT_FILE.exists():
        return CONTEXT_FILE.read_text()
    return ""


def update_history_only(new_insight: str, date_str: str) -> bool:
    """Fallback: just append to history without full rewrite."""
    context = load_context()

    # Create a brief summary of the insight
    lines = new_insight.strip().split("\n")
    brief = lines[0][:100] if lines else "Анализ дня"

    # Find history section and insert
    new_entry = f"\n### {date_str}\n- {brief}\n"

    if "## История инсайтов" in context:
        context = context.replace(
            "## История инсайтов (последние 10)",
            f"## История инсайтов (последние 10){new_entry}"
        )
    else:
        # Append at the end
        context += f"\n## История инсайтов\n{new_entry}"

    # Update date
    context = context.replace(
        context.split("*Последнее обновление:")[-1].split("*")[0] if "*Последнее обновление:" in context else "",
        f" {datetime.now().strftime('%Y-%m-%d')}"
    )

    CONTEXT_FILE.write_text(context)

    # Commit to git
    try:
        subprocess.run(["git", "add", str(CONTEXT_FILE)], cwd=ROOT_DIR, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", f"context: history update {date_str}"],
            cwd=ROOT_DIR, capture_output=True
        )
    except Exception:
        pass

    print(f"✅ Context history updated (partial)")
    return True


def update_context(new_insight: str, date_str: str, summary: str = None) -> bool:
    """
    Use Claude to intelligently update the context based on new insights.

    Args:
        new_insight: The deep insight generated for the day
        date_str: Date in YYYY-MM-DD format
        summary: Optional daily summary for additional context

    Returns:
        True if update successful, False otherwise
    """
    current_context = load_context()

    prompt = f"""Ты — система управления памятью PersonalOS.

## Текущий контекст:
{current_context}

## Новый инсайт от {date_str}:
{new_insight}

{f"## Саммари дня:{chr(10)}{summary}" if summary else ""}

## Твоя задача:
Обнови context.md на основе нового инсайта. Правила:

1. **История инсайтов** — добавь краткую запись (1-2 строки) в начало списка
   - Если больше 10 записей — удали самую старую

2. **Паттерны** — если инсайт подтверждает или обнаруживает паттерн:
   - Добавь в соответствующую секцию
   - Если паттерн подтверждён 3+ раза — перенеси в "Что работает"

3. **Эксперименты** — обнови статус если есть данные:
   - Увеличь счётчик дней
   - Добавь новые данные
   - Если эксперимент завершён — добавь результат и удали из активных

4. **Базовые метрики** — обнови если есть новые данные о норме

5. **Открытые вопросы** — добавь новые / удали отвеченные

6. **Дата обновления** — обнови в конце файла

## Git история (для анализа эволюции паттернов):
Ты можешь использовать Bash для просмотра истории context.md:
- `git log --oneline context.md` — список изменений
- `git show HEAD~N:context.md` — версия N коммитов назад
- `git diff HEAD~N context.md` — что изменилось за N коммитов

Используй историю если нужно понять как эволюционировали паттерны.

## Важно:
- Сохрани структуру markdown
- Не удаляй секции, только обновляй
- Будь краток в записях
- НЕ добавляй выдуманные данные

Верни ПОЛНЫЙ обновлённый context.md:"""

    try:
        result = subprocess.run(
            ["claude", "-p", "--allowedTools", "Bash"],
            input=prompt,
            capture_output=True,
            text=True,
            timeout=60
        )

        updated_context = result.stdout.strip()

        # Extract markdown content from code blocks (Claude often wraps output)
        if "```markdown" in updated_context or "```" in updated_context:
            lines = updated_context.split("\n")
            in_block = False
            block_lines = []
            for line in lines:
                if line.strip().startswith("```markdown") or (line.strip() == "```" and not in_block):
                    in_block = True
                    continue
                if line.strip() == "```" and in_block:
                    break
                if in_block:
                    block_lines.append(line)
            if block_lines:
                updated_context = "\n".join(block_lines).strip()

        # Remove any trailing commentary
        for marker in ["**Изменения:**", "**Что обновлено:**", "**Changes:**"]:
            if marker in updated_context:
                updated_context = updated_context.split(marker)[0].strip()

        # Validate that we got something reasonable
        if len(updated_context) < 100:
            print(f"Warning: Context update too short, skipping")
            print(f"Got: {updated_context[:200]}")
            return False

        # More lenient validation - check for any structure
        if not any(marker in updated_context for marker in ["##", "# ", "**"]):
            print(f"Warning: Context missing structure, skipping")
            print(f"Got: {updated_context[:300]}")
            return False

        # If response doesn't have required sections, try to preserve structure
        if "Обо мне" not in updated_context and "обо мне" not in updated_context.lower():
            print(f"Warning: Context missing 'Обо мне', attempting partial update...")
            # Just update the history section instead of full rewrite
            return update_history_only(new_insight, date_str)

        # Write new context
        CONTEXT_FILE.write_text(updated_context)

        # Commit to git for history tracking
        try:
            subprocess.run(
                ["git", "add", str(CONTEXT_FILE)],
                cwd=ROOT_DIR,
                capture_output=True
            )
            subprocess.run(
                ["git", "commit", "-m", f"context: update from {date_str} insight"],
                cwd=ROOT_DIR,
                capture_output=True
            )
            print(f"✅ Context updated (git commit)")
        except Exception:
            print(f"✅ Context updated (git commit failed, check repo)")

        return True

    except subprocess.TimeoutExpired:
        print("Context update timeout")
        return False
    except Exception as e:
        print(f"Error updating context: {e}")
        return False


def get_active_experiments() -> list:
    """Extract active experiments from context."""
    context = load_context()
    experiments = []

    in_experiments = False
    current_exp = None

    for line in context.split("\n"):
        if "## Активные эксперименты" in line:
            in_experiments = True
            continue
        if in_experiments and line.startswith("## "):
            break
        if in_experiments and line.startswith("### "):
            if current_exp:
                experiments.append(current_exp)
            current_exp = {"name": line.replace("### ", "").strip(), "details": []}
        elif in_experiments and current_exp and line.strip():
            current_exp["details"].append(line.strip())

    if current_exp:
        experiments.append(current_exp)

    return experiments


def add_experiment(name: str, hypothesis: str, duration_days: int) -> bool:
    """Add a new experiment to track."""
    context = load_context()
    today = datetime.now().strftime("%Y-%m-%d")

    new_experiment = f"""
### {name}
- **Начат:** {today}
- **Длительность:** {duration_days} дней
- **Гипотеза:** {hypothesis}
- **Статус:** День 1/{duration_days}
- **Данные:**
"""

    # Insert after "## Активные эксперименты" line
    lines = context.split("\n")
    for i, line in enumerate(lines):
        if "## Активные эксперименты" in line:
            lines.insert(i + 1, new_experiment)
            break

    CONTEXT_FILE.write_text("\n".join(lines))
    print(f"✅ Experiment added: {name}")
    return True


def get_patterns() -> dict:
    """Extract known patterns from context."""
    context = load_context()
    patterns = {
        "works": [],
        "doesnt_work": [],
        "day_of_week": {}
    }

    # Simple extraction - could be more sophisticated
    in_works = False
    in_doesnt = False

    for line in context.split("\n"):
        if "## Что работает" in line:
            in_works = True
            in_doesnt = False
            continue
        if "## Что не работает" in line:
            in_works = False
            in_doesnt = True
            continue
        if line.startswith("## "):
            in_works = False
            in_doesnt = False
            continue

        if in_works and line.strip().startswith("- "):
            patterns["works"].append(line.strip()[2:])
        if in_doesnt and line.strip().startswith("- "):
            patterns["doesnt_work"].append(line.strip()[2:])

    return patterns


if __name__ == "__main__":
    # Test loading
    print("Current context length:", len(load_context()), "chars")
    print("\nActive experiments:", get_active_experiments())
    print("\nKnown patterns:", get_patterns())
