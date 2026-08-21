# Hermes Home Assistant Assist Bridge

A deliberately small, public fork of `rusty4444/hermes-voice-ha-integration`.

It makes **Hermes selectable as a Home Assistant Assist conversation agent** while leaving wake-word detection, microphone input, STT, TTS, and speaker playback to Home Assistant and its ESPHome voice satellites.

## Scope

```text
ESPHome voice satellite
  → Home Assistant Assist pipeline (wake word / STT)
  → Hermes Assist conversation agent
  → authenticated WebSocket bridge
  → Hermes response
  → Home Assistant TTS
  → ESPHome speaker
```

Included:

- HACS custom integration with a Conversation Agent;
- one authenticated `assist_query` / `assist_response` WebSocket bridge;
- a Hermes plugin using Hermes' supported plugin LLM interface.

Intentionally excluded:

- local microphone, wake-word, STT, TTS, or `media_player` code;
- duplicate Home Assistant entity/service tools;
- entity state streaming, dashboard cards, add-on scaffolding, and service dispatch.

Hermes' existing Home Assistant tools remain the authority for smart-home actions. The first bridge milestone performs a concise Hermes LLM response; passing a request through Hermes' full tool-using agent loop is tracked as a separate compatibility milestone.

## Security model

The bridge does **not** start until its dedicated token exists. Set the secret on the Hermes host:

```bash
# ~/.hermes/.env — value must be a long random secret; never commit it.
HERMES_HA_ASSIST_TOKEN=replace-with-a-long-random-token
```

Configure the exact same value in the Home Assistant integration setup form. Keep this service LAN-only. If Home Assistant and Hermes are on separate hosts, expose only TCP `7860` inside the trusted LAN or behind a TLS reverse proxy.

## Install

### 1. Hermes plugin

Copy `plugins/ha_assist_bridge/` into Hermes' external plugin directory and enable it in Hermes. Configure the non-secret listener settings through the plugin configuration:

```yaml
plugins:
  entries:
    ha_assist_bridge:
      enabled: true
      settings:
        host: 0.0.0.0
        port: 7860
        path: /api/hermes/ws
```

Restart Hermes. The plugin listens at `ws://<hermes-host>:7860/api/hermes/ws` only when `HERMES_HA_ASSIST_TOKEN` is set.

### 2. Home Assistant HACS integration

In HACS, add this repository as a **Custom repository** of type **Integration**:

```text
https://github.com/liudger/hermes-voice-ha-integration
```

Install it, restart Home Assistant, then add **Hermes Assist Bridge** under **Settings → Devices & services**. Enter the Hermes bridge base URL and the same shared token.

Finally select **Hermes** as the conversation agent for a Voice Assistant in **Settings → Voice assistants**.

## Development

```bash
PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest tests/ -q
```

The focused tests prove the request/response correlation and ensure the distribution cannot accidentally grow another local audio stack or duplicate HA tool provider.

## Upstream

This is a fork of [rusty4444/hermes-voice-ha-integration](https://github.com/rusty4444/hermes-voice-ha-integration), retained as the `upstream` git remote. Upstream's MIT license applies; this fork preserves the original copyright and license notices.
