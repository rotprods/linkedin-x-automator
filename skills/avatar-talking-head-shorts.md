# Skill: avatar-talking-head-shorts

Produce un short 9:16 del avatar del canal hablando con la voz clonada, usando solo activos nativos.

## Cuándo se aplica
Al hacer un video vertical talking-head del avatar/presentador del canal.

## Flujo
1. **Imagen canónica** del avatar (plano medio/pecho, boca cerrada, mirando a cámara).
2. **Voz en off** — clon del dueño (`{VOICE_ID}`), texto del guion.
3. **Video talking-head** — image-to-video con lip-sync (modelo barato).
4. **Subtítulos + QA** — quemados, sincronizados.
5. **Encolar.** Publicar solo tras la aprobación de una persona; en X y LinkedIn, mediante `scripts/hourly_tick.py`.

## Reglas de calidad
- Avatar consistente (mismo elemento, sin morfing).
- Boca se mueve natural; gestos sutiles.
- Coste máx por short: `{MAX_CREDITOS_SHORT}`.

## Coste referencia
- ~33 créditos por short (modelo de bajo coste).

> Personalízalo con tu avatar, voz y estilo.