# PowerPulse Gen 1 for EcoFlow — Homey app

Unofficial [Homey](https://homey.app) app for the original **EcoFlow PowerPulse (Gen 1)** EV charger.
Not compatible with PowerPulse 2 / 2X (different, protobuf-based protocol).

> Not made by, endorsed by or affiliated with EcoFlow.

## Features

- Log in with your EcoFlow **app** account (e-mail + password), pick your chargers
- Live values: status, charging, car connected, power (W), current (A), voltage (V),
  session energy (kWh), session cost, current limit (A), charger temperature
- Flow cards
  - Triggers: **Charging started**, **Charging stopped** (tokens: session energy, session cost)
  - Conditions: **Is charging**, **Car is connected**
  - Actions: **Start charging**, **Stop charging**, **Set charging current** (6–16 A),
    **Charge at full speed**, **Turn plug & charge on/off**, **Turn indicator light on/off**
- Device controls: charging on/off, charging mode, current limit slider, plug & charge, indicator light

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
| `cpStaRpt` | `status` | 1 = no car, 3 = charging, 5 = car connected, not charging, 6 = finishing |
| `cpChargingParameterRpt` | `evConnectStatus` | 1 = car connected |
| | `temperature` | 0.1 °C |
| `cpChargingModeRpt` | `chgCurrent` | current limit, A |

Commands are published to `/app/<userId>/<sn>/thing/property/set` (reply on `set_reply`, matched by `id`):

```json
{"id": "<random>", "version": "1.0", "from": "Android", "operateType": "OCPP", "moduleType": 0, "isMatter": 0,
 "params": {"action": "DataTransfer",
            "pdata": {"vendorId": "EF-A", "messageId": "cpChargingModeCtrlInfo",
                      "data": {"cmdMode": 1, "chargingMode": 1, "chgCurrent": 10}}}}
```

| Command | `action` | `pdata` |
|---|---|---|
| Charging mode / current | `DataTransfer` | `messageId: cpChargingModeCtrlInfo`, data `chargingMode` (0 = full, 1 = custom), `chgCurrent` (A) |
| Plug & charge | `DataTransfer` | `messageId: pnpCtrlInfo`, data `enabled` 0/1 |
| Indicator light | `DataTransfer` | `messageId: indicatorLightSwitchCtrlInfo`, data `enabled` 0/1 |
| Start charging | `RemoteStartTransaction` | `connectorId`, `idTag` (timestamp + random) |
| Stop charging | `RemoteStopTransaction` | `transactionId` (from `meterValuesRpt`) |

This is an unofficial API and may change without notice.

## OCPP

Internally the PowerPulse Gen 1 speaks OCPP 1.6 to EcoFlow's own cloud (BootNotification, status,
MeterValues, Start/StopTransaction, DataTransfer with vendorId `EF-A`), but unlike the PowerPulse 2
it offers no setting to connect to a third-party OCPP backend.

## Images

The illustrations are original artwork, generated with `python3 scripts/make_images.py`.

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
