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
const METER_VERSION = 2; // bump to reset the lifetime energy counter on start

class PowerPulseDevice extends Homey.Device {

  async onInit() {
    this.sn = this.getData().id;
    await this._migrateCapabilities();
    const charging = this.getCapabilityValue('evcharger_charging');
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

    this.registerCapabilityListener('evcharger_charging', (value) => this.setCharging(value));
    this.registerCapabilityListener('charge_current_limit', (value) => this.setCurrentLimit(value));
    this.registerCapabilityListener('charging_mode', (value) => this.setChargingMode(value));
    this.registerCapabilityListener('indicator_light', (value) => this.setIndicatorLight(value));
    this.registerCapabilityListener('plug_and_charge', (value) => this.setPlugAndCharge(value));

    this._attach();
    this._snapshotTimer = this.homey.setInterval(() => {
      if (this.conn) this.conn.requestSnapshot(this.sn);
    }, SNAPSHOT_INTERVAL_MS);
  }

  /** Devices paired with older versions lack some capabilities. */
  async _migrateCapabilities() {
    // v1.2.0: Homey EV charger class with the standard charging capabilities.
    if (this.getClass() !== 'evcharger') await this.setClass('evcharger').catch(this.error);
    if (!this.hasCapability('evcharger_charging')) {
      const wasCharging = this.hasCapability('charging') ? this.getCapabilityValue('charging') : null;
      await this.addCapability('evcharger_charging').catch(this.error);
      if (typeof wasCharging === 'boolean') await this.setCapabilityValue('evcharger_charging', wasCharging).catch(this.error);
    }
    if (this.hasCapability('charging')) await this.removeCapability('charging').catch(this.error);
    if (!this.hasCapability('evcharger_charging_state')) await this.addCapability('evcharger_charging_state').catch(this.error);
    for (const cap of ['charging_mode', 'indicator_light', 'plug_and_charge']) {
      if (!this.hasCapability(cap)) await this.addCapability(cap).catch(this.error);
    }
    if (!this.hasCapability('meter_power')) {
      await this.addCapability('meter_power').catch(this.error);
      await this.setCapabilityOptions('meter_power', { title: { en: 'Total energy charged' }, decimals: 2 }).catch(this.error);
    }
    if (this.getStoreValue('meterVersion') !== METER_VERSION) {
      // Start the lifetime counter at 0 and treat the session shown now as already counted,
      // so the next report of that same session does not add it again. Version 2 also resets
      // counters that a first build started at the running session's energy.
      await this.setStoreValue('meterTotal', 0);
      await this.setStoreValue('meterSession', this.getCapabilityValue('session_energy') || 0);
      await this.unsetStoreValue('meterTransaction');
      await this.setStoreValue('meterVersion', METER_VERSION);
      if (this.hasCapability('meter_power')) await this.setCapabilityValue('meter_power', 0).catch(this.error);
    }
  }

  /**
   * Homey Energy needs a kWh counter that never goes down, but the charger only reports the
   * energy of the current session. Add each session's increase to a lifetime total.
   * @param {number} sessionKwh energy of the current session
   * @param {boolean} sessionEnd true for the end-of-session summary (never starts a new session)
   * @param {string|number} [transactionId] id of the session the value belongs to, if known
   */
  async _accumulateEnergy(sessionKwh, sessionEnd = false, transactionId) {
    if (sessionKwh === undefined || sessionKwh < 0) return;
    const last = this.getStoreValue('meterSession') || 0;
    const lastTransaction = this.getStoreValue('meterTransaction');
    const txn = transactionId ? String(transactionId) : null;
    if (txn && txn !== lastTransaction) await this.setStoreValue('meterTransaction', txn);
    let delta;
    if (txn && lastTransaction && txn !== lastTransaction) {
      delta = sessionKwh; // a new session started from 0
    } else if (sessionKwh >= last) {
      delta = sessionKwh - last;
    } else if (sessionEnd) {
      return; // late or rounded summary of a session already counted
    } else {
      delta = sessionKwh; // the session counter reset: a new session started from 0
    }
    await this.setStoreValue('meterSession', sessionKwh);
    if (delta <= 0) return;
    const total = Math.round(((this.getStoreValue('meterTotal') || 0) + delta) * 1000) / 1000;
    await this.setStoreValue('meterTotal', total);
    await this._set('meter_power', total);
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
        await this._accumulateEnergy(scale(p.totalCharge, 1000), false, p.transactionId);
        await this._set('session_cost', num(p.chargeBill));
        await this._setCurrency(p.monetaryUnit);
        break;
      }
      case 'cpChargingSummaryDataRpt':
        // Sent when a session ends, just before the status changes.
        await this._set('session_energy', scale(p.capacity, 1000));
        await this._accumulateEnergy(scale(p.capacity, 1000), true);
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
        this._status = status;
        await this._setCharging(status === STATUS_CHARGING);
        await this._updateChargingState();
        break;
      }
      case 'cpChargingParameterRpt':
        if (p.evConnectStatus !== undefined) {
          await this._set('ev_connected', p.evConnectStatus === 1);
          await this._updateChargingState();
        }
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

  /** Homey's EV charger state, from the charging status and whether a car is plugged in. */
  async _updateChargingState() {
    let state;
    if (this._charging) state = 'plugged_in_charging';
    else if (this.getCapabilityValue('ev_connected') === true) state = 'plugged_in';
    else if (this.getCapabilityValue('ev_connected') === false || this._status === 1) state = 'plugged_out';
    if (state) await this._set('evcharger_charging_state', state);
  }

  async _setCurrency(unit) {
    if (!unit || unit === this.getStoreValue('currency')) return;
    await this.setStoreValue('currency', unit);
    await this.setCapabilityOptions('session_cost', { units: { en: unit } }).catch(this.error);
  }

  async _setCharging(charging) {
    const previous = this._charging;
    this._charging = charging;
    await this._set('evcharger_charging', charging);
    if (!charging) {
      await this._set('measure_power', 0);
      await this._set('measure_current', 0);
    }
    if (previous === null || previous === charging) return;

    if (charging) {
      this.log('Charging started');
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
