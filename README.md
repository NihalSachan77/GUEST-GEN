# ZX GEN Telegram Bot

Telegram wrapper around `zx_gen.py` (Free Fire / OB56 account generator).

## Files

- `zx_gen.py` - your original generator, unchanged
- `bot.py` - Telegram bot (long polling, no webhook needed)
- `requirements.txt` - Python dependencies
- `start.sh` - launcher

## Setup

1. Python 3.10+
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Create a bot with @BotFather, copy the token.
4. Run:

```bash
export BOT_TOKEN="123456:ABC..."
# optional: restrict to specific Telegram user ids (comma-separated)
# export ALLOWED_USER_IDS="111111111"
python bot.py
```

Or: `BOT_TOKEN=... ./start.sh`

## Optional files (same folder)

- `proxy.txt` / `proxies.txt` - one proxy per line (`host:port` or `user:pass@host:port`).
  If absent, the generator runs in direct mode.

## Bot commands

| Command | What it does |
|---|---|
| `/gen [region] [count] [prefix]` | Generate accounts. e.g. `/gen BD 5 ZX` (region defaults to BD, count to 4, max 50) |
| `/regions` | List region codes |
| `/status` | Progress of the running job |
| `/cancel` | Stop the running job |
| `/accounts [n]` | List the last N saved accounts |
| `/export` | Send `accounts.txt` and `accounts.json` |
| `/id` | Show chat id / user id |
| `/help` | Usage |

## Regions

`BD` `IND` `ID` `SG` `PK` `ME` `VN` `TH` `BR` `SAC` `TW` `CIS`

## Notes

- One job runs at a time; `/cancel` stops it.
- Accounts are appended to `accounts.txt` (`uid:password`) and `accounts.json` in this folder.
- Progress is edited into a single message every few seconds while a job runs.
