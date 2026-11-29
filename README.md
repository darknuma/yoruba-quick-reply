# Yorùbá Quick Reply

One Telegram test conversation, one outgoing message and a tap to confirm. Adé asks when you will send the report. Your intended reply is **Màá fi report náà ránṣẹ́ lọ́la.** (“I’ll send the report tomorrow.”)

## Try the rehearsal

Open **Rehearsal.html** in a desktop browser. All assets are embedded. Choose **Dictate reply**, then **Finish dictation**. The first scripted take changes *lọ́la* (tomorrow) to *lónìí* (today). Choose **Dictate again**, finish the second take and confirm. Both takes review on the same screen. Only the confirmed wording appears in the outgoing bubble. The conversation resets on reload. No account, token or external message delivery is involved.

## Run on the official Even Hub simulator

With Node 24 and npm installed, open a terminal in this folder:

    npm ci
    npm run dev

In a second terminal:

    npm run sim

Use the simulator’s **Click** to start and finish a take. On the review screen, **Down** starts a replacement take. **Click** confirms. Restart from the companion page to run again. The simulator requires a graphical desktop and its system libraries. This build was tested with Even Hub SDK 0.0.16 and simulator 0.9.5.

## Dictate a real reply

From this folder, using [uv](https://docs.astral.sh/uv/) (it downloads Python 3.11 if you don’t have it):

    uv venv --python 3.11
    source .venv/bin/activate
    uv pip install -r requirements.txt

Without uv, with Python 3.11 installed, use `python3.11 -m venv .venv` and `python -m pip install -r requirements.txt` in place of the uv commands. Either way, start the service with:

    python asr.py

To diagnose poor transcripts, start the service with `QR_SAVE_AUDIO=takes python asr.py`. Each take is then kept as a WAV in takes/, with its transcript, length and levels in takes/takes.jsonl. This is off by default; without it, audio stays in memory only.

Allow time for the first model download (about 1.2 GB). Leave the inference service and Vite running. Start the simulator with **npm run sim:live**, or select **Live glasses microphone** on the companion page before recording. Use a configured microphone. The simulator's --list-audio-input-devices and --aid options can help select an input. Record a short sentence and click again, or wait for the 12-second limit. The Vite development server forwards PCM to the Python service on loopback. Each new take runs inference again. The app never substitutes a scripted result for a live failure. If a take is too long to display, swipe down and shorten it.

## Reply on real Telegram

The app can read the latest message to a Telegram bot and send your confirmed reply back to that chat. The reply comes from the bot, not from your personal account.

On a Mac, unzip the project. Open Terminal, type `cd ` (including the space), drag the extracted folder containing package.json into the window, and press Return. Start each terminal in this folder.

1. Create a dedicated demo bot with @BotFather using /newbot. Keep its token private. The bridge removes the bot’s webhook and discards pending updates at startup.
2. In terminal 1, run `npm ci`, then `npm run dev`.
3. In terminal 2, follow **Dictate a real reply** above to create the virtual environment and start asr.py. Wait for “Speech service ready”.
4. In terminal 3 (Mac zsh), enter the commands below. Paste the token only at the hidden prompt.

        read -rs 'TELEGRAM_BOT_TOKEN?Bot token: '
        echo
        export TELEGRAM_BOT_TOKEN
        python3 telegram_bridge.py

5. Wait for “Telegram bridge ready”. Now ask Adé to send a fresh private text to the bot, for example “Ìgbà wo ni wàá fi report náà ránṣẹ́?” The first private chat locks the session. A /start command can lock the chat but will not appear as a message.
6. In terminal 4, run `npm run sim:telegram`. Click to start dictation, say “Màá fi report náà ránṣẹ́ lọ́la”, then click to finish. Read what the model actually produced. If necessary, use Down to dictate again. Once you approve the draft, click to send and check the message in Adé’s Telegram chat.
7. After sending, select **Restart conversation** in the companion window to listen for the next message. If delivery is unconfirmed, check Telegram. To try another take, have Adé send a fresh incoming message.

For a predictable wrong-first example, open Rehearsal.html and leave it in scripted mode. First take: lónìí (today). Second take: lọ́la (tomorrow). Label these takes “Scripted rehearsal”. For a live video choose live microphone + Telegram and preserve the actual first transcript.

The bridge stores a fingerprint of the draft and the returned message ID in a per-bot SQLite file under ~/.yoruba-quick-reply. It reserves each incoming message before the send. A confirmed identical retry returns the original success; changed wording is rejected. An uncertain send stays reserved across restarts, including when the process stopped before delivery. This deliberately requires a fresh incoming message after checking Telegram. Explicit Telegram rejections allow another attempt.

## Research notes

The prototype uses LyngualLabs’ existing YECS MMS-300m code-switching model at a pinned revision. No new model was trained. The ASR service accepts mono 16-bit little-endian PCM at 16 kHz, retains it in memory and decodes with the model’s Yorùbá tokenizer. The case and diacritics in a live draft come from the decoder. For display we normalise Unicode to NFC. The simulator's native font omitted some Yoruba marks, so the utterance is drawn with the host font and transferred as three grayscale tiles.

- Model, licence (CC BY-NC 4.0), decoding recipe and evaluation caveats: https://huggingface.co/LyngualLabs/yecs-asr-mms-plain
- Simulator and input format: https://www.npmjs.com/package/@evenrealities/evenhub-simulator
- SDK: https://www.npmjs.com/package/@evenrealities/even_hub_sdk
- Independent speech smoke-test source: https://huggingface.co/datasets/google/fleurs (yo_ng, test, 10004614807418206077.wav).

## Checks and limits

Run **npm test** for the one-send and empty-draft checks, and **npm run build** for the frontend build. On the official simulator we exercised message arrival, first draft, swipe to re-dictate, corrected draft and tap-to-send. The scripted rehearsal demonstrates the interaction; it supplies no speech accuracy evidence.

The local service decoded the first ten seconds of one real Yorùbá FLEURS clip. For example, the reference contains *kemika* and the decoder produced *chemical*. This was a functional smoke test of the audio path to text. It does not measure code-switch accuracy on dictated replies. We also posted one second of silence and got an empty transcript. No physical glasses or real Telegram account was tested.

A compact follow-up experiment: collect fresh recordings of the demo sentence and several unscripted mixed-language replies. For each take, save the speaker-approved reference, unedited draft and approved reply with permission. Check whether the English word survived, whether a tone mark or word changed the intended meaning, and whether review caught it. Keep scripted takes out of these counts.

We also ran the simulator microphone path against a virtual input and observed audio events and an HTTP 200 inference response. That virtual-input run did not produce a confirmed spoken reply. A full acceptance test with a speaker dictating the target code-switched sentence into a physical microphone remains open.
