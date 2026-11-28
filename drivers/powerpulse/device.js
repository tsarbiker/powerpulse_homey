'use strict';

const Homey = require('homey');

const SNAPSHOT_INTERVAL_MS = 5 * 60 * 1000;

// cpStaRpt.status values seen so far (others are shown as "Status <n>")
const STATUS_CHARGING = 3;
const STATUS_KEYS = {
  1: 'available', 3: 'charging', 5: 'connected', 6: 'finishing',
};

const MODE_FULL = 0; // full speed (charger maximum)
const MODE_CUSTOM = 1; // custom current limit
const MIN_CURRENT = 6;
const MAX_CURRENT = 16;

class PowerPulseDevice extends Homey.Device {

  async onInit() {
    this.sn = this.getData().id;
    await this._migrateCapabilities();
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

    this.registerCapabilityListener('charging', (value) => this.setCharging(value));
    this.registerCapabilityListener('charge_current_limit', (value) => this.setCurrentLimit(value));
    this.registerCapabilityListener('charging_mode', (value) => this.setChargingMode(value));
    this.registerCapabilityListener('indicator_light', (value) => this.setIndicatorLight(value));
    this.registerCapabilityListener('plug_and_charge', (value) => this.setPlugAndCharge(value));

    this._attach();
    this._snapshotTimer = this.homey.setInterval(() => {
      if (this.conn) this.conn.requestSnapshot(this.sn);
    }, SNAPSHOT_INTERVAL_MS);
  }

  /** Devices paired with v1.0.0 lack the control capabilities. */
  async _migrateCapabilities() {
    for (const cap of ['charging_mode', 'indicator_light', 'plug_and_charge']) {
      if (!this.hasCapability(cap)) await this.addCapability(cap).catch(this.error);
    }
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

  // ------------------------------------------------------------------ controls

  _requireConnection() {
    if (!this.conn) throw new Error(this.homey.__('device.offline'));
    return this.conn;
  }

  async setCharging(on) {
    const conn = this._requireConnection();
    if (on) {
      if (this.getCapabilityValue('ev_connected') === false) throw new Error(this.homey.__('control.no_car'));
      const rand = 100 + Math.floor(Math.random() * 900);
      await conn.sendCommand(this.sn, 'RemoteStartTransaction', {
        connectorId: this._connectorId || 1,
        idTag: `${Date.now()}${rand}`,
      });
    } else {
      await conn.sendCommand(this.sn, 'RemoteStopTransaction', {
        transactionId: this._transactionId || 1,
      });
    }
  }

  async setCurrentLimit(amps) {
    const value = Math.round(Math.min(MAX_CURRENT, Math.max(MIN_CURRENT, Number(amps))));
    await this._requireConnection().sendDataTransfer(this.sn, 'cpChargingModeCtrlInfo', {
      chargingMode: MODE_CUSTOM, chgCurrent: value,
    });
  }

  async setChargingMode(mode) {
    const custom = mode === 'custom';
    const current = custom ? (this.getCapabilityValue('charge_current_limit') || MAX_CURRENT) : MAX_CURRENT;
    await this._requireConnection().sendDataTransfer(this.sn, 'cpChargingModeCtrlInfo', {
      chargingMode: custom ? MODE_CUSTOM : MODE_FULL, chgCurrent: current,
    });
  }

  async setIndicatorLight(on) {
    await this._requireConnection().sendDataTransfer(this.sn, 'indicatorLightSwitchCtrlInfo', { enabled: on ? 1 : 0 });
  }

  async setPlugAndCharge(on) {
    await this._requireConnection().sendDataTransfer(this.sn, 'pnpCtrlInfo', { enabled: on ? 1 : 0 });
  }

  // ------------------------------------------------------------------ reports

  async _set(capability, value) {
    if (value === undefined || value === null || Number.isNaN(value)) return;
    if (!this.hasCapability(capability)) return;
    if (this.getCapabilityValue(capability) !== value) await this.setCapabilityValue(capability, value);
  }

  async _handleReport(name, p) {
    switch (name) {
      case 'meterValuesRpt': {
        if (p.transactionId) this._transactionId = p.transactionId;
        // When not charging the meter may still hold the last readings: keep power at 0 then.
        if (this._charging !== false) {
          await this._set('measure_power', num(p.chargingPower));
          await this._set('measure_current', num(p.chargingCurrent));
        }
        await this._set('measure_voltage', scale(p.chargingVoltage, 10));
        await this._set('session_energy', scale(p.totalCharge, 1000));
        await this._set('session_cost', num(p.chargeBill));
        await this._setCurrency(p.monetaryUnit);
        break;
      }
      case 'cpChargingSummaryDataRpt':
        // Sent when a session ends, just before the status changes.
        await this._set('session_energy', scale(p.capacity, 1000));
        await this._set('session_cost', num(p.chargeBill));
        await this._setCurrency(p.monetaryUnit);
        break;
      case 'cpStaRpt': {
        if (p.connectorId) this._connectorId = p.connectorId;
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
        if (p.chargingMode !== undefined) await this._set('charging_mode', p.chargingMode === MODE_CUSTOM ? 'custom' : 'full');
        await this._set('charge_current_limit', num(p.chgCurrent));
        break;
      case 'indicatorLightSwitchRpt':
        if (p.enabled !== undefined) await this._set('indicator_light', p.enabled === 1);
        break;
      case 'pnpSwitchRpt':
        if (p.enabled !== undefined) await this._set('plug_and_charge', p.enabled === 1);
        break;
      default:
        break;
    }
  }

  async _setCurrency(unit) {
    if (!unit || unit === this.getStoreValue('currency')) return;
    await this.setStoreValue('currency', unit);
    await this.setCapabilityOptions('session_cost', { units: { en: unit } }).catch(this.error);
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
