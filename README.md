# ZX GEN Telegram Bot

Telegram wrapper around `zx_gen.py` (Free Fire / OB56 account generator).

## Files

- `zx_gen.py` - your generator, updated (see "What changed in v2")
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

## What changed in v2 (region + ban fixes)

Region bug
- `ChooseRegion` is now ALWAYS called right after `MajorLogin` (before it only ran
  when the server omitted the server URL, which almost never happens), so the
  account gets the region you asked for instead of the server default (EUROPE).
- After choosing the region the script re-logs in and checks the response tree
  for region markers. If a different region comes back, it retries once. If it
  still mismatches the account is rejected (never silently saved), and the
  mismatch is logged.
- Each saved account now carries `region_actual` / `region_ok` fields, and the
  progress log + final summary show `Region verified <REGION>: x/y`.
- Login field 26 now always matches the region actually set, so no more
  "payload says IND, account is EU" mismatch flag.

Ban / anti-cheat fixes
- Device fingerprint is fully consistent: one random real-device profile from a
  large pool (model + brand + CPU + GPU + screen + dpi + RAM + Android build)
  is picked per account, and the SAME profile is used for the phone fields,
  the device-consistency block (screen/dpi/memory/processor) and the saved
  device entry. Before, it mixed a Samsung model with 720x1280 and an Adreno.
- `android_id` is a proper 16-hex-char ANDROID_ID (no dashes, lowercase) and the
  `Google|...` field is built from it.
- App version / ReleaseVersion / vercfg signature now use the LIVE values read
  from the version config instead of the hardcoded old 1.135.3 client, and the
  live+live profile is tried first.
- `client_ip` is the real egress IP (resolved through the proxy being used, or
  your server IP in direct mode) instead of a deterministic fake random IP.
- Throughput: `MAX_CONCURRENCY = 1` (no parallel registrations from one IP),
  extra jitter before each register, and proxies are used first when
  `proxy.txt` / `proxies.txt` exist.
- `GEN_MAX_CONCURRENCY` stays as a safety cap; you can lower it in the file.

## Notes

- One job runs at a time; `/cancel` stops it.
- Accounts are appended to `accounts.txt` (`uid:password`) and `accounts.json` in this folder.
- Progress is edited into a single message every few seconds while a job runs.
- Ban risk: registration from a datacenter IP in bulk will still get flagged.
  Put clean residential/mobile proxies (one per account) in `proxy.txt` and keep
  the count low (5-10 per batch) for the best survival rate.
