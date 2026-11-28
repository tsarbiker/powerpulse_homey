'use strict';

const Homey = require('homey');
const { EcoflowConnection } = require('./lib/EcoflowConnection');

class PowerPulseApp extends Homey.App {

  async onInit() {
    this.connections = new Map(); // email -> { conn, users }
    this.log('PowerPulse app started');
  }

  /** Shared connection for an EcoFlow account; call releaseConnection() when done. */
  acquireConnection({ email, password, host }) {
    const key = email.toLowerCase();
    let entry = this.connections.get(key);
    if (entry && entry.conn.password !== password) {
      entry.conn.password = password;
      entry.conn.refresh();
    }
    if (!entry) {
      const conn = new EcoflowConnection({
        email, password, host, log: (...args) => this.log(...args),
      });
      conn.ready.catch(() => {}); // errors are reported to devices via 'loginFailed'
      entry = { conn, users: 0 };
      this.connections.set(key, entry);
    }
    entry.users++;
    return entry.conn;
  }

  releaseConnection(email) {
    const key = email.toLowerCase();
    const entry = this.connections.get(key);
    if (!entry) return;
    if (--entry.users <= 0) {
      entry.conn.close();
      this.connections.delete(key);
    }
  }

  async onUninit() {
    for (const { conn } of this.connections.values()) conn.close();
    this.connections.clear();
  }

}

module.exports = PowerPulseApp;
