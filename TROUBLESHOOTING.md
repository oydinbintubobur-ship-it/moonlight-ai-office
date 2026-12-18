# TROUBLESHOOTING — муаммолар ва ечимлар

Умумий қоида: Claude'га **«давом эт»** денг. У `python setup/doctor.py --net` ва `setup/setup.log` ни ўқиб, хавфсиз тузатишларни ўзи қилади.

| Белги | Сабаби | Ечим |
|-------|--------|------|
| `diagnosis: етишмайди: node, ffmpeg…` | дастур ўрнатилмаган | онбордингда «автоматик ўрнатилсин» = ҳа; ёки `python setup/install_deps.py --apply` (Windows: winget; Mac: Homebrew; Linux: sudo керак — Claude буйруқни кўрсатади) |
| `Режим белгиси (REAL_WORKSPACE.txt) йўқ` | иш папкаси белгиси йўқ | `python setup/doctor.py --fix` |
| `telegram: ... хавфсиз кириш ойнаси` | Telegram аккаунтига ҳали кирилмаган | Claude'га «ойнани қайта оч» денг (`python setup/tg_account.py login`); api_id/api_hash — my.telegram.org → API development tools |
| BotFather «too many attempts» | бот яратиш лимити | 1 соат кутинг; бўлмаса қўлда: BotFather'да /newbot, токенни `.env` га қўйинг (қўлда режим) |
| Канал/гуруҳ яратилмади, FLOOD_WAIT | Telegram янги аккаунтга лимит қўйди | кутинг (Claude вақтни кўрсатади) ва «давом эт» денг: яратилганлари қайта яратилмайди |
| `telegram: гуруҳ топилмади` | ботга гуруҳда хабар ёзилмаган | гуруҳга бирор хабар ёзинг; ботни администратор қилинг; «Topics» ёқилганини текширинг |
| `GitHub 'workflow' рухсати йўқ` | `gh` токенида workflow рухсати йўқ | `gh auth refresh -s workflow` (браузерда тасдиқланг) |
| `cloud: consents…` | ошкор репо/Cloudflare розилиги берилмаган | `python setup/onboard.py --consent-public-repo --consent-cloudflare` (фақат рози бўлсангиз) |
| `Remotion хатоси… қотиб қолди` | рендер браузери қотди | автоматик 1 марта қайта уринади; бўлмаса `python setup/bootstrap.py run --only node --force` |
| Видео Telegram'га кеч келяпти | интернет юклаш тезлиги паст (4 МБ ≈ 1 дақиқа) | кутинг; хато бўлса 3 марта қайта уринади |
| Компьютер ўчиқ — агент жавоб бермаяпти | CEO/Creator компьютерда ишлайди | компьютерни ёқинг ёки `dashboard/start_moonlight.bat`; буйруқлар булутда сақланади |
| Овозли хабар матнга айланмаяпти | faster-whisper ўрнатилмаган | `pip install faster-whisper` (бепул) — Claude таклиф қилади; сифат модел ўлчамига боғлиқ |
| Коннектор «?» (текширилмаган) | Claude ҳали текширмаган | Claude: `python setup/connectors.py` ва OAuth коннекторларни ўзи текшириб `--record` қилади |
| Instagram'га жойланмаяпти | уланган аккаунт йўқ ёки тасдиқ берилмаган | Claude → Connectors → Windsor.ai for Social Media'да Instagram'ни улаш; жойлаш ҳар сафар сизнинг «Ҳа»ингиздан кейин |

Бошидан бошлаш: `python setup/bootstrap.py reset` (маълумотларингиз ўчмайди, фақат ўрнатиш ҳолати).
Сиз ҳеч қачон токен/паролни чатга ёзманг.
