import { useEffect, useState } from "react";
import { authApi, finsyncApi, getToken } from "./services/api";

export default function App() {
  const [authenticated, setAuthenticated] = useState(Boolean(getToken()));
  const [authMode, setAuthMode] = useState("login");
  const [form, setForm] = useState({
    username: "",
    email: "",
    password: "",
    device_id: "web-browser-01",
  });

  const [activeTab, setActiveTab] = useState("dashboard");
  const [dashboard, setDashboard] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [budgets, setBudgets] = useState([]);
  const [recurring, setRecurring] = useState([]);
  const [splits, setSplits] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [fromCache, setFromCache] = useState(false);
  const [error, setError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  // Form states
  const [newAccount, setNewAccount] = useState({
    account_name: "",
    account_type: "Bank",
    opening_balance: "0",
  });

  const [newTx, setNewTx] = useState({
    account_id: "",
    amount: "",
    merchant: "",
    tx_type: "Expense",
    category_id: "",
    description: "",
  });

  const [smsText, setSmsText] = useState("");
  const [ocrResult, setOcrResult] = useState(null);

  const [newBudget, setNewBudget] = useState({
    category_id: "",
    limit_amount: "",
    period: "Monthly",
    start_date: new Date().toISOString().slice(0, 10),
  });

  const [newRecurring, setNewRecurring] = useState({
    account_id: "",
    category_id: "",
    title: "",
    amount: "",
    frequency: "Monthly",
    next_due_date: new Date().toISOString().slice(0, 10),
  });

  const [newSplit, setNewSplit] = useState({
    account_id: "",
    total_amount: "",
    description: "",
    friend_user_id: "",
    friend_share: "",
  });

  async function loadAllData() {
    setError("");
    try {
      const [dashRes, txRes, accs, cats, bgs, rec, spl, notifs] = await Promise.all([
        finsyncApi.getDashboard(),
        finsyncApi.getTransactions(),
        finsyncApi.getAccounts(),
        finsyncApi.getCategories(),
        finsyncApi.getBudgets(),
        finsyncApi.getRecurringExpenses(),
        finsyncApi.getBillSplits(),
        finsyncApi.getNotifications(),
      ]);

      setDashboard(dashRes.data);
      setFromCache(dashRes.fromCache || txRes.fromCache);
      setTransactions(txRes.data);
      setAccounts(accs);
      setCategories(cats);
      setBudgets(bgs);
      setRecurring(rec);
      setSplits(spl);
      setNotifications(notifs);

      if (accs.length > 0) {
        const defaultAcc = String(accs[0].account_id);
        setNewTx((prev) => ({ ...prev, account_id: prev.account_id || defaultAcc }));
        setNewRecurring((prev) => ({ ...prev, account_id: prev.account_id || defaultAcc }));
        setNewSplit((prev) => ({ ...prev, account_id: prev.account_id || defaultAcc }));
      }
      if (cats.length > 0) {
        const defaultCat = String(cats[0].category_id);
        setNewBudget((prev) => ({ ...prev, category_id: prev.category_id || defaultCat }));
        setNewRecurring((prev) => ({ ...prev, category_id: prev.category_id || defaultCat }));
      }
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    if (authenticated) {
      loadAllData();
    }
  }, [authenticated]);

  async function handleAuthSubmit(e) {
    e.preventDefault();
    setError("");
    setStatusMsg("");
    try {
      if (authMode === "register") {
        await authApi.register({
          username: form.username,
          email: form.email,
          password: form.password,
        });
        setAuthMode("login");
        setStatusMsg("Registered successfully. Sign in with your email and password.");
      } else {
        await authApi.login({
          email: form.email,
          password: form.password,
          device_id: form.device_id || "web-browser-01",
        });
        setAuthenticated(true);
      }
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleLogout() {
    await authApi.logout();
    setAuthenticated(false);
    setDashboard(null);
  }

  async function handleCreateAccount(e) {
    e.preventDefault();
    setError("");
    try {
      await finsyncApi.createAccount({
        account_name: newAccount.account_name,
        account_type: newAccount.account_type,
        opening_balance: Number(newAccount.opening_balance),
      });
      setNewAccount({ account_name: "", account_type: "Bank", opening_balance: "0" });
      await loadAllData();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleManualTx(e) {
    e.preventDefault();
    setError("");
    try {
      await finsyncApi.addManualTransaction({
        account_id: Number(newTx.account_id),
        amount: Number(newTx.amount),
        merchant: newTx.merchant,
        tx_type: newTx.tx_type,
        category_id: newTx.category_id ? Number(newTx.category_id) : null,
        description: newTx.description || null,
      });
      setNewTx((prev) => ({ ...prev, amount: "", merchant: "", description: "" }));
      setOcrResult(null);
      await loadAllData();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSmsTx(e) {
    e.preventDefault();
    setError("");
    try {
      await finsyncApi.processSmsTransaction({
        account_id: Number(newTx.account_id),
        raw_sms_text: smsText,
      });
      setSmsText("");
      await loadAllData();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleOcrUpload(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError("");
    try {
      const res = await finsyncApi.uploadOcrReceipt(file);
      setOcrResult(res);
      const matchedCat = categories.find(
        (c) => c.category_name.toLowerCase() === (res.suggested_category || "").toLowerCase()
      );
      setNewTx((prev) => ({
        ...prev,
        merchant: res.extracted_merchant || prev.merchant,
        amount: String(res.extracted_amount || prev.amount),
        category_id: matchedCat ? String(matchedCat.category_id) : prev.category_id,
        description: `OCR Receipt: ${res.filename}`,
      }));
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleConfirmCategory(txId, categoryId) {
    setError("");
    try {
      await finsyncApi.patchTransaction(txId, {
        category_id: Number(categoryId),
        review_status: "confirmed",
      });
      await loadAllData();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDeleteTransaction(txId) {
    setError("");
    try {
      await finsyncApi.deleteTransaction(txId);
      await loadAllData();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCreateBudget(e) {
    e.preventDefault();
    setError("");
    try {
      await finsyncApi.createBudget({
        category_id: Number(newBudget.category_id),
        limit_amount: Number(newBudget.limit_amount),
        period: newBudget.period,
        start_date: newBudget.start_date,
      });
      setNewBudget((prev) => ({ ...prev, limit_amount: "" }));
      await loadAllData();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCreateRecurring(e) {
    e.preventDefault();
    setError("");
    try {
      await finsyncApi.createRecurringExpense({
        account_id: Number(newRecurring.account_id),
        category_id: Number(newRecurring.category_id),
        title: newRecurring.title,
        amount: Number(newRecurring.amount),
        frequency: newRecurring.frequency,
        next_due_date: newRecurring.next_due_date,
      });
      setNewRecurring((prev) => ({ ...prev, title: "", amount: "" }));
      await loadAllData();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCreateSplit(e) {
    e.preventDefault();
    setError("");
    try {
      const total = Number(newSplit.total_amount);
      const friendShare = Number(newSplit.friend_share);
      const myShare = Math.max(0, total - friendShare);

      const participants = [
        { user_id: Number(newSplit.friend_user_id), share_amount: friendShare },
      ];
      if (dashboard?.user_id) {
        participants.unshift({ user_id: dashboard.user_id, share_amount: myShare });
      }

      await finsyncApi.createBillSplit({
        account_id: Number(newSplit.account_id),
        total_amount: total,
        description: newSplit.description || "Shared Expense",
        participants,
      });

      setNewSplit((prev) => ({
        ...prev,
        total_amount: "",
        description: "",
        friend_user_id: "",
        friend_share: "",
      }));
      await loadAllData();
    } catch (err) {
      setError(err.message);
    }
  }

  const categoryNameById = (id) => {
    const found = categories.find((c) => c.category_id === id);
    return found ? found.category_name : `Category #${id}`;
  };

  if (!authenticated) {
    return (
      <div className="app-container" style={{ maxWidth: 420, marginTop: 64 }}>
        <div className="card">
          <h2 style={{ marginTop: 0 }}>FinSync — {authMode === "login" ? "Sign In" : "Create Account"}</h2>
          {statusMsg && <div className="alert-success">{statusMsg}</div>}
          {error && <div className="alert-error">{error}</div>}
          <form onSubmit={handleAuthSubmit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {authMode === "register" && (
              <input
                placeholder="Username"
                value={form.username}
                onChange={(e) => setForm({ ...form, username: e.target.value })}
                required
              />
            )}
            <input
              type="email"
              placeholder="Email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              required
            />
            <input
              type="password"
              placeholder="Password"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              required
            />
            <button type="submit" className="btn-primary">
              {authMode === "login" ? "Sign In" : "Register"}
            </button>
          </form>
          <button
            className="btn-secondary"
            style={{ marginTop: 12, width: "100%" }}
            onClick={() => {
              setAuthMode(authMode === "login" ? "register" : "login");
              setError("");
            }}
          >
            {authMode === "login" ? "Need an account? Register" : "Already have an account? Sign In"}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="app-container">
      <header className="topbar">
        <div>
          <h1 style={{ margin: 0, fontSize: "1.4rem" }}>FinSync</h1>
          <small style={{ color: "var(--muted)" }}>
            Welcome, {dashboard?.user_name || "User"}
            {fromCache ? " • Offline cache active" : ""}
          </small>
        </div>
        <button className="btn-secondary" onClick={handleLogout}>
          Logout
        </button>
      </header>

      <nav className="nav-tabs">
        {["dashboard", "transactions", "budgets", "recurring", "splits", "notifications"].map((tab) => (
          <button
            key={tab}
            className={`tab-btn ${activeTab === tab ? "active" : ""}`}
            onClick={() => setActiveTab(tab)}
          >
            {tab.charAt(0).toUpperCase() + tab.slice(1)}
            {tab === "notifications" && dashboard?.unread_notifications_count > 0
              ? ` (${dashboard.unread_notifications_count})`
              : ""}
          </button>
        ))}
      </nav>

      {error && <div className="alert-error">{error}</div>}

      {activeTab === "dashboard" && (
        <section>
          <div className="grid-3">
            <div className="stat-card">
              <div className="stat-label">Total Consolidated Balance</div>
              <div className="stat-value">Rs {Number(dashboard?.total_balance || 0).toFixed(2)}</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">Pending Category Reviews</div>
              <div className="stat-value">{dashboard?.pending_review_count ?? 0}</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">Unread Alerts</div>
              <div className="stat-value">{dashboard?.unread_notifications_count ?? 0}</div>
            </div>
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Connected Accounts & Wallets</h3>
            {accounts.length === 0 ? (
              <p style={{ color: "var(--muted)" }}>No accounts added yet. Add a bank or wallet below.</p>
            ) : (
              <ul className="list-clean">
                {accounts.map((acc) => (
                  <li key={acc.account_id} className="list-item">
                    <div>
                      <strong>{acc.account_name}</strong>{" "}
                      <span style={{ color: "var(--muted)" }}>({acc.account_type})</span>
                    </div>
                    <strong>Rs {Number(acc.current_balance).toFixed(2)}</strong>
                  </li>
                ))}
              </ul>
            )}

            <form onSubmit={handleCreateAccount} className="form-row" style={{ marginTop: 14 }}>
              <input
                placeholder="Account Name (e.g. Meezan Bank)"
                value={newAccount.account_name}
                onChange={(e) => setNewAccount({ ...newAccount, account_name: e.target.value })}
                required
              />
              <select
                value={newAccount.account_type}
                onChange={(e) => setNewAccount({ ...newAccount, account_type: e.target.value })}
              >
                <option value="Bank">Bank</option>
                <option value="Wallet">Wallet</option>
              </select>
              <input
                type="number"
                step="0.01"
                placeholder="Opening Balance"
                value={newAccount.opening_balance}
                onChange={(e) => setNewAccount({ ...newAccount, opening_balance: e.target.value })}
                required
              />
              <button type="submit" className="btn-primary">
                Add Account
              </button>
            </form>
          </div>
        </section>
      )}

      {activeTab === "transactions" && (
        <section>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Scan Receipt (OCR)</h3>
            <input type="file" accept="image/*" onChange={handleOcrUpload} />
            {ocrResult && (
              <p style={{ marginBottom: 0, color: "var(--success)" }}>
                Extracted: <strong>{ocrResult.extracted_merchant}</strong> — Rs {ocrResult.extracted_amount} (
                {ocrResult.suggested_category}). Pre-filled below!
              </p>
            )}
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Add Manual Transaction</h3>
            <form onSubmit={handleManualTx} className="form-row">
              <select
                value={newTx.account_id}
                onChange={(e) => setNewTx({ ...newTx, account_id: e.target.value })}
                required
              >
                {accounts.map((a) => (
                  <option key={a.account_id} value={a.account_id}>
                    {a.account_name}
                  </option>
                ))}
              </select>
              <select
                value={newTx.tx_type}
                onChange={(e) => setNewTx({ ...newTx, tx_type: e.target.value })}
              >
                <option value="Expense">Expense</option>
                <option value="Income">Income</option>
              </select>
              <select
                value={newTx.category_id}
                onChange={(e) => setNewTx({ ...newTx, category_id: e.target.value })}
              >
                <option value="">Auto-categorize (AI)</option>
                {categories.map((c) => (
                  <option key={c.category_id} value={c.category_id}>
                    {c.category_name}
                  </option>
                ))}
              </select>
              <input
                type="number"
                step="0.01"
                placeholder="Amount"
                value={newTx.amount}
                onChange={(e) => setNewTx({ ...newTx, amount: e.target.value })}
                required
              />
              <input
                placeholder="Merchant"
                value={newTx.merchant}
                onChange={(e) => setNewTx({ ...newTx, merchant: e.target.value })}
                required
              />
              <input
                placeholder="Notes (optional)"
                value={newTx.description}
                onChange={(e) => setNewTx({ ...newTx, description: e.target.value })}
              />
              <button type="submit" className="btn-primary">
                Save Transaction
              </button>
            </form>
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Parse Bank / Wallet SMS</h3>
            <form onSubmit={handleSmsTx} className="form-row">
              <input
                style={{ flex: 1, minWidth: 280 }}
                placeholder="Paste bank or wallet SMS alert..."
                value={smsText}
                onChange={(e) => setSmsText(e.target.value)}
                required
              />
              <button type="submit" className="btn-primary">
                Parse SMS
              </button>
            </form>
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Transaction History ({transactions.length})</h3>
            <ul className="list-clean">
              {transactions.map((tx) => (
                <li key={tx.transaction_id} className="list-item">
                  <div>
                    <strong>{tx.merchant || "Transaction"}</strong> — Rs {Number(tx.amount).toFixed(2)}{" "}
                    <span style={{ color: "var(--muted)" }}>
                      ({tx.category_id ? categoryNameById(tx.category_id) : "Uncategorized"} • {tx.source})
                    </span>
                    <div style={{ marginTop: 4 }}>
                      <span
                        className={`badge ${
                          tx.review_status === "pending review" ? "badge-pending" : "badge-confirmed"
                        }`}
                      >
                        {tx.review_status}
                      </span>
                    </div>
                  </div>
                  <div className="form-row">
                    {tx.review_status === "pending review" && categories.length > 0 && (
                      <select
                        defaultValue=""
                        onChange={(e) => {
                          if (e.target.value) handleConfirmCategory(tx.transaction_id, e.target.value);
                        }}
                      >
                        <option value="">Confirm category...</option>
                        {categories.map((c) => (
                          <option key={c.category_id} value={c.category_id}>
                            {c.category_name}
                          </option>
                        ))}
                      </select>
                    )}
                    <button
                      className="btn-danger"
                      onClick={() => handleDeleteTransaction(tx.transaction_id)}
                    >
                      Delete
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {activeTab === "budgets" && (
        <section>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Create Category Budget</h3>
            <form onSubmit={handleCreateBudget} className="form-row">
              <select
                value={newBudget.category_id}
                onChange={(e) => setNewBudget({ ...newBudget, category_id: e.target.value })}
                required
              >
                {categories.map((c) => (
                  <option key={c.category_id} value={c.category_id}>
                    {c.category_name}
                  </option>
                ))}
              </select>
              <input
                type="number"
                step="0.01"
                placeholder="Limit Amount (Rs)"
                value={newBudget.limit_amount}
                onChange={(e) => setNewBudget({ ...newBudget, limit_amount: e.target.value })}
                required
              />
              <select
                value={newBudget.period}
                onChange={(e) => setNewBudget({ ...newBudget, period: e.target.value })}
              >
                <option value="Monthly">Monthly</option>
                <option value="Weekly">Weekly</option>
              </select>
              <input
                type="date"
                value={newBudget.start_date}
                onChange={(e) => setNewBudget({ ...newBudget, start_date: e.target.value })}
                required
              />
              <button type="submit" className="btn-primary">
                Add Budget
              </button>
            </form>
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Active Budgets</h3>
            {budgets.length === 0 ? (
              <p style={{ color: "var(--muted)" }}>No budgets configured yet.</p>
            ) : (
              <ul className="list-clean">
                {budgets.map((b) => {
                  const pct = Number(b.percentage || 0);
                  const barClass = pct >= 100 ? "danger" : pct >= 80 ? "warning" : "";
                  return (
                    <li key={b.budget_id} className="list-item" style={{ display: "block" }}>
                      <div style={{ display: "flex", justifyContent: "space-between" }}>
                        <strong>
                          {categoryNameById(b.category_id)} ({b.period})
                        </strong>
                        <span>
                          Rs {Number(b.spent_amount).toFixed(2)} / Rs {Number(b.limit_amount).toFixed(2)} (
                          {pct.toFixed(1)}%)
                        </span>
                      </div>
                      <div className="progress-track">
                        <div
                          className={`progress-fill ${barClass}`}
                          style={{ width: `${Math.min(100, pct)}%` }}
                        />
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </section>
      )}

      {activeTab === "recurring" && (
        <section>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Add Recurring Expense</h3>
            <form onSubmit={handleCreateRecurring} className="form-row">
              <select
                value={newRecurring.account_id}
                onChange={(e) => setNewRecurring({ ...newRecurring, account_id: e.target.value })}
                required
              >
                {accounts.map((a) => (
                  <option key={a.account_id} value={a.account_id}>
                    {a.account_name}
                  </option>
                ))}
              </select>
              <select
                value={newRecurring.category_id}
                onChange={(e) => setNewRecurring({ ...newRecurring, category_id: e.target.value })}
                required
              >
                {categories.map((c) => (
                  <option key={c.category_id} value={c.category_id}>
                    {c.category_name}
                  </option>
                ))}
              </select>
              <input
                placeholder="Title (e.g. Internet Bill)"
                value={newRecurring.title}
                onChange={(e) => setNewRecurring({ ...newRecurring, title: e.target.value })}
                required
              />
              <input
                type="number"
                step="0.01"
                placeholder="Amount"
                value={newRecurring.amount}
                onChange={(e) => setNewRecurring({ ...newRecurring, amount: e.target.value })}
                required
              />
              <select
                value={newRecurring.frequency}
                onChange={(e) => setNewRecurring({ ...newRecurring, frequency: e.target.value })}
              >
                <option value="Monthly">Monthly</option>
                <option value="Weekly">Weekly</option>
              </select>
              <input
                type="date"
                value={newRecurring.next_due_date}
                onChange={(e) => setNewRecurring({ ...newRecurring, next_due_date: e.target.value })}
                required
              />
              <button type="submit" className="btn-primary">
                Save Recurring
              </button>
            </form>
          </div>

          <div className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <h3 style={{ margin: 0 }}>Scheduled Recurring Bills</h3>
              <button
                className="btn-secondary"
                onClick={async () => {
                  await finsyncApi.processDueRecurring();
                  await loadAllData();
                }}
              >
                Process Due Now
              </button>
            </div>
            <ul className="list-clean" style={{ marginTop: 12 }}>
              {recurring.map((r) => (
                <li key={r.recurring_id} className="list-item">
                  <div>
                    <strong>{r.title}</strong> — Rs {Number(r.amount).toFixed(2)} ({r.frequency})
                  </div>
                  <span>Next Due: {r.next_due_date}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {activeTab === "splits" && (
        <section>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Create Bill Split</h3>
            <form onSubmit={handleCreateSplit} className="form-row">
              <select
                value={newSplit.account_id}
                onChange={(e) => setNewSplit({ ...newSplit, account_id: e.target.value })}
                required
              >
                {accounts.map((a) => (
                  <option key={a.account_id} value={a.account_id}>
                    {a.account_name}
                  </option>
                ))}
              </select>
              <input
                placeholder="Description (e.g. Dinner)"
                value={newSplit.description}
                onChange={(e) => setNewSplit({ ...newSplit, description: e.target.value })}
                required
              />
              <input
                type="number"
                step="0.01"
                placeholder="Total Amount"
                value={newSplit.total_amount}
                onChange={(e) => setNewSplit({ ...newSplit, total_amount: e.target.value })}
                required
              />
              <input
                type="number"
                placeholder="Friend User ID"
                value={newSplit.friend_user_id}
                onChange={(e) => setNewSplit({ ...newSplit, friend_user_id: e.target.value })}
                required
              />
              <input
                type="number"
                step="0.01"
                placeholder="Friend Share (Rs)"
                value={newSplit.friend_share}
                onChange={(e) => setNewSplit({ ...newSplit, friend_share: e.target.value })}
                required
              />
              <button type="submit" className="btn-primary">
                Split Bill
              </button>
            </form>
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Bill Splits</h3>
            <ul className="list-clean">
              {splits.map((s) => (
                <li key={s.split_id} className="list-item" style={{ display: "block" }}>
                  <div>
                    <strong>{s.description || `Split #${s.split_id}`}</strong> — Total: Rs{" "}
                    {Number(s.total_amount).toFixed(2)}
                  </div>
                  <ul className="list-clean" style={{ marginTop: 8, paddingLeft: 16 }}>
                    {(s.participants || []).map((p) => (
                      <li key={p.participant_id} style={{ marginBottom: 6 }}>
                        User #{p.user_id}: Rs {Number(p.share_amount).toFixed(2)} —{" "}
                        {p.is_settled ? (
                          <span className="badge badge-confirmed">Settled</span>
                        ) : (
                          <button
                            className="btn-secondary"
                            onClick={async () => {
                              await finsyncApi.settleParticipant(s.split_id, p.participant_id);
                              await loadAllData();
                            }}
                          >
                            Mark Settled
                          </button>
                        )}
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {activeTab === "notifications" && (
        <section>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Notifications & Alerts</h3>
            {notifications.length === 0 ? (
              <p style={{ color: "var(--muted)" }}>No notifications yet.</p>
            ) : (
              <ul className="list-clean">
                {notifications.map((n) => (
                  <li key={n.notification_id} className="list-item">
                    <div>
                      <strong>[{n.type}]</strong> {n.message}
                    </div>
                    {!n.is_read ? (
                      <button
                        className="btn-secondary"
                        onClick={async () => {
                          await finsyncApi.markNotificationRead(n.notification_id);
                          await loadAllData();
                        }}
                      >
                        Mark Read
                      </button>
                    ) : (
                      <span className="badge badge-confirmed">Read</span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      )}
    </div>
  );
}