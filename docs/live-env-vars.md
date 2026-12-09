# Live session environment variables (`linto-live` chart)

Complete reference of the environment variables for the studio-plugins services
deployed by the `linto-live` chart: **Session API**, **Scheduler**, **Transcriber**,
**BotService**, **Visio native bot**, **Translator** (and the one-shot **migration** job).

Canonical source of truth: `linto-studio-plugins/.envdefault` (+ `.envdefault.docker`).
Defaults below are the **image defaults**; the chart overrides the host/port/wiring
values at deploy time (see [How the chart wires env](#how-the-chart-wires-env)).
Variables added in the current `next` cycle are tagged **(next)**.

## How the chart wires env

| Mechanism | Where | Notes |
|---|---|---|
| Non-secret env | Per-service `ConfigMap` (`templates/configmap.yaml`), via `envFrom` | Literals in the template; hosts come from `_helpers.tpl` (`brokerHost`, `postgresHost`, `transcriberHost`) |
| Secrets | One `{release}-linto-live-secrets` Secret (`templates/secrets.yaml`), via `secretKeyRef` | `postgres-password` → `DB_PASSWORD`, `crypt-key` → `SECURITY_CRYPT_KEY` |
| Overrides | `values.yaml` (`botService.env`, `visioBotService.env`, `translator.env`, `sessionApi.env`, …) and CLI profile fields | A variable **absent from the ConfigMap keeps its image default** |

A variable can therefore be: set by the chart ConfigMap, injected from the Secret, or
left at its `.envdefault` value. The "Wired" column in the per-service section tells
which.

## Global / shared

Used by every Node service (loaded through `lib/config.js`).

| Variable | Default | Secret | Role |
|---|---|---|---|
| `NODE_ENV` | `production` | no | Selects the migration config |
| `TZ` | `UTC` | no | Process timezone |
| `LOG_FORMAT` | `text` | no | `text` or `json` |
| `LOG_LEVEL` | `debug` | no | `error` / `warn` / `info` / `debug` |

## Security (Session API + Transcriber)

| Variable | Default | Secret | Role |
|---|---|---|---|
| `SECURITY_CRYPT_KEY` | _(empty)_ | **yes** | Key encrypting sensitive data (ASR profile keys) at rest. **Must be identical** on Session API and Transcriber |
| `SECURITY_SALT_FILEPATH` | _(empty)_ | no | Optional salt file path; if set, must be readable by both services |

## Component registration (per service — "don't touch")

Comma-separated list of components loaded, in order.

| Variable | Default | Service |
|---|---|---|
| `TRANSCRIBER_COMPONENTS` | `BrokerClient,StreamingServer,Healthcheck` | Transcriber |
| `SCHEDULER_COMPONENTS` | `BrokerClient` | Scheduler |
| `SESSION_API_COMPONENTS` | `WebServer,BrokerClient` | Session API |
| `DELIVERY_COMPONENTS` | `BrokerClient,WebServer,IoHandler` | Delivery (not deployed by this chart) |
| `BOTSERVICE_COMPONENTS` **(next)** | `BrokerClient,Healthcheck` | BotService |
| `VISIOBOT_COMPONENTS` **(next)** | `BrokerClient,Healthcheck` | Visio native bot |

## BotService **(next)** — meeting bot

Headless Chromium joins Visio/Teams/Jitsi/BBB and streams PCM to the Transcriber.
The chart wires only the broker + healthcheck; the rest keeps its image default unless
overridden via `botService.env`. Sizing: [botservice-sizing.md](./botservice-sizing.md).

| Variable | Default | Secret | Role |
|---|---|---|---|
| `MAX_CONCURRENT_BOTS` | `10` | no | Max browser contexts (bots) per replica |
| `BOTSERVICE_HEALTHCHECK_HTTP` | `8080` | no | Liveness HTTP port (JSON status) |
| `EMPTY_MEETING_TIMEOUT_SECONDS` | `60` | no | Auto-leave after the last participant leaves |
| `BOT_DISPLAY_NAME` | `LinTO Bot` | no | Name shown when joining |
| `BOT_CAPABILITIES` | all (`jitsi,bigbluebutton,teams,visio`) | no | Providers advertised for Scheduler routing |
| `STREAMING_WS_BOT_HOST` | `transcriber` | no | Transcriber host the bot dials (also read by the Scheduler) |
| `JOIN_TIMEOUT_SECONDS` | `120` | no | Leave if no participant after join (watchdog) |
| `AUDIO_SILENCE_TIMEOUT_SECONDS` | `30` | no | Tear down if no PCM after admission (`0` disables) |
| `EARLY_AUDIO_MAX_AGE_SECONDS` | `30` | no | Max age of buffered early (SFU) audio before the reaper drops it |
| `TRANSCRIBER_ACK_TIMEOUT_SECONDS` | `10` | no | Wait for the Transcriber init `{type:ack}` |
| `BOTSERVICE_MAX_RSS_MB` | `2048` | no | RSS ceiling → advertise `capabilities=[]`, refuse bots (`0` disables) |
| `BOTSERVICE_WS_RECONNECT_RETRIES` | `3` | no | Max Transcriber WS reconnection attempts |
| `BOTSERVICE_WS_RECONNECT_BASE_MS` | `1000` | no | Base delay (ms) for the WS reconnection backoff |

The BotService docker entrypoint also honours `USER_ID` / `GROUP_ID` (runtime uid/gid,
default `33`) and `DEVELOPMENT` (skip chown on dev volume mounts).

## Visio native bot **(next)** — `studio-plugins-visio-botservice`

A Python LiveKit agent (no Chromium) for La Suite Meet. It joins the meeting room as a
hidden participant with the join token the Meet backend minted for the Studio session,
streams the meeting audio to the Transcriber, and republishes the captions into the
room as LiveKit transcription segments: the Meet live panel only reads those. The web
BotService joins the same room as a visible guest and publishes no segments, so a Meet
run that lands on it shows no caption in the panel.

Off by default (`visioBotService.enabled`). From the CLI, profile fields:

| Profile field | Chart value | Default | Role |
|---|---|---|---|
| `visio_bot_service_enabled` | `visioBotService.enabled` | `false` | Deploy the bot and route the `visio` provider to it |
| `visio_bot_service_replicas` | `visioBotService.replicas` | `1` | Replicas |
| `visio_bot_livekit_allowed_hosts` | `visioBotService.livekitAllowedHosts` | `[]` | LiveKit hostnames the bot may dial (`VISIOBOT_LIVEKIT_ALLOWED_HOSTS`) |
| `service_tags["studio-plugins-visio-botservice"]` | `visioBotService.image.tag` | `image_tag` | Image tag, like the other plugins services |

Wired by the chart:

| Variable | Value | Role |
|---|---|---|
| `BROKER_HOST` / `BROKER_PORT` | `{release}-broker` / `1883` | MQTT, the only link with the Scheduler (no inbound Service) |
| `VISIOBOT_COMPONENTS` | `BrokerClient,Healthcheck` | Components |
| `VISIOBOT_HEALTHCHECK_HTTP` | `8081` | `/healthcheck` port of the probes |
| `BOT_CAPABILITIES` | `visio-native` | Capability the Scheduler routes on |
| `LIVEKIT_TOKEN_FROM_PAYLOAD` | `true` | Join with the token Meet minted (`session.meta.native["visio-native"].token`). The replica holds **no LiveKit key**; a session without a token never joins |
| `VISIOBOT_LIVEKIT_ALLOWED_HOSTS` | `livekitAllowedHosts` joined, unset when empty | Accept-list of the LiveKit host taken from the session meta. **Set it in production** to the LiveKit hosts of the Meet deployments served. Empty = any public host; loopback, link-local and private addresses are refused unless listed |
| `BOT_PERSTREAM` | `false` (`visioBotService.env`) | One mixed audio flow per meeting: one ASR, speaker from the mixer's energy VAD. `true` = one flow per participant (one ASR each, exact speaker), which needs `TRANSCRIBER_PERSTREAM_DIARIZATION: "true"` (and a `MAX_CONCURRENT_ASR_PER_CHANNEL` cap) in `sessionTranscriber.env` |

Image defaults kept (override through `visioBotService.env`):

| Variable | Default | Role |
|---|---|---|
| `EMPTY_MEETING_TIMEOUT_SECONDS` | `60` | Leave, and end the session, this long after the last participant left |
| `JOIN_TIMEOUT_SECONDS` | `120` | Leave (join failure) when nobody was ever seen in the room |
| `BOT_VAD_ENERGY_THRESHOLD` | `300` | RMS above which a 20 ms frame counts as speech |
| `BOT_SPEAKER_HOLD_MS` | `300` | Mixed mode: hysteresis before a speaker change |
| `BOT_VAD_HANGOVER_MS` | `800` | Per-stream mode: trailing silence that ends an utterance |
| `BOT_MIXER_BUFFER_FRAMES` | `160` | Per-participant mix buffer (20 ms frames) |
| `VISIOBOT_PUBLISH_NATIVE_SUBS` | `true` | Kill switch of the caption republishing |
| `VISIOBOT_WS_RECONNECT_RETRIES` | `3` | Transcriber WS reconnection attempts |
| `VISIOBOT_WS_RECONNECT_BASE_MS` | `1000` | First reconnection backoff |
| `VISIOBOT_WS_MAX_QUEUE_FRAMES` | `500` | Frames queued while the Transcriber socket is down |

### Scheduler routing

Rendered in the Scheduler ConfigMap only when the bot is enabled:

| Variable | Value | Role |
|---|---|---|
| `BOT_PROVIDER_FALLBACK_VISIO` | `visio-native,visio` | A `visio` bot goes to the native bot first, to the web bot otherwise (no native replica up, or a native join failure) |

The Scheduler only sends a session to the native bot when it carries a Meet join
token (`meta.native["visio-native"].token`, built-in gate on every `-native`
capability): Studio-UI and other web-bot sessions keep the web bot.

Without `BOT_PROVIDER_FALLBACK_VISIO` the Scheduler sends every `visio` bot to the web
BotService, even with the native bot deployed.

### Prerequisites and rollout

- **Plugins version**: Session-API (keeps the join token out of its read routes and
  through meta rewrites), Scheduler (`visio-native` routing) and the bot itself come from
  the same plugins version, the first one shipping `VisioBotService` with its
  microphone-only subscription. With an older Scheduler the variables above are
  ignored and Meet runs land on the web bot.
- **Meet side** (La Suite Meet fork): `LINTO_VISIO_NATIVE_ENABLED: True` and
  `LINTO_NATIVE_LIVEKIT_URL` (public `wss://` URL of its LiveKit), and its LiveKit host
  in `visio_bot_livekit_allowed_hosts`.
- **Network**: outbound access from the bot pods to that LiveKit: WebSocket signalling
  (`wss`, 443) and WebRTC media (the server's UDP range, or its TCP / TURN fallback).
- **Restart**: the plugins Deployments share one `checksum/config` (all ConfigMaps), so
  enabling the bot or changing its values also restarts the Session API, Scheduler,
  Transcriber, Translator and web bot: do it outside live meetings. Disabled, its
  values change nothing in the rendered ConfigMaps.
- **Sizing**: a replica keeps real time up to a load set by its single Python thread;
  formulas, measurements and replica count in [visio-bot-sizing.md](./visio-bot-sizing.md).

## Audio streaming buffers (Transcriber)

| Variable | Default | Role |
|---|---|---|
| `MAX_AUDIO_BUFFER` | `10` | Seconds of audio kept to fast-forward on ASR reconnect |
| `MIN_AUDIO_BUFFER` | `200` | Send to ASR once the buffer is ≥ this many ms |
| `BYTES_PER_SAMPLE` | `2` | 1=8-bit, 2=16-bit, 4=32-bit |
| `SAMPLE_RATE` | `16000` | 8000 / 16000 / 32000 / 44100 / 48000 |
| `AUDIO_STORAGE_PATH` | `/audio-storage` | Channel audio files path (chart mounts `/session_audio`) |

## Inbound streaming (Transcriber listeners + URL building)

The Transcriber listens; the Session API and Scheduler build endpoint/proxy URLs.

| Variable | Default | Used by | Role |
|---|---|---|---|
| `STREAMING_HOST` | `0.0.0.0` | Transcriber | Listen address |
| `STREAMING_PROTOCOLS` | `SRT,RTMP,WS` | Transcriber | Enabled inbound protocols |
| `STREAMING_PASSPHRASE` | `A0123456789` | Transcriber / API | SRT passphrase (empty/`false`/≥10 chars) |
| `STREAMING_SRT_MODE` | `listener` | Transcriber | `listener` / `caller` / `rendezvous` |
| `STREAMING_SRT_UDP_PORT` | `8889` | Transcriber | SRT UDP port |
| `STREAMING_RTMP_TCP_PORT` | `1935` | Transcriber | RTMP TCP port |
| `STREAMING_WS_TCP_PORT` | `8080` | Transcriber / Scheduler **(next)** | WS port (also the bot ingest port the Scheduler mints) |
| `STREAMING_WS_ENDPOINT` | `transcriber-ws` | Transcriber / Scheduler **(next)** | WS path (also the bot ingest path) |
| `STREAMING_WS_SECURE` | `false` | Transcriber / API / Scheduler **(next)** | `wss` unless `false`; the Scheduler uses it for the bot URL scheme |
| `STREAMING_RTMP_SECURE` | `false` | Transcriber | `rtmps` unless `false` |
| `STREAMING_HEALTHCHECK_TCP` | `9999` | Transcriber | Healthcheck TCP port |
| `STREAMING_PROXY_SRT_HOST` | `false` | API | Public SRT host for built URLs (`false` disables) |
| `STREAMING_PROXY_RTMP_HOST` | `localhost` | API | Public RTMP host for built URLs |
| `STREAMING_PROXY_WS_HOST` | `localhost` | API | Public WS host for built URLs |
| `STREAMING_PROXY_SRT_UDP_PORT` | `8889` | API | Public SRT port |
| `STREAMING_PROXY_RTMP_TCP_PORT` | `1935` | API | Public RTMP port |
| `STREAMING_PROXY_WS_TCP_PORT` | `8080` | API | Public WS port |

> The chart points the Scheduler's `STREAMING_WS_BOT_HOST` / `_TCP_PORT` / `_ENDPOINT`
> / `_SECURE` at the in-cluster transcriber Service over plain `ws`
> (`{release}-linto-live-session-transcriber:8080/transcriber-ws`).

## Database (Session API, Scheduler, migration)

| Variable | Default | Secret | Role |
|---|---|---|---|
| `DB_HOST` | `localhost` | no | PostgreSQL host (chart: `{release}-postgres`) |
| `DB_PORT` | `5432` | no | PostgreSQL port |
| `DB_USER` | `postgres` | no | DB user (chart: `session_user`) |
| `DB_PASSWORD` | `secret` | **yes** | DB password (chart: from Secret `postgres-password`) |
| `DB_NAME` | `postgres` | no | DB name (chart: `session_DB`) |

## ASR (Transcriber) + stop draining

| Variable | Default | Role |
|---|---|---|
| `TRANSCRIBER_BOT_NAME` | `bot` | Speaker label for the bot's audio |
| `TRANSCRIBER_RESET_MESSAGE` | `"Channel reset."` | Message on channel reset |
| `ASR_STOP_FLUSH_TIMEOUT_MS` **(next)** | `3000` | Max wait for the ASR provider to flush pending finals at stop |
| `ASR_STOP_SETTLE_MS` **(next)** | `300` | Grace after flush for straggler SDK callbacks |
| `ASR_AVAILABLE_TRANSLATIONS_MICROSOFT` | `ar,eu,…,cy` | Discrete translation targets for Microsoft |
| `ASR_HAS_DIARIZATION_MICROSOFT` | `true` | Microsoft diarization capability |
| `ASR_AVAILABLE_TRANSLATIONS_AMAZON` | _(empty)_ | Amazon translation targets |
| `ASR_HAS_DIARIZATION_AMAZON` | `true` | Amazon diarization capability |
| `ASR_AVAILABLE_TRANSLATIONS_OPENAI_STREAMING` | _(empty)_ | OpenAI Streaming translation targets |
| `ASR_HAS_DIARIZATION_OPENAI_STREAMING` | `false` | OpenAI Streaming diarization capability |
| `ASR_AVAILABLE_TRANSLATIONS_VOXSTRAL` | _(empty)_ | Voxstral translation targets |
| `ASR_HAS_DIARIZATION_VOXSTRAL` | `false` | Voxstral diarization capability |
| `ASR_AVAILABLE_TRANSLATIONS_GOOGLE` **(next)** | _(unset)_ | Dynamic `ASR_AVAILABLE_TRANSLATIONS_<TYPE>` for the new Google ASR provider |
| `ASR_HAS_DIARIZATION_GOOGLE` **(next)** | _(unset)_ | Dynamic `ASR_HAS_DIARIZATION_<TYPE>` for the Google ASR provider |

> `ASR_AVAILABLE_TRANSLATIONS_<TYPE>` / `ASR_HAS_DIARIZATION_<TYPE>` are read
> dynamically per provider type. The Google provider reads its credentials from the
> transcriber-profile DB config (decrypted with `SECURITY_CRYPT_KEY`), **not** from an
> env var — no new `GOOGLE_*` secret.

`SESSION_STOP_FLUSH_TIMEOUT_MS` **(next)** (`10000`) belongs to the **Session API**:
max wait in `PUT /sessions/:id/stop?waitFinal=true` for every channel to deactivate
before reading captions as-is.

## MQTT broker (all services)

| Variable | Default | Secret | Role |
|---|---|---|---|
| `BROKER_HOST` | `localhost` | no | Broker host (chart: `{release}-broker`) |
| `BROKER_PORT` | `1883` | no | Broker port |
| `BROKER_USERNAME` | _(empty)_ | yes¹ | Auth username (empty = anonymous) |
| `BROKER_PASSWORD` | _(empty)_ | **yes**¹ | Auth password |
| `BROKER_KEEPALIVE` | `60` | no | MQTT keepalive (s) |
| `BROKER_PROTOCOL` | `mqtt` | no | `mqtt` or `mqtts` |
| `BROKER_USE_TLS` | `false` | no | Enable TLS (switches to `mqtts`) |
| `BROKER_CA_FILEPATH` | _(empty)_ | no | CA cert path (custom/self-signed) |
| `BROKER_CERT_FILEPATH` | _(empty)_ | no | Client cert path (mutual TLS) |
| `BROKER_KEY_FILEPATH` | _(empty)_ | yes¹ | Client private key path (mutual TLS) |
| `BROKER_REJECT_UNAUTHORIZED` | `true` | no | Reject untrusted broker certs (`false` for self-signed) |

¹ Empty by default — the chart's Mosquitto runs with no auth. No Secret key exists for
these today; if broker auth/mTLS is enabled later, follow the existing file-mount /
secret pattern (none is introduced for BotService).

## Session API

| Variable | Default | Role |
|---|---|---|
| `SESSION_API_HOST` | `http://localhost:8000` | Host used by the Swagger doc to call the API |
| `SESSION_API_WEBSERVER_HTTP_PORT` | `8000` | API HTTP port (chart: `80`) |

## Translator (chart values, not `.envdefault`)

The Python translator is configured from `values.translator.env`.

`values.translator.instances` (profile field `translator_instances`) deploys several
translators, one Deployment per instance with one replica, e.g. two TranslateGemma
servers side by side:

```yaml
translator:
  instances:
    gemma-a:
      env: {TRANSLATOR_TYPE: gemma, TRANSLATEGEMMA_ENDPOINT: "http://vllm-a:8000"}
    gemma-b:
      env: {TRANSLATOR_TYPE: gemma, TRANSLATEGEMMA_ENDPOINT: "http://vllm-b:8000"}
```

The key is a DNS label of at most 52 characters (the chart labels the instance
`translator-<key>`, and a label value is limited to 63 characters). It becomes the
instance `TRANSLATOR_NAME`; its `env` is set on the container and overrides
`values.translator.env`. Without `instances`, a single
translator is deployed under `TRANSLATOR_NAME`. Translators always use the `Recreate`
strategy: two processes under the same name translate everything twice. `linto apply`
switches an existing translator to `Recreate` before upgrading; before a plain
`helm upgrade`, patch it (server-side apply refuses the change otherwise):

```bash
kubectl -n <namespace> patch deploy <release>-translator --type merge \
  -p '{"spec":{"strategy":{"type":"Recreate","rollingUpdate":null}}}'
```

| Variable | Default (chart) | Role |
|---|---|---|
| `TRANSLATOR_NAME` | `gemma` | Translator registration name (the instance key when `instances` is set) |
| `TRANSLATOR_TYPE` | _(the name)_ | Group of interchangeable instances |
| `TRANSLATOR_LANGUAGES` | _(the 24 EU languages)_ | Comma-separated target languages announced by the instance |
| `TRANSLATOR_CAPACITY` | _(unset)_ | Positive integer: declared weight of the instance, in (channel, target language) pairs |
| `TRANSLATION_PROVIDER` | `translategemma` | Backend provider |
| `TRANSLATEGEMMA_ENDPOINT` | _(empty)_ | TranslateGemma endpoint |
| `TRANSLATEGEMMA_MODEL` | `Infomaniak-AI/vllm-translategemma-4b-it` | Model id |
| `PARTIAL_DEBOUNCE_MS` | `300` | Debounce for partial re-translation |

## Secrets

| Secret key | Injected as | Services | Default |
|---|---|---|---|
| `postgres-password` | `DB_PASSWORD` | session-api, scheduler, postgres (+ migration init) | `randAlphaNum 16` (or `postgres.password`) |
| `crypt-key` | `SECURITY_CRYPT_KEY` | session-api, transcriber | `randAlphaNum 32` (or `sessionApi.env.SECURITY_CRYPT_KEY`) |
