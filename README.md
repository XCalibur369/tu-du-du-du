# Setup Coach

A Windows companion for the **Lotus Exos 125 S1** in the original **Assetto Corsa**. Record your driving, compare setups, and ask questions in the built-in chat.

## Start

You need **Windows**, **Python 3.10+ with Tk**, and the original **Assetto Corsa**.

Open a terminal in this folder and install the dependencies:

```powershell
python -m pip install -r requirements.txt
```

Double-click **Start Setup Coach.cmd**, or run:

```powershell
python coach.py
```

If the app cannot find your game installation, set the `ASSETTO_CORSA_ROOT` environment variable to your Assetto Corsa folder.

## Record your driving

1. Start a session in Assetto Corsa with the Lotus Exos 125 S1.
2. In the coach's **Drive** tab, choose your normal setup `.ini` file.
3. Open **Full setup model** and click **Use normal setup**.
4. Load that exact setup in the AC garage. Tick **I loaded this exact file in the AC garage** in the coach.
5. Click **Record this setup**, then drive. Your saved runs appear in **Run history**.

- **Circuit Practice:** timing starts when you cross start/finish after the outlap. Complete laps are saved until you click **Stop**.
- **Drag 1000m:** timing starts when you launch. Confirm and start recording again for each run. Practice-spawn runs and grid-start runs are kept separate.

Use **Choose comparison .ini** to test another setup under similar conditions. Load exported setups manually in the AC garage.

## Set up the chat

1. Copy [.env.example](.env.example) to `.env` in this folder.
2. Add your Anthropic API key to `ANTHROPIC_API_KEY` in that file.
3. Open the coach and click **Ask coach** at the bottom right.

Press **Enter** to send, **Shift+Enter** for a new line, **Hide** to collapse the panel, or **Clear** to start a new conversation.

The chat answers from [the Lotus manual](chatbot/lotus_exos_125_s1_driving_manual.md), using Anthropic. It has no access to live telemetry. Conversations last until you clear them or close the app.

First use may download a search model. Recording works without an API key.

## Current model status

**A trained model for full setup optimization is not included.** Training currently requires data from at least 20 independent drivers on different setups.

The **Drive** tab's drag estimate uses a physics model. Use **Full setup model** to collect data, train or load a model, and test its proposals.

## Your files

- History and models: `%LOCALAPPDATA%\LotusSetupCoach`
- Exported setups: the Lotus `generic` setup folder in Assetto Corsa
- Chat settings: `.env` beside `coach.py`

`.gitignore` excludes `.env`, caches, local databases, and model weights. Commit `.env.example` as the configuration template.

## Development

Run the checks:

```powershell
python -B -m unittest tests -q
```

The app starts in `coach.py`. Chat code is in `chatbot/`; checks are in `tests/`. Chat checks use local fixtures and do not call a paid API.
