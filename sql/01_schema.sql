PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,full_name TEXT NOT NULL,role TEXT CHECK(role IN('USER','OPERATOR','ADMIN')),email_confirmed INTEGER DEFAULT 0,is_logged_in INTEGER DEFAULT 0,is_blocked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY,name TEXT UNIQUE NOT NULL,description TEXT);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,category_id INTEGER NOT NULL REFERENCES categories(id),name TEXT NOT NULL,description TEXT,price REAL CHECK(price>0),weight_grams INTEGER CHECK(weight_grams>0),is_available INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY,account_id TEXT NOT NULL REFERENCES accounts(id),status_code TEXT DEFAULT 'NEW',pickup_date TEXT NOT NULL,comment TEXT);
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY,order_id INTEGER REFERENCES orders(id) ON DELETE CASCADE,product_id INTEGER REFERENCES products(id),quantity INTEGER CHECK(quantity BETWEEN 1 AND 1000),unit_price REAL CHECK(unit_price>0),status_code TEXT DEFAULT 'QUEUED',UNIQUE(order_id,product_id));
CREATE TABLE IF NOT EXISTS sessions(
    digest TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id),
    expires INTEGER NOT NULL
);
