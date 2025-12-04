import streamlit as st
import sqlite3
import hashlib
from datetime import date
import pandas as pd

# =========================================================
# KONFIGURASI DATABASE
# =========================================================
# Pastikan nama file database ini sama dengan yang kamu upload di GitHub
DB_PATH = "sia_merpati.db"

def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()

def init_db():
    conn = get_conn()
    cur = conn.cursor()

    # Tabel user
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
    """)

    # Tabel akun
    cur.execute("""
        CREATE TABLE IF NOT EXISTS accounts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL
        )
    """)

    # Tabel transaksi
    cur.execute("""
        CREATE TABLE IF NOT EXISTS transactions(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tx_date TEXT NOT NULL,
            description TEXT NOT NULL,
            debit_account_id INTEGER NOT NULL,
            credit_account_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            FOREIGN KEY(debit_account_id) REFERENCES accounts(id),
            FOREIGN KEY(credit_account_id) REFERENCES accounts(id)
        )
    """)
    
    # Tabel inventory (Tambahan agar tidak error jika dipanggil)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS inventory(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tanggal TEXT NOT NULL,
            kode_barang TEXT NOT NULL,
            nama_barang TEXT NOT NULL,
            satuan TEXT NOT NULL,
            jumlah_masuk INTEGER DEFAULT 0,
            jumlah_keluar INTEGER DEFAULT 0,
            harga_per_unit REAL NOT NULL
        )
    """)

    # Seed user admin jika belum ada
    cur.execute("SELECT COUNT(*) AS c FROM users")
    if cur.fetchone()["c"] == 0:
        cur.execute(
            "INSERT INTO users(username,password_hash) VALUES (?,?)",
            ("admin", hash_password("admin123"))
        )

    # Seed akun standar jika belum ada
    cur.execute("SELECT COUNT(*) AS c FROM accounts")
    if cur.fetchone()["c"] == 0:
        akun_awal = [
            ("1101", "Kas"),
            ("1102", "Piutang Usaha"),
            ("1103", "Persediaan Barang Dagang"),
            ("2101", "Hutang Usaha"),
            ("3101", "Modal Pemilik"),
            ("4101", "Penjualan"),
            ("5101", "Harga Pokok Penjualan"),
            ("6101", "Beban Gaji"),
            ("6102", "Beban Listrik dan Air"),
        ]
        cur.executemany("INSERT INTO accounts(code,name) VALUES (?,?)", akun_awal)

    conn.commit()
    conn.close()

# =========================================================
# LOGIKA AUTH & DATA
# =========================================================
def authenticate(username: str, password: str):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM users WHERE username=? AND password_hash=?",
        (username, hash_password(password)),
    )
    row = cur.fetchone()
    conn.close()
    return row

def get_transactions():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT t.id, t.tx_date, t.description,
               da.code AS debit_code, da.name AS debit_name,
               ca.code AS credit_code, ca.name AS credit_name,
               t.amount
        FROM transactions t
        JOIN accounts da ON da.id = t.debit_account_id
        JOIN accounts ca ON ca.id = t.credit_account_id
        ORDER BY t.tx_date, t.id
    """)
    rows = cur.fetchall()
    conn.close()
    return rows

def get_transaction(tx_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM transactions WHERE id=?", (tx_id,))
    row = cur.fetchone()
    conn.close()
    return row

def create_transaction(tx_date, description, debit_id, credit_id, amount):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO transactions(tx_date,description,debit_account_id,credit_account_id,amount)
        VALUES (?,?,?,?,?)
    """, (tx_date, description, debit_id, credit_id, amount))
    conn.commit()
    conn.close()

def update_transaction(tx_id, tx_date, description, debit_id, credit_id, amount):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        UPDATE transactions
        SET tx_date=?, description=?, debit_account_id=?, credit_account_id=?, amount=?
        WHERE id=?
    """, (tx_date, description, debit_id, credit_id, amount, tx_id))
    conn.commit()
    conn.close()

def delete_transaction(tx_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM transactions WHERE id=?", (tx_id,))
    conn.commit()
    conn.close()

def get_accounts():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM accounts ORDER BY code")
    rows = cur.fetchall()
    conn.close()
    return rows

def add_account(code, name):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO accounts(code,name) VALUES (?,?)", (code, name))
        conn.commit()
        return True
    except:
        return False
    finally:
        conn.close()

def delete_account(acc_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM accounts WHERE id=?", (acc_id,))
    conn.commit()
    conn.close()

# --- Helpers Laporan ---
def transactions_to_df(rows):
    if not rows:
        return pd.DataFrame(columns=["ID","Tanggal","Keterangan","Kode Debit","Nama Debit","Kode Kredit","Nama Kredit","Jumlah"])
    data = []
    for r in rows:
        data.append({
            "ID": r["id"], "Tanggal": r["tx_date"], "Keterangan": r["description"],
            "Kode Debit": r["debit_code"], "Nama Debit": r["debit_name"],
            "Kode Kredit": r["credit_code"], "Nama Kredit": r["credit_name"],
            "Jumlah": r["amount"]
        })
    return pd.DataFrame(data)

def trial_balance():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT a.id, a.code, a.name,
               SUM(CASE WHEN t.debit_account_id = a.id THEN t.amount ELSE 0 END) AS total_debit,
               SUM(CASE WHEN t.credit_account_id = a.id THEN t.amount ELSE 0 END) AS total_credit
        FROM accounts a
        LEFT JOIN transactions t ON t.debit_account_id = a.id OR t.credit_account_id = a.id
        GROUP BY a.id, a.code, a.name
        HAVING total_debit > 0 OR total_credit > 0
        ORDER BY a.code
    """)
    rows = cur.fetchall()
    conn.close()
    if not rows:
        return pd.DataFrame(columns=["Kode", "Nama Akun", "Debit", "Kredit"])
    df = pd.DataFrame(rows)
    df.columns = ["id", "Kode", "Nama Akun", "Debit", "Kredit"]
    return df[["Kode", "Nama Akun", "Debit", "Kredit"]]

def income_statement():
    tb = trial_balance()
    if tb.empty: return None
    tb["Kode"] = tb["Kode"].astype(str)
    pendapatan = tb[tb["Kode"].str.startswith("4")]["Kredit"].sum()
    hpp = tb[tb["Kode"].str.startswith("5101")]["Debit"].sum()
    beban = tb[tb["Kode"].str.startswith("6")]["Debit"].sum()
    laba_kotor = pendapatan - hpp
    laba_bersih = laba_kotor - beban
    return {"pendapatan": pendapatan, "hpp": hpp, "laba_kotor": laba_kotor, "beban": beban, "laba_bersih": laba_bersih}

# =========================================================
# UI & STYLING
# =========================================================
def inject_css():
    st.markdown("""
        <style>
        .stApp { background-color: #fff8f0; color: #111827; }
        [data-testid="stSidebar"] { background: linear-gradient(135deg, #ffe6f0 0%, #ffd6e8 100%); }
        .dash-card { padding: 1rem; border-radius: 12px; color: white; margin-bottom: 1rem; text-align: center; }
        .yellow { background-color: #facc15; color: #202020; }
        .mint { background-color: #6ee7b7; color: #1f2937; }
        .lilac { background-color: #c4b5fd; color: #1e3a8a; }
        .pink { background-color: #f9a8d4; color: #772244; }
        </style>
    """, unsafe_allow_html=True)

# =========================================================
# HALAMAN - HALAMAN
# =========================================================

def page_login():
    col1, col2, col3 = st.columns([1,1.2,1])
    with col2:
        st.title("SIA MERPATI - Login")
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        if st.button("Masuk"):
            user = authenticate(username, password)
            if user:
                st.session_state.logged_in = True
                st.session_state.username = username
                st.session_state.page = "Dashboard"
                st.rerun()
            else:
                st.error("Login Gagal")

def page_dashboard():
    st.title("Dashboard")
    laba = income_statement()
    if laba:
        c1, c2, c3 = st.columns(3)
        c1.metric("Pendapatan", f"Rp {laba['pendapatan']:,.0f}")
        c2.metric("Total Beban", f"Rp {laba['beban']:,.0f}")
        c3.metric("Laba Bersih", f"Rp {laba['laba_bersih']:,.0f}")
    else:
        st.info("Belum ada data transaksi.")

def page_transaksi():
    st.title("Transaksi")
    tab1, tab2 = st.tabs(["Input Baru", "Riwayat"])
    
    accounts = get_accounts()
    akun_map = {f"{a['code']} - {a['name']}": a['id'] for a in accounts}
    
    with tab1:
        tgl = st.date_input("Tanggal", value=date.today())
        desc = st.text_input("Keterangan")
        c1, c2 = st.columns(2)
        deb = c1.selectbox("Debit", list(akun_map.keys()), key="deb")
        kre = c2.selectbox("Kredit", list(akun_map.keys()), key="kre")
        amt = st.number_input("Jumlah (Rp)", min_value=0.0)
        
        if st.button("Simpan"):
            create_transaction(tgl, desc, akun_map[deb], akun_map[kre], amt)
            st.success("Berhasil")
            st.rerun()
            
    with tab2:
        rows = get_transactions()
        st.dataframe(transactions_to_df(rows))

def page_laba_rugi():
    st.title("Laporan Laba Rugi")
    data = income_statement()
    if data:
        st.write(f"**Pendapatan:** Rp {data['pendapatan']:,.0f}")
        st.write(f"**HPP:** Rp {data['hpp']:,.0f}")
        st.write(f"**Laba Kotor:** Rp {data['laba_kotor']:,.0f}")
        st.write(f"**Beban:** Rp {data['beban']:,.0f}")
        st.success(f"**Laba Bersih: Rp {data['laba_bersih']:,.0f}**")
    else:
        st.info("Data kosong")

def page_akun():
    st.title("Kelola Akun")
    rows = get_accounts()
    df = pd.DataFrame(rows, columns=["ID", "Kode", "Nama"])
    st.dataframe(df)
    
    with st.expander("Tambah Akun"):
        kd = st.text_input("Kode")
        nm = st.text_input("Nama")
        if st.button("Tambah"):
            if add_account(kd, nm):
                st.success("Berhasil")
                st.rerun()
            else:
                st.error("Gagal (Kode mungkin duplikat)")

# =========================================================
# MAIN APP
# =========================================================
def main():
    st.set_page_config(page_title="SIA MERPATI", layout="wide")
    init_db()
    inject_css()

    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False
        st.session_state.page = "Login"

    if not st.session_state.logged_in:
        page_login()
        return

    with st.sidebar:
        st.title("Menu")
        if st.button("Dashboard"): st.session_state.page = "Dashboard"; st.rerun()
        if st.button("Transaksi"): st.session_state.page = "Transaksi"; st.rerun()
        if st.button("Laba Rugi"): st.session_state.page = "Laba Rugi"; st.rerun()
        if st.button("Akun"): st.session_state.page = "Akun"; st.rerun()
        st.markdown("---")
        if st.button("Logout"):
            st.session_state.logged_in = False
            st.rerun()

    if st.session_state.page == "Dashboard": page_dashboard()
    elif st.session_state.page == "Transaksi": page_transaksi()
    elif st.session_state.page == "Laba Rugi": page_laba_rugi()
    elif st.session_state.page == "Akun": page_akun()
    else: page_dashboard()

if __name__ == "__main__":
    main()