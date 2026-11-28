'use strict';

const Homey = require('homey');

const SNAPSHOT_INTERVAL_MS = 5 * 60 * 1000;

// cpStaRpt.status values seen so far (others are shown as "Status <n>")
const STATUS_CHARGING = 3;
const STATUS_KEYS = { 1: 'available', 3: 'charging', 5: 'connected' };

class PowerPulseDevice extends Homey.Device {

  async onInit() {
    this.sn = this.getData().id;
    const charging = this.getCapabilityValue('charging');
    this._charging = typeof charging === 'boolean' ? charging : null;

    this._onReport = (sn, name, params) => {
      if (sn === this.sn) this._handleReport(name, params).catch(this.error);
    };
    this._onOnline = () => {
      this.setAvailable().catch(this.error);
      // Some chargers ignore the first snapshot request: ask again if no status arrived.
      this._gotStatus = false;
      this.homey.clearTimeout(this._retryTimer);
      this._retryTimer = this.homey.setTimeout(() => {
        if (!this._gotStatus && this.conn) this.conn.requestSnapshot(this.sn);
      }, 20000);
    };
    this._onOffline = () => this.setUnavailable(this.homey.__('device.offline')).catch(this.error);
    this._onLoginFailed = (err) => this.setUnavailable(this.homey.__('device.login_failed', { message: err.message })).catch(this.error);

    this._attach();
    this._snapshotTimer = this.homey.setInterval(() => {
      if (this.conn) this.conn.requestSnapshot(this.sn);
    }, SNAPSHOT_INTERVAL_MS);
  }

  _attach() {
    const { email, password, host } = this.getStore();
    this._email = email;
    this.conn = this.homey.app.acquireConnection({ email, password, host });
    this.conn.on('report', this._onReport);
    this.conn.on('online', this._onOnline);
    this.conn.on('offline', this._onOffline);
    this.conn.on('loginFailed', this._onLoginFailed);
    this.conn.watch(this.sn);
    if (this.conn.connected) this._onOnline();
  }

  _detach() {
    if (!this.conn) return;
    this.conn.off('report', this._onReport);
    this.conn.off('online', this._onOnline);
    this.conn.off('offline', this._onOffline);
    this.conn.off('loginFailed', this._onLoginFailed);
    this.conn.unwatch(this.sn);
    this.homey.app.releaseConnection(this._email);
    this.conn = null;
  }

  /** Called after repair (new credentials). */
  async reconnect() {
    this._detach();
    this._attach();
  }

  async _set(capability, value) {
    if (value === undefined || value === null || Number.isNaN(value)) return;
    if (!this.hasCapability(capability)) return;
    if (this.getCapabilityValue(capability) !== value) await this.setCapabilityValue(capability, value);
  }

  async _handleReport(name, p) {
    switch (name) {
      case 'meterValuesRpt': {
        // When not charging the meter may still hold the last readings: keep power at 0 then.
        if (this._charging !== false) {
          await this._set('measure_power', num(p.chargingPower));
          await this._set('measure_current', num(p.chargingCurrent));
        }
        await this._set('measure_voltage', scale(p.chargingVoltage, 10));
        await this._set('session_energy', scale(p.totalCharge, 1000));
        await this._set('session_cost', num(p.chargeBill));
        if (p.monetaryUnit && p.monetaryUnit !== this.getStoreValue('currency')) {
          await this.setStoreValue('currency', p.monetaryUnit);
          await this.setCapabilityOptions('session_cost', { units: { en: p.monetaryUnit } }).catch(this.error);
        }
        break;
      }
      case 'cpStaRpt': {
        const status = num(p.status);
        if (status === undefined) break;
        this._gotStatus = true;
        const key = STATUS_KEYS[status];
        await this._set('charger_status', key ? this.homey.__(`status.${key}`) : `Status ${status}`);
        await this._setCharging(status === STATUS_CHARGING);
        break;
      }
      case 'cpChargingParameterRpt':
        if (p.evConnectStatus !== undefined) await this._set('ev_connected', p.evConnectStatus === 1);
        await this._set('measure_temperature', scale(p.temperature, 10));
        break;
      case 'cpChargingModeRpt':
        await this._set('charge_current_limit', num(p.chgCurrent));
        break;
      default:
        break;
    }
  }

  async _setCharging(charging) {
    const previous = this._charging;
    this._charging = charging;
    await this._set('charging', charging);
    if (!charging) {
      await this._set('measure_power', 0);
      await this._set('measure_current', 0);
    }
    if (previous === null || previous === charging) return;

    if (charging) {
      this.log('Charging started');
      await this.homey.flow.getDeviceTriggerCard('charging_started').trigger(this, {}, {});
    } else {
      this.log('Charging stopped');
      await this.homey.flow.getDeviceTriggerCard('charging_stopped').trigger(this, {
        session_energy: this.getCapabilityValue('session_energy') || 0,
        session_cost: this.getCapabilityValue('session_cost') || 0,
      }, {});
    }
  }

  async onUninit() {
    this.homey.clearInterval(this._snapshotTimer);
    this.homey.clearTimeout(this._retryTimer);
    this._detach();
  }

  async onDeleted() {
    await this.onUninit();
  }

}

function num(v) {
  const n = Number(v);
  return v === undefined || v === null || Number.isNaN(n) ? undefined : n;
}

function scale(v, divisor) {
  const n = num(v);
  return n === undefined ? undefined : Math.round((n / divisor) * 100) / 100;
}

module.exports = PowerPulseDevice;
