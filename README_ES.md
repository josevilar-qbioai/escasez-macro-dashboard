# ⚡ Tesis Escasez y Resiliencia — Dashboard

🌐 **Language / Idioma:** [English](README.md) | Español

**[→ Ver el dashboard en vivo](https://josevilar-qbioai.github.io/escasez-macro-dashboard/)**

Dashboard de validación macro de la tesis de inversión *Cartera Escasez y Resiliencia*, actualizado automáticamente con datos de Yahoo Finance.

---

## Qué muestra

### ⚡ Score ESCASEZ
Indicador compuesto 0–100% calculado a partir de **12 señales binarias** agrupadas por pilar de la tesis. Mide en tiempo real si el entorno macro es favorable a la hipótesis de inversión.

| Estado | Score | Significado |
|--------|-------|-------------|
| 🟢 TESIS EN MARCHA | ≥ 65% | Todos los pilares alineados |
| 🟡 SEÑALES MIXTAS | 40–64% | Entorno parcialmente favorable |
| 🔴 TESIS DÉBIL | < 40% | Modo defensivo |

### 🔴🟢 Correlación SOX / Cobre
Detector de cambio de paradigma tecnológico. Compara el momentum mensual de los semiconductores (SOX) con el del cobre:

| Estado | Condición | Acción |
|--------|-----------|--------|
| 🟢 ERA DE CONSTRUCCIÓN | SOX ↑ y Cobre ↑ | Tesis completa en marcha |
| 🔴 DIVERGENCIA · ALERTA | SOX ↑ / Cobre ↓ | La IA miniaturiza — reducir metales |
| 🟡 ESCASEZ FÍSICA | SOX ↓ / Cobre ↑ | Metales fuertes, esperar rebote SOX |
| 🔴 CONTRACCIÓN | SOX ↓ y Cobre ↓ | Modo defensivo |

### 📊 Señales por pilar

**Autoreplicación IA**
- 📡 SOX Semiconductores — proxy K y γ, capex IA adelantado
- 💻 NASDAQ Tech — momentum tecnológico global
- 🤖 ROBO Robótica — Ola 2: automatización física
- ⚛ QTUM Computación Cuántica — Ola 3/4: post-silicio

**Escasez Digital**
- ₿ BTC momentum — reserva de valor programada
- ₿ BTC vs NASDAQ — fuerza relativa del bitcoin

**Energía / Grid**
- ⚛️ Uranio (Cameco) — energía firme 24/7 para IA
- ⚡ XLU Utilities — PPAs con hyperscalers

**Escasez Física**
- 🟠 Cobre — electrificación y robótica
- 🥇 Oro — refugio ante devaluación fiat

**Resiliencia**
- 📈 Spread 10Y−13W — salud de la curva de tipos
- 😰 VIX — volatilidad implícita del mercado

---

## Modelo matemático

```
V(t) = Capital × (1+r)ᵗ × Φ_L(t) / Φ_L(0)

Φ_L(t) = 1 + K / (1 + e^(−γ·(t−t₀)))
```

Donde `Φ_L(t)` es la función logística de adopción tecnológica que captura la aceleración no lineal del crecimiento cuando la IA entra en fase de autorreplicación.

---

## Serie histórica

`historico/macro_snapshot.json` guarda solo la foto del día: cada ejecución pisa la anterior. Para poder medir algo, el generador acumula además una fila por día en **`historico/serie.jsonl`** (una línea JSON por fecha de dato, no por ejecución; si el mismo día se vuelve a correr, la fila se reemplaza).

Cada fila lleva la fecha del dato, el Score, el estado del detector SOX/Cobre, las 12 señales, el valor y la variación mensual de cada indicador, y qué fuentes no respondieron. Es lo que hace falta para el backtesting del score, para fechar los estados del detector y para calibrar K y t₀.

```bash
python3 -c "import json; [print(json.loads(l)['fecha_dato'], json.loads(l)['score_pct']) for l in open('historico/serie.jsonl')]"
```

## Avisos de datos

El flujo lleva `continue-on-error`, así que una fuente caída no rompe la ejecución. Para que eso no pase inadvertido, el dashboard muestra la antigüedad del dato junto a la fecha y, cuando procede, un aviso:

- **Dato con más de 4 días** — probable parada del flujo diario. GitHub desactiva las tareas programadas tras 60 días sin actividad en el repositorio.
- **Fuentes que no respondieron** — Yahoo Finance, FRED, LME/Westmetall o Yellowcake, con las claves que faltan. Las señales que dependen de esas fuentes no son fiables ese día.

## Actualización

El dashboard se regenera automáticamente con cada push mediante GitHub Actions. Los datos macro se descargan de Yahoo Finance.

---

*Jose Vilar · UOC Data Science · 2026*
