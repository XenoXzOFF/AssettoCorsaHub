import { DatabaseSync } from "node:sqlite";
import { createHash, randomBytes, scryptSync, timingSafeEqual } from "node:crypto";
import { mkdirSync } from "node:fs";
import { dirname } from "node:path";

const SESSION_MS = 7 * 24 * 3600 * 1000;
const HISTORY_LIMIT = 200;
export const MIN_PASSWORD = 12;

const sha256 = (text) => createHash("sha256").update(text).digest("hex");

function hashPassword(password) {
  const salt = randomBytes(16);
  return `${salt.toString("hex")}:${scryptSync(password, salt, 64).toString("hex")}`;
}

function passwordMatches(password, stored) {
  const [salt, hash] = stored.split(":").map((part) => Buffer.from(part, "hex"));
  return timingSafeEqual(scryptSync(password, salt, hash.length), hash);
}

const DUMMY_HASH = hashPassword("compte inexistant");

export class Store {
  constructor(file) {
    if (file !== ":memory:") mkdirSync(dirname(file), { recursive: true });
    this.db = new DatabaseSync(file);
    this.db.exec(`
      PRAGMA journal_mode = WAL;
      PRAGMA busy_timeout = 5000;
      PRAGMA foreign_keys = ON;
      CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, password TEXT NOT NULL
      );
      CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 expires_at INTEGER NOT NULL
      );
      CREATE TABLE IF NOT EXISTS presets (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, files TEXT NOT NULL,
        track TEXT NOT NULL, cars INTEGER NOT NULL, created_at INTEGER NOT NULL
      );
      CREATE TABLE IF NOT EXISTS history (
        id INTEGER PRIMARY KEY, file TEXT NOT NULL, content TEXT NOT NULL,
        reason TEXT NOT NULL, created_at INTEGER NOT NULL
      );
    `);
  }

  close() {
    this.db.close();
  }

  ping() {
    return this.db.prepare("SELECT 1 AS ok").get().ok === 1;
  }

  // Crée le compte admin au premier démarrage uniquement.
  ensureAdmin(password) {
    if (this.db.prepare("SELECT 1 FROM users LIMIT 1").get()) return;
    if (!password || password.length < MIN_PASSWORD) {
      throw new Error(`Premier démarrage : définissez ADMIN_PASSWORD (${MIN_PASSWORD} caractères minimum).`);
    }
    this.db.prepare("INSERT INTO users (username, password) VALUES ('admin', ?)").run(hashPassword(password));
  }

  login(username, password) {
    const user = this.db.prepare("SELECT * FROM users WHERE username = ?").get(username);
    // Même coût de calcul que le compte existe ou non.
    const valid = passwordMatches(password, user?.password ?? DUMMY_HASH);
    if (!user || !valid) return null;
    const token = randomBytes(32).toString("base64url");
    this.db.prepare("DELETE FROM sessions WHERE expires_at < ?").run(Date.now());
    this.db.prepare("INSERT INTO sessions VALUES (?, ?, ?)").run(sha256(token), user.id, Date.now() + SESSION_MS);
    return { token, maxAge: SESSION_MS / 1000 };
  }

  session(token) {
    if (!token) return null;
    return (
      this.db
 .prepare(
   `SELECT users.id, users.username FROM sessions JOIN users ON users.id = sessions.user_id
    WHERE sessions.token = ? AND sessions.expires_at > ?`,
        )
 .get(sha256(token), Date.now()) ?? null
    );
  }

  logout(token) {
    this.db.prepare("DELETE FROM sessions WHERE token = ?").run(sha256(token));
  }

  // Change le mot de passe et ferme toutes les autres sessions.
  changePassword(userId, current, next, token) {
    const user = this.db.prepare("SELECT password FROM users WHERE id = ?").get(userId);
    if (!passwordMatches(current, user.password)) return false;
    this.db.prepare("UPDATE users SET password = ? WHERE id = ?").run(hashPassword(next), userId);
    this.db.prepare("DELETE FROM sessions WHERE user_id = ? AND token <> ?").run(userId, sha256(token));
    return true;
  }

  addHistory(file, content, reason) {
    this.db
      .prepare("INSERT INTO history (file, content, reason, created_at) VALUES (?, ?, ?, ?)")
      .run(file, content, reason, Date.now());
    this.db
      .prepare("DELETE FROM history WHERE id NOT IN (SELECT id FROM history ORDER BY id DESC LIMIT ?)")
      .run(HISTORY_LIMIT);
  }

  history() {
    return this.db
      .prepare("SELECT id, file, reason, created_at AS createdAt FROM history ORDER BY id DESC LIMIT 50")
      .all();
  }

  historyEntry(id) {
    return this.db.prepare("SELECT * FROM history WHERE id = ?").get(id);
  }

  presets() {
    return this.db
      .prepare("SELECT id, name, track, cars, created_at AS createdAt FROM presets ORDER BY name COLLATE NOCASE")
      .all();
  }

  preset(id) {
    const row = this.db.prepare("SELECT * FROM presets WHERE id = ?").get(id);
    return row && { ...row, files: JSON.parse(row.files) };
  }

  addPreset(name, files, track, cars) {
    if (this.db.prepare("SELECT 1 FROM presets WHERE name = ?").get(name)) return false;
    this.db
      .prepare("INSERT INTO presets (name, files, track, cars, created_at) VALUES (?, ?, ?, ?, ?)")
      .run(name, JSON.stringify(files), track, cars, Date.now());
    return true;
  }

  deletePreset(id) {
    return this.db.prepare("DELETE FROM presets WHERE id = ?").run(id).changes === 1;
  }
}
