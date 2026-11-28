# PowerPulse for EcoFlow — Homey app

Unofficial [Homey](https://homey.app) app for the **EcoFlow PowerPulse (v1)** EV charger. Read-only.

> Not made by, endorsed by or affiliated with EcoFlow.

## Features

- Log in with your EcoFlow **app** account (e-mail + password), pick your chargers
- Live values: status, charging, car connected, power (W), current (A), voltage (V),
  session energy (kWh), session cost, current limit (A), charger temperature
- Flow cards
  - Triggers: **Charging started**, **Charging stopped** (tokens: session energy, session cost)
  - Conditions: **Is charging**, **Car is connected**

## How it works

The EcoFlow Developer API (IoT Open Platform) refuses PowerPulse devices (error `1006`),
so this app uses the same cloud channel as the EcoFlow mobile app:

1. `POST /auth/login` (app account) → token + user id
2. `GET /iot-service/user/device` → bound devices (PowerPulse = `productType` 90)
3. `GET /iot-auth/app/certification` → MQTT credentials
4. MQTT (TLS) subscribe `/app/device/property/<sn>`; request a full snapshot by publishing
   `latestQuotas` to `/app/<userId>/<sn>/thing/property/get`

PowerPulse v1 reports are plain JSON:

| Report | Field | Unit / meaning |
|---|---|---|
| `meterValuesRpt` | `chargingPower` | W |
| | `chargingCurrent` | A |
| | `chargingVoltage` | 0.1 V |
| | `totalCharge` | Wh, current session |
| | `chargeBill`, `monetaryUnit` | session cost |
| `cpStaRpt` | `status` | 1 = no car, 3 = charging, 5 = car connected, not charging |
| `cpChargingParameterRpt` | `evConnectStatus` | 1 = car connected |
| | `temperature` | 0.1 °C |
| `cpChargingModeRpt` | `chgCurrent` | current limit, A |

This is an unofficial API and may change without notice.

## Development

Requires Node.js 20+ and the Homey CLI.

```sh
npm install -g homey
npm install
homey login
homey app run          # run on your Homey Pro with live logs
homey app validate --level publish
homey app publish
```

## License

MIT
