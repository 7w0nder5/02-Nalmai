# Nalmai · 002

[简体中文](README.md)

Nalmai syncs maimai DX scores and renders B50 cards for QQ and AstrBot. Try the full workflow locally before connecting an account.

## Run the offline demo

Use Python 3.11–3.13. From the repository root in PowerShell, run the offline demo with in-memory fixtures.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python scripts\demo.py
```

[Run the concurrency test](tests/test_wechat_multiprocess.py) to release four workers after each has opened its own SQLite connection. One process records a simulated upload. The other three receive `WECHAT_TOKEN_INVALID`. A separate test kills the worker after the write and checks that a retry cannot repeat it.

```powershell
.\.venv\Scripts\python -m pytest -q tests/test_wechat_multiprocess.py
```

Open `data/demo-b50.png` to inspect the generated score card. This example needs no QQ account or arcade credentials. Keep import tokens and authorization links out of group chats. See the [Chinese deployment guide](README.md) before connecting a live service.

For a live service, `NALMAI_HTTP_TIMEOUT_SECONDS` must be a positive finite number, `NALMAI_LOCAL_API_PORT` must be an integer from 1 through 65535, `NALMAI_QQ_EXPENSIVE_COOLDOWN_SECONDS` must be a non-negative finite number, and `NALMAI_QQ_MAX_CONCURRENT_EXPENSIVE` must be an integer of at least 1. Startup rejects invalid values before serving requests.

## Check a submission

If a task returns `UPLOADED_UNVERIFIED`, verify the remote score before retrying. The upload was accepted but readback did not confirm it.

[Offline demo](scripts/demo.py) · [Sync states](src/nalmai/services/sync.py) · [B50](src/nalmai/services/b50.py) · [Concurrency tests](tests/test_wechat_multiprocess.py)

---

[Project index](https://github.com/7w0nder5)　·　[CI runs](https://github.com/7w0nder5/02-Nalmai/actions)
