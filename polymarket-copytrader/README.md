# polymarket-copytrader

Self-hosted copy-trading bot for [Polymarket](https://polymarket.com). It
watches one target wallet and mirrors its trades proportionally on your own
account.

**Paper-trading is the default.** Out of the box the bot places no real orders
— it only logs what it _would_ have done and records simulated fills in a
local SQLite database. You must flip an explicit environment flag, provide a
private key, and fund a wallet with USDC before any real money is at risk.

## Honest warnings (read these)

- **No profit is guaranteed.** This is a technical framework. Whether it
  makes money depends entirely on the wallet you choose to copy, on latency,
  slippage, and luck. A wallet that went `$600 → $10k` last week is the
  survivor of a distribution — the median copy-trader loses.
- **Target-wallet selection is your job, not the bot's.** The bot does not
  pick winners. It copies whoever you tell it to copy.
- **Frontrunning is real.** The more popular a target wallet gets, the more
  bots are copying it, and the worse your fill price will be.
- **Latency limits the edge.** Polling every 10 seconds puts you 5–30 s
  behind the target. In liquid markets the spread will eat most of the edge.
- **Your private key sits on the machine you run this on.** Use a dedicated
  wallet with a small balance (e.g. `MAX_DAILY_USDC * 5`), never your main.
- **Geographic / legal restrictions apply.** Polymarket is blocked in the US
  and some other jurisdictions. In Germany, gains are "sonstige Einkünfte"
  under § 22 EStG and are fully taxable — talk to a tax advisor.

## Quick start (paper-trading)

```bash
cd polymarket-copytrader
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# edit .env and set TARGET_WALLET to an address you want to shadow
# leave PAPER_TRADING=true

python main.py
```

The bot starts polling, writes `data/state.db`, and logs every decision into
`logs/bot.log`. After a week or two you can run SQL against `data/state.db`
to see how the simulated portfolio performed.

## Going live (only when you are sure)

1. Fund a **new**, dedicated Polymarket account with a small USDC amount.
2. Export the EOA private key that controls its proxy.
3. Set in `.env`:
   ```
   PAPER_TRADING=false
   MY_PROXY_ADDRESS=0x...
   MY_PRIVATE_KEY=...
   ```
4. Double-check `MAX_TRADE_USDC` and `MAX_DAILY_USDC`. Start small.
5. Restart the bot. It will refuse to start if `PAPER_TRADING=false` but the
   key is missing or malformed.

## Kill-switch

Touch a file named `KILL` inside `logs/`:

```bash
touch logs/KILL
```

From that moment on, every new copy is skipped. Delete the file to resume.

## Choosing a target wallet

The bot is only as good as the wallet it follows. Reasonable baseline
criteria before you point it at someone:

- At least **50 closed trades** (fewer than that is noise, not signal)
- Active for at least **60 days**
- Maximum historical drawdown below 50%
- PnL is diversified across multiple markets, not one lucky bet
- Recent activity — ideally within the last week

Useful leaderboards (as of early 2026):

- <https://polymarketscan.org>
- <https://polywhaler.com>
- <https://polydata.io>
- <https://polyinsider.io>

## Architecture

```
main.py          event loop — orchestrates monitor → risk → mirror → trader
config.py        loads & validates .env, fails fast on missing live secrets
monitor.py       polls Polymarket data-api for new trades by target wallet
risk.py          pre-trade gates: daily cap, blacklist, kill-file, min size
mirror.py        sizing: proportional copy, hard caps, slippage-aware limit
trader.py        PaperTrader (default) + LiveTrader (py-clob-client)
state.py         SQLite: processed trades, copy orders, daily volume
logger.py        rotating file + console logs
```

## Running tests

```bash
pytest
```

The test suite covers the sizing math and the risk gate. It does not hit the
network.

## License and disclaimer

This project is provided as-is for educational purposes. No guarantee of
profitability, uptime, correctness, or tax compliance. You are responsible
for everything that happens under your wallet key.
