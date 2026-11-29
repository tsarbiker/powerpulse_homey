'use strict';

const Homey = require('homey');
const { login, listDevices, POWERPULSE_PRODUCT_TYPE } = require('../../lib/EcoflowConnection');

class PowerPulseDriver extends Homey.Driver {

  async onInit() {
    this.homey.flow.getConditionCard('is_charging')
      .registerRunListener(async ({ device }) => device.getCapabilityValue('evcharger_charging') === true);
    this.homey.flow.getConditionCard('car_connected')
      .registerRunListener(async ({ device }) => device.getCapabilityValue('ev_connected') === true);

    const action = (id, fn) => this.homey.flow.getActionCard(id).registerRunListener(fn);
    action('start_charging', ({ device }) => device.setCharging(true));
    action('stop_charging', ({ device }) => device.setCharging(false));
    action('set_current_limit', ({ device, current }) => device.setCurrentLimit(current));
    action('set_full_speed', ({ device }) => device.setChargingMode('full'));
    action('set_plug_and_charge', ({ device, state }) => device.setPlugAndCharge(state === 'on'));
    action('set_indicator_light', ({ device, state }) => device.setIndicatorLight(state === 'on'));
  }

  async _login(username, password) {
    const email = (username || '').trim();
    if (!email || !password) throw new Error(this.homey.__('pair.missing_credentials'));
    try {
      const auth = await login(email, password);
      return { email, password, ...auth };
    } catch (err) {
      throw new Error(this.homey.__('pair.login_failed', { message: err.message }));
    }
  }

  async onPair(session) {
    let account = null;

    session.setHandler('login', async ({ username, password }) => {
      account = await this._login(username, password);
      return true;
    });

    session.setHandler('list_devices', async () => {
      if (!account) throw new Error(this.homey.__('pair.missing_credentials'));
      const devices = await listDevices(account.host, account.token);
      return devices
        .filter((d) => d.productType === POWERPULSE_PRODUCT_TYPE)
        .map((d) => ({
          name: d.name || `PowerPulse ${d.sn.slice(-4)}`,
          data: { id: d.sn },
          store: { email: account.email, password: account.password, host: account.host },
        }));
    });
  }

  async onRepair(session, device) {
    session.setHandler('login', async ({ username, password }) => {
      const account = await this._login(username, password);
      await device.setStoreValue('email', account.email);
      await device.setStoreValue('password', account.password);
      await device.setStoreValue('host', account.host);
      await device.reconnect();
      return true;
    });
  }

}

module.exports = PowerPulseDriver;
