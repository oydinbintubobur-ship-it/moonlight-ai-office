# 01. Дастурлар (`preflight`)

Мақсад: Python 3.10+, Node.js 20+ (npm), FFmpeg (+ffprobe), git. Ихтиёрий: `claude` CLI (Claude Code обунаси — LLM шундан ишлайди), `gh` (GitHub CLI, булут қадами учун керак).

1. `python setup/bootstrap.py run --only preflight`. Етишмаганини у ўзи айтади.
2. Етишмаса, **расмий** усул билан ўрнат (администраторсиз имкон қадар):
   - Windows: `winget install --id OpenJS.NodeJS.LTS -e`, `winget install --id Gyan.FFmpeg -e`, `winget install --id Git.Git -e`, `winget install --id GitHub.cli -e`. (winget бўлмаса — расмий сайтдан инсталлятор.)
   - macOS: `brew install node ffmpeg git gh`.
   - Linux: пакет менежери (`apt`/`dnf`) орқали; `sudo` талаб қилса — эгага аниқ буйруқни бер, ўзинг ишлатма.
3. Янги PATH учун терминални қайта оч (ёки тўлиқ йўл билан чақир).
4. Қайта `run --only preflight` → `done` бўлиши керак.
`claude` CLI йўқ бўлса: агентлар LLM'сиз «stub» режимда ишлайди; эгага `https://claude.com/claude-code` орқали ўрнатиб киришни айт. API калит **сўрама**.
