# grid-report-bot

Turn the outage log your field team already keeps in Excel into a **daily reliability report**: a phone-friendly infographic plus a short summary, delivered to a **Telegram** group or **WhatsApp** (official Cloud API) every morning.

Built for power distribution utilities, co-ops and mini-grid operators who track outages in spreadsheets and spend the first hour of every day assembling the same report by hand.

[![Watch the 40-second demo video](docs/images/demo-video.jpg)](docs/video/demo.mp4)

*Click to watch the 40-second demo (with sound, synthetic data).*

![Daily report infographic](docs/images/daily-report.png)

## What it does

- **Reads the outage log** (`.xlsx`, two sheets: `Outages` and `Feeders`) and is forgiving about how people type dates and times (`14:05`, `1405`, Excel time cells, restorations after midnight).
- **Checks the data** and points to the exact cell that needs fixing (`Outages!B190: unknown feeder 'NC-9'`), instead of silently dropping rows or crashing.
- **Computes daily and month-to-date reliability** at area level, following IEEE 1366:
  - SAIDI and SAIFI (momentary events under 5 minutes are counted but excluded)
  - Energy not served (MWh) and average restoration time
  - Month-to-date SAIDI/SAIFI against a pro-rated monthly target
  - Outages by unit, by cause category, and the top causes of the last 30 days
  - **Repeat feeders**: feeders with 3+ outages in 30 days, a practical patrol and vegetation priority list
- **Renders a 1080 × 1350 infographic** that reads well on a phone, plus a text summary for the caption.
- **Delivers** it to Telegram (Bot API) and/or WhatsApp (Cloud API, with message-template support for scheduled sends), or does a **dry run** that writes everything to disk with a chat preview.

| Chat preview (dry run) | Command line |
|---|---|
| ![Chat preview](docs/images/chat-preview.png) | ![CLI](docs/images/cli.png) |

## Quick start

```bash
git clone https://github.com/dharmamangrwa/grid-report-bot.git
cd grid-report-bot
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# synthetic sample data (fictional feeders and outages)
gridreport sample --out sample/outage_log_sample.xlsx

# validate a workbook
gridreport check -i sample/outage_log_with_errors.xlsx

# build yesterday's report without sending anything
gridreport report -i sample/outage_log_sample.xlsx -c config.example.yaml --send telegram --dry-run
# -> out/report-YYYY-MM-DD.png, .whatsapp.txt, .telegram.html, .issues.txt, preview.html
```

To send for real, copy `.env.example` to `.env`, fill in the credentials and drop `--dry-run`.

## The outage log

Start from the template (it includes a dropdown for `cause_category`):

```bash
gridreport template -o outage_log_template.xlsx
```

**Outages** sheet

| column | example | notes |
|---|---|---|
| `date` | 2026-11-24 | outage start date |
| `feeder` | GV-01 | must exist in the Feeders sheet |
| `start_time` | 09:55 | `HH:MM`, `HHMM` or an Excel time |
| `restore_time` | 11:31 | blank = still out; earlier than start = restored after midnight |
| `cause_category` | external | `external`, `internal` or `unknown` |
| `cause` | Vegetation contact | free text, used for the top-causes list |
| `relay` | OC instantaneous | optional |
| `load_mw` | 2.4 | load lost, for energy not served |
| `customers_affected` | 1250 | blank = the whole feeder |
| `remarks` | | optional |

**Feeders** sheet: `feeder`, `unit`, `substation`, `customers`.

## Configuration

`config.example.yaml` holds the area name, monthly SAIDI/SAIFI targets, the repeat-feeder rule and the momentary threshold:

```yaml
area_name: "Demo Distribution Area"
targets:
  saidi_minutes_per_month: 60.0
  saifi_interruptions_per_month: 1.0
repeat_feeder:
  min_outages: 3
  window_days: 30
momentary_threshold_minutes: 5
```

## Delivery channels

**Telegram**: create a bot with [@BotFather](https://t.me/BotFather), add it to your group, and set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.

**WhatsApp**: uses Meta's official [WhatsApp Cloud API](https://developers.facebook.com/docs/whatsapp/cloud-api). Set `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` and `WHATSAPP_RECIPIENTS`.
WhatsApp only allows free-form messages inside the 24-hour customer-service window, so for a scheduled morning report create an approved **message template with an image header** and set `WHATSAPP_TEMPLATE_NAME`. Unofficial "WhatsApp gateway" services that drive a personal number are deliberately not supported: they break WhatsApp's terms and the number can be banned.

## Scheduling

Examples in [`deploy/`](deploy): a systemd service + timer (06:30 every day) or a crontab line. Point `--input` at the shared folder where the team saves the log (a network share, a synced OneDrive/Google Drive folder, etc.).

## Development

```bash
pytest -q
```

The tests build small workbooks with hand-computed answers (SAIDI, SAIFI, ENS, month-to-date targets, after-midnight restorations, bad rows).

```
src/gridreport/
  ingest.py      read + validate the workbook
  metrics.py     IEEE 1366-style daily and month-to-date metrics
  render.py      the infographic (matplotlib)
  text.py        Telegram / WhatsApp summaries
  channels/      telegram.py, whatsapp.py
  cli.py         gridreport report | check | template | sample
  sample.py      synthetic data generator
```

## Notes

- All data in this repository is **synthetic**: unit names, feeder codes, customer counts and outages are generated by `gridreport sample`.
- Metrics are area-level and intended for operations reporting, not regulatory filing; check your regulator's exact definitions (major event days, momentary threshold) before using them for that.
- The demo video was rendered in code with a style adapted from [Lemo-Opuscar](https://github.com/lemomo-ai/lemo-opuscar) (MIT).

## License

MIT
