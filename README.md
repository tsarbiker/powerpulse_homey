# PowerPulse Gen1 EcoFlow — Homey app

Unofficial [Homey](https://homey.app) app for the original **EcoFlow PowerPulse (Gen 1)** EV charger.
Not compatible with PowerPulse 2 / 2X. Requires Homey 12.4.5 or newer.

> Not made by, endorsed by or affiliated with EcoFlow. "EcoFlow" and "PowerPulse" are trademarks of
> their respective owner and are used only to describe which device this app works with.

## Features

- Log in with your EcoFlow **app** account (e-mail + password), pick your chargers
- Live values: status, charging, car connected, power (W), current (A), voltage (V),
  session energy (kWh), session cost, current limit (A), charger temperature
- Shows up in **Homey Energy** as an EV charger, with a lifetime counter of the energy charged (kWh)
- Flow cards
  - Homey's standard EV charger cards: **Started charging**, **Stopped charging**, **Is charging**,
    **Start charging**, **Stop charging**, **The EV charger charging state changed / is**
  - Trigger: **Charging session ended** (tokens: session energy, session cost)
  - Condition: **Car is connected**
  - Actions: **Set charging current** (6–16 A), **Charge at full speed**,
    **Turn plug & charge on/off**, **Turn indicator light on/off**
- Device controls: charging on/off, charging mode, current limit slider, plug & charge, indicator light

The app connects to the EcoFlow cloud with your EcoFlow app account, the same way the EcoFlow app does.

## Disclaimer

This app is provided "as is", without warranty of any kind (see [LICENSE](LICENSE)). Use it at your own risk.

- It relies on EcoFlow's cloud service, which is not officially available to third-party apps.
  EcoFlow can change or block it at any time, and the app may then stop working without notice.
- The app can start and stop charging and change the charging current. Do not rely on it as the
  only way to make sure your car is charged; check your charger in the EcoFlow app when it matters.
- The author is not responsible for any damage, cost, missed charging, or consequences for your
  EcoFlow account resulting from the use of this app.

## Privacy

- Your EcoFlow e-mail address and password are stored **only on your own Homey**, and are sent
  **only to EcoFlow's servers** to log in, exactly like the EcoFlow app does.
- Charger data is received from EcoFlow's servers and stays on your Homey.
- The author does not run any server and does not receive, collect or share any of your data.
- Removing the app or its devices from Homey deletes the stored credentials.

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
