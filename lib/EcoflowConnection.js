'use strict';

/*
 * Unofficial EcoFlow app-cloud client: login with the EcoFlow app account,
 * list bound devices, and receive live device reports over MQTT.
 */

const https = require('https');
const crypto = require('crypto');
const { EventEmitter } = require('events');
const mqtt = require('mqtt');

const API_HOSTS = ['https://api-e.ecoflow.com', 'https://api.ecoflow.com', 'https://api-a.ecoflow.com'];
const POWERPULSE_PRODUCT_TYPE = 90;
const RETRY_MS = [30e3, 60e3, 120e3, 300e3, 600e3];

function request(url, { method = 'GET', token, body } = {}) {
  return new Promise((resolve, reject) => {
    const data = body ? JSON.stringify(body) : null;
    const headers = { 'Content-Type': 'application/json', lang: 'en_US' };
    if (token) headers.Authorization = `Bearer ${token}`;
    if (data) headers['Content-Length'] = Buffer.byteLength(data);

    const req = https.request(url, { method, headers, timeout: 20000 }, (res) => {
      let raw = '';
      res.setEncoding('utf8');
      res.on('data', (chunk) => { raw += chunk; });
      res.on('end', () => {
        let json;
        try {
          json = JSON.parse(raw);
        } catch (err) {
          const httpErr = new Error(`EcoFlow returned HTTP ${res.statusCode}`);
          httpErr.code = res.statusCode;
          reject(httpErr);
          return;
        }
        if (String(json.code) !== '0') {
          const err = new Error(json.message || `EcoFlow error ${json.code}`);
          err.code = json.code;
          reject(err);
          return;
        }
        resolve(json.data);
      });
    });
    req.on('timeout', () => req.destroy(new Error('EcoFlow request timed out')));
    req.on('error', reject);
    if (data) req.write(data);
    req.end();
  });
}

/** Log in with the EcoFlow app account. Tries the EU host first unless one is given. */
async function login(email, password, host) {
  const hosts = host ? [host] : API_HOSTS;
  let lastErr;
  for (const h of hosts) {
    try {
      const data = await request(`${h}/auth/login`, {
        method: 'POST',
        body: {
          email,
          password: Buffer.from(password, 'utf8').toString('base64'),
          scene: 'IOT_APP',
          userType: 'ECOFLOW',
        },
      });
      return { host: h, token: data.token, userId: String(data.user.userId) };
    } catch (err) {
      lastErr = err;
    }
  }
  throw lastErr;
}

/** Devices bound to the account: [{ sn, name, productType, online }] */
async function listDevices(host, token) {
  const data = await request(`${host}/iot-service/user/device`, { token });
  const bound = (data && data.bound) || {};
  return Object.entries(bound).map(([sn, d]) => ({
    sn,
    name: d.deviceName,
    productType: d.productType,
    online: d.online === 1,
  }));
}

/**
 * One MQTT connection per EcoFlow account, shared by all devices of that account.
 * Events: 'online', 'offline', 'report' (sn, reportName, params), 'loginFailed' (err)
 */
class EcoflowConnection extends EventEmitter {

  constructor({ email, password, host, log }) {
    super();
    this.setMaxListeners(50);
    this.email = email;
    this.password = password;
    this.host = host;
    this.log = log || (() => {});
    this.serials = new Set();
    this.connected = false;
    this.closed = false;
    this.client = null;
    this.userId = null;
    this._reconnects = 0;
    this._retryIndex = 0;
    this._retryTimer = null;
    this._pending = new Map(); // command id -> reply callback
    this.ready = this._start();
  }

  async _start() {
    clearTimeout(this._retryTimer);
    try {
      await this._connect();
      this._retryIndex = 0;
    } catch (err) {
      this.log(`EcoFlow connect failed: ${err.message}`);
      this.emit('loginFailed', err);
      this._scheduleRetry();
      throw err;
    }
  }

  _scheduleRetry() {
    if (this.closed) return;
    const delay = RETRY_MS[Math.min(this._retryIndex++, RETRY_MS.length - 1)];
    clearTimeout(this._retryTimer);
    this._retryTimer = setTimeout(() => { this.ready = this._start(); this.ready.catch(() => {}); }, delay);
  }

  async _connect() {
    const auth = await login(this.email, this.password, this.host);
    this.host = auth.host;
    this.userId = auth.userId;
    this.token = auth.token;
    const cert = await request(`${auth.host}/iot-auth/app/certification`, { token: auth.token });
    if (this.closed) return;

    this._endClient();
    const client = mqtt.connect(`mqtts://${cert.url}:${cert.port}`, {
      clientId: `ANDROID_${crypto.randomUUID().toUpperCase()}_${auth.userId}`,
      username: cert.certificateAccount,
      password: cert.certificatePassword,
      protocolVersion: 4,
      keepalive: 60,
      reconnectPeriod: 15000,
      connectTimeout: 30000,
    });
    this.client = client;

    client.on('connect', () => {
      this.log('EcoFlow MQTT connected');
      this._reconnects = 0;
      this.connected = true;
      for (const sn of this.serials) this._subscribe(sn);
      this.emit('online');
    });
    client.on('close', () => {
      if (this.connected) {
        this.connected = false;
        this.emit('offline');
      }
    });
    client.on('reconnect', () => {
      // MQTT credentials can expire: after a few failed reconnects, log in again.
      if (++this._reconnects >= 4 && !this.closed) {
        this.log('EcoFlow MQTT keeps failing, refreshing credentials');
        this.refresh();
      }
    });
    client.on('error', (err) => this.log(`EcoFlow MQTT error: ${err.message}`));
    client.on('message', (topic, payload) => this._onMessage(topic, payload));
  }

  _endClient() {
    if (this.client) {
      this.client.removeAllListeners();
      this.client.on('error', () => {});
      this.client.end(true);
      this.client = null;
    }
    if (this.connected) {
      this.connected = false;
      this.emit('offline');
    }
  }

  /**
   * Finished and running charging sessions of a PowerPulse, as kept by the EcoFlow cloud
   * (the history shown in the EcoFlow app): [{ orderId, chargedEnergy (Wh), endTime, ... }].
   * Unofficial endpoint, traced by the ecoflow-energy-ha project. Rejects rather than
   * returning an incomplete list.
   */
  async getChargingOrders(sn) {
    await this.ready;
    const fetchAll = async () => {
      const orders = new Map();
      for (let page = 1; page <= 100; page++) {
        const query = new URLSearchParams({ sn, page: String(page), size: '100' });
        const data = await request(`${this.host}/provider-admin/development/device/powerPulse/orders?${query}`, { token: this.token });
        const rows = data && Array.isArray(data.content) ? data.content : null;
        if (!rows) throw new Error('Unexpected charging history reply');
        for (const row of rows) {
          if (!row || row.orderId === undefined || row.orderId === null) continue;
          // Never count another charger's session on this one.
          if (row.sn !== undefined && String(row.sn) !== String(sn)) throw new Error('Charging history of another charger');
          orders.set(String(row.orderId), row);
        }
        if (!data.hasNext || rows.length === 0) {
          if (typeof data.total === 'number' && data.total !== orders.size) throw new Error('Incomplete charging history');
          return [...orders.values()];
        }
      }
      throw new Error('Charging history too long');
    };
    try {
      return await fetchAll();
    } catch (err) {
      if (String(err.code) !== '401') throw err;
      await this.refresh(); // token expired: log in again once
      return fetchAll();
    }
  }

  /** Log in again and reconnect (e.g. after a password change). */
  refresh() {
    this._endClient();
    this.ready = this._start();
    this.ready.catch(() => {});
    return this.ready;
  }

  _topics(sn) {
    return [
      `/app/device/property/${sn}`,
      `/app/${this.userId}/${sn}/thing/property/get_reply`,
      `/app/${this.userId}/${sn}/thing/property/set_reply`,
    ];
  }

  /**
   * Send an OCPP-style command, as the EcoFlow app does for the PowerPulse:
   * params = { action, pdata }. Resolves with the reply's data when the charger acknowledges.
   */
  sendCommand(sn, action, pdata, timeoutMs = 15000) {
    if (!this.client || !this.connected) return Promise.reject(new Error('Not connected to the EcoFlow cloud'));
    const id = String(100000000 + Math.floor(Math.random() * 900000000));
    const msg = {
      id, version: '1.0', from: 'Android', operateType: 'OCPP', moduleType: 0, isMatter: 0,
      params: { action, pdata },
    };
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this._pending.delete(id);
        reject(new Error('The charger did not respond'));
      }, timeoutMs);
      this._pending.set(id, (reply) => {
        clearTimeout(timer);
        if (String(reply.code) === '0') resolve(reply.data || {});
        else reject(new Error(reply.message || `Charger refused the command (code ${reply.code})`));
      });
      this.client.publish(`/app/${this.userId}/${sn}/thing/property/set`, JSON.stringify(msg), { qos: 1 });
    });
  }

  /** DataTransfer command with vendor data, e.g. ('pnpCtrlInfo', { enabled: 1 }). */
  sendDataTransfer(sn, messageId, data) {
    return this.sendCommand(sn, 'DataTransfer', {
      vendorId: 'EF-A', messageId, data: { cmdMode: 1, ...data },
    });
  }

  _subscribe(sn) {
    if (!this.client || !this.connected) return;
    this.client.subscribe(this._topics(sn), { qos: 1 });
    this.requestSnapshot(sn);
  }

  watch(sn) {
    this.serials.add(sn);
    this._subscribe(sn);
  }

  unwatch(sn) {
    this.serials.delete(sn);
    if (this.client && this.connected) this.client.unsubscribe(this._topics(sn));
  }

  /** Ask the device for all its current values (answer arrives on get_reply). */
  requestSnapshot(sn) {
    if (!this.client || !this.connected) return;
    const msg = {
      from: 'Android',
      id: String(Date.now()),
      version: '1.1',
      sn,
      moduleType: 0,
      operateType: 'latestQuotas',
      params: {},
    };
    this.client.publish(`/app/${this.userId}/${sn}/thing/property/get`, JSON.stringify(msg), { qos: 1 });
  }

  _onMessage(topic, payload) {
    let msg;
    try {
      msg = JSON.parse(payload.toString('utf8'));
    } catch (err) {
      return; // not JSON: not a PowerPulse v1 report
    }
    const parts = topic.split('/');
    const sn = topic.startsWith('/app/device/property/') ? parts[4] : parts[3];
    if (!this.serials.has(sn)) return;

    if (topic.endsWith('/set_reply')) {
      const done = this._pending.get(String(msg.id));
      if (done) {
        this._pending.delete(String(msg.id));
        done(msg);
      }
      return;
    }

    if (msg.operateType === 'latestQuotas') {
      const quotaMap = msg.data && msg.data.quotaMap;
      if (!quotaMap) return;
      for (const [name, params] of Object.entries(quotaMap)) this.emit('report', sn, name, params || {});
    } else if (msg.operateType && msg.params) {
      this.emit('report', sn, msg.operateType, msg.params);
    }
  }

  close() {
    this.closed = true;
    clearTimeout(this._retryTimer);
    this._endClient();
    this.removeAllListeners();
  }

}

module.exports = {
  EcoflowConnection, login, listDevices, POWERPULSE_PRODUCT_TYPE,
};
