# Skill: sge-publish-one-post

Publica UN post respetando kill-switch, best-hours y los límites de cada plataforma.

## Flujo
1. Ejecutar `python3 scripts/hourly_tick.py`. Es la única vía para publicar.
2. Si responde `BLOCKED`, parar. La aprobación (`--approve ID`) la da una persona en su terminal, nunca el agente.
3. QA: imagen 16:9, copy ≤280 (X), fuente real, dedupe a 7 días.
4. Publicar exactamente el `BODY` mostrado vía conector OAuth; registrar el `external_id`.
5. Commit + push; avisar por Slack/Telegram.

## Kill-switch
- `auto_publish=false` → solo encolar, NUNCA publicar.

> Personalízalo: redes, límites de caracteres y ventana de publicación.