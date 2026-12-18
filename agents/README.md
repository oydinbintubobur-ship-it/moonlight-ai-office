# agents/ — AI жамоа таркиби

Claude Code агент таърифлари `.claude/agents/` да (Claude шу ерни ўқийди), амалий код `src/aico/` да.

| Агент | Таъриф | Ҳақиқий ижрочи | Топик |
|-------|--------|----------------|-------|
| AI CEO | `.claude/agents/ai-ceo.md` | `src/aico/office.py` (CEO босқичи), `ceo.py` | Direktor |
| AI Marketing | `.claude/agents/marketing-content.md` | `office.py` (Marketing босқичи), `kb/` | Marketing |
| AI Creator | `.claude/agents/ai-creator.md` | `telegram_bot.render_video`, `creator/` (Remotion + FFmpeg) | Creator, Tayyor ishlar |
| AI Sales | `.claude/agents/sales-qualification.md` | `src/aico/agents.py` | Sales |
| AI IT | `.claude/agents/ai-it.md` | `src/aico/ops_agents.py` + `setup/doctor.py` | IT |
| AI QA | `.claude/agents/ai-qa.md` | `src/aico/ops_agents.py` + `tests/` | QA |
| Ҳисоботлар | — | `src/aico/office_notify.py` (ҳар тугаган вазифага бир қатор) | Hisobotlar |

Занжир: `Telegram/телефон → CEO → Marketing → Creator → MP4 → «Tayyor ishlar»`. Ижтимоий тармоққа жойлаш — фақат ўқувчи тасдиғидан кейин.
